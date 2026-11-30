import asyncio
import hashlib
import hmac
import json
from datetime import date
from pathlib import Path
import defusedxml.ElementTree as ET
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from core.database import Base, get_db
from core.config import settings
from core.models import Student, ClearanceRecord, OfficeType, ClearanceStatus, StaffUser
from core.schemas import LibraryBorrowerItem, AccountingCSVRow
from security.crypto import (
    hash_password,
    verify_password,
    verify_drop_file_manifest,
    generate_clearance_slip_token,
    decode_clearance_slip_token,
    compute_state_fingerprint,
    mask_student_id,
    SecurityError,
)
from services.holidays import calculate_clearance_deadline
from importers.pipeline import process_registrar_records, ingest_library_xml
from api.main import app

TEST_ENGINE = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=True, bind=TEST_ENGINE)


@pytest.fixture(autouse=True)
def setup_test_db():
    Base.metadata.create_all(bind=TEST_ENGINE)
    with TestingSessionLocal() as db:
        db.add_all(
            [
                StaffUser(
                    username="osa_officer",
                    password_hash=hash_password("OsaPass!2025"),
                    office=OfficeType.OSA,
                    is_admin=False,
                ),
                StaffUser(
                    username="library_staff",
                    password_hash=hash_password("LibPass!2025"),
                    office=OfficeType.LIBRARY,
                    is_admin=False,
                ),
                StaffUser(
                    username="registrar_admin",
                    password_hash=hash_password("RegAdmin!2025"),
                    office=OfficeType.REGISTRAR,
                    is_admin=True,
                ),
                Student(
                    student_id="2025-00001",
                    full_name="DELA CRUZ, Juan M.",
                    program_code="BSIT",
                    program_name="Bachelor of Science in Information Technology",
                    year_level=3,
                    email="juan@dnsc.edu.ph",
                    academic_status="ENROLLED",
                    is_enrolled=True,
                ),
            ]
        )
        for off in OfficeType:
            st = ClearanceStatus.CLEARED if off != OfficeType.OSA else ClearanceStatus.PENDING
            db.add(
                ClearanceRecord(
                    student_id="2025-00001",
                    office=off,
                    status=st,
                    remarks="Seeded status",
                    updated_by="SYSTEM_TEST",
                )
            )
        db.commit()
    yield
    Base.metadata.drop_all(bind=TEST_ENGINE)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db
client = TestClient(app)


def test_password_hashing():
    hashed = hash_password("Secret123!")
    assert verify_password("Secret123!", hashed) is True
    assert verify_password("WrongPass", hashed) is False


def test_student_id_masking():
    assert mask_student_id("2026-29417") == "2026-***17"
    assert mask_student_id("123") == "***"


def test_hmac_manifest_verification(tmp_path: Path):
    payload_file = tmp_path / "sample.csv"
    payload_bytes = b"StudentNo,Name\n2025-00001,Test\n"
    payload_file.write_bytes(payload_bytes)
    sha256_hex = hashlib.sha256(payload_bytes).hexdigest()

    manifest_dict = {
        "file": "sample.csv",
        "source": "ACCOUNTING",
        "sha256": sha256_hex,
    }
    body = json.dumps(manifest_dict, sort_keys=True, separators=(",", ":")).encode("utf-8")
    sig = hmac.new(settings.STARTER_HMAC_KEY.encode("utf-8"), body, hashlib.sha256).hexdigest()
    manifest_dict["signature"] = sig

    manifest_file = tmp_path / "sample.csv.manifest.json"
    manifest_file.write_text(json.dumps(manifest_dict), encoding="utf-8")

    verified = verify_drop_file_manifest(payload_file, manifest_file)
    assert verified == payload_bytes

    payload_file.write_bytes(b"TAMPERED")
    with pytest.raises(SecurityError):
        verify_drop_file_manifest(payload_file, manifest_file)


def test_clearance_slip_jwt_and_fingerprint():
    fp = compute_state_fingerprint([("REGISTRAR", "CLEARED", "2025-01-01T00:00:00Z")])
    token = generate_clearance_slip_token("2025-00001", "DELA CRUZ, Juan M.", "BSIT", fp)
    decoded = decode_clearance_slip_token(token)
    assert decoded["sub"] == "2025-00001"
    assert decoded["fp"] == fp


def test_ph_business_day_calculation():
    start = date(2026, 12, 21)
    deadline = asyncio.run(calculate_clearance_deadline(start, business_days=10))
    assert deadline > date(2027, 1, 4)
    assert deadline.weekday() < 5


def test_trap_library_negative_fines():
    with pytest.raises(ValueError):
        LibraryBorrowerItem.model_validate(
            {
                "card": "LIB-0029",
                "name": "SANTOS, Maria L.",
                "student_no": "2025-00001",
                "program": "BSIT",
                "year_level": 2,
                "last_borrowed": "10/15/2026",
                "unreturned_books": 0,
                "unpaid_fines": "-50.00",
            }
        )


def test_trap_library_invalid_date():
    with pytest.raises(ValueError, match="Impossible or invalid calendar date"):
        LibraryBorrowerItem.model_validate(
            {
                "card": "LIB-0028",
                "name": "REYES, Pedro K.",
                "student_no": "2025-00001",
                "program": "BSIT",
                "year_level": 2,
                "last_borrowed": "31/09/2026",
                "unreturned_books": 0,
                "unpaid_fines": "0.00",
            }
        )


def test_trap_library_unknown_program_bshm():
    with pytest.raises(ValueError, match="Unknown academic program code"):
        LibraryBorrowerItem.model_validate(
            {
                "card": "LIB-0028",
                "name": "REYES, Pedro K.",
                "student_no": "2025-00001",
                "program": "BSHM",
                "year_level": 2,
                "last_borrowed": "09/15/2026",
                "unreturned_books": 0,
                "unpaid_fines": "0.00",
            }
        )


def test_trap_library_malformed_student_id():
    with pytest.raises(ValueError, match="Malformed library student number"):
        LibraryBorrowerItem.model_validate(
            {
                "card": "LIB-0027",
                "name": "GARCIA, Ana P.",
                "student_no": "2025-001",
                "program": "BSIT",
                "year_level": 1,
                "last_borrowed": "09/15/2026",
                "unreturned_books": 0,
                "unpaid_fines": "0.00",
            }
        )


def test_trap_library_non_comma_name():
    with pytest.raises(ValueError, match="Name not in 'LAST, First M.' format"):
        LibraryBorrowerItem.model_validate(
            {
                "card": "LIB-0026",
                "name": "Juan Dela Cruz",
                "student_no": "2025-00001",
                "program": "BSIT",
                "year_level": 1,
                "last_borrowed": "09/15/2026",
                "unreturned_books": 0,
                "unpaid_fines": "0.00",
            }
        )


def test_trap_accounting_non_numeric_and_month13():
    with pytest.raises(ValueError, match="Non-numeric currency amount"):
        AccountingCSVRow.model_validate(
            {
                "StudentNo": "2024-45481",
                "Name": "DELA CRUZ, Juan",
                "Term": "2026-1",
                "Assessed": "12,500.00",
                "Paid": "TEN THOUSAND",
                "Balance": "2,500.00",
                "LastPaymentDate": "2026-10-01",
            }
        )

    with pytest.raises(ValueError, match="Invalid ISO date format"):
        AccountingCSVRow.model_validate(
            {
                "StudentNo": "2024-45481",
                "Name": "DELA CRUZ, Juan",
                "Term": "2026-1",
                "Assessed": "12,500.00",
                "Paid": "10,000.00",
                "Balance": "2,500.00",
                "LastPaymentDate": "2026-13-01",
            }
        )


def test_rbac_cross_office_sign_off_forbidden():
    resp = client.post(
        "/offices/LIBRARY/sign-off",
        json={"student_id": "2025-00001", "status": "CLEARED", "remarks": "Attempted override"},
        auth=("osa_officer", "OsaPass!2025"),
    )
    assert resp.status_code == 403


def test_authorized_sign_off_and_reports():
    resp = client.post(
        "/offices/OSA/sign-off",
        json={"student_id": "2025-00001", "status": "CLEARED", "remarks": "Cleared by OSA"},
        auth=("osa_officer", "OsaPass!2025"),
    )
    assert resp.status_code == 200

    rep_json = client.get("/reports/registrar?format=json", auth=("registrar_admin", "RegAdmin!2025"))
    assert rep_json.status_code == 200
    assert rep_json.json()["records"][0]["fully_cleared"] is True

    rep_csv = client.get("/reports/registrar?format=csv", auth=("registrar_admin", "RegAdmin!2025"))
    assert rep_csv.status_code == 200
    assert "text/csv" in rep_csv.headers["content-type"]


def test_registrar_xml_report_export():
    rep_xml = client.get("/reports/registrar?format=xml", auth=("registrar_admin", "RegAdmin!2025"))
    assert rep_xml.status_code == 200
    assert "application/xml" in rep_xml.headers["content-type"]
    root = ET.fromstring(rep_xml.text)
    assert root.tag == "ClearanceReport"
    student_elem = root.find("./Student")
    assert student_elem is not None
    assert student_elem.attrib.get("id") == "2025-00001"
    assert student_elem.attrib.get("masked") == "2025-***01"


def test_full_clearance_slip_and_revocation():
    client.post(
        "/offices/OSA/sign-off",
        json={"student_id": "2025-00001", "status": "CLEARED", "remarks": "All good"},
        auth=("osa_officer", "OsaPass!2025"),
    )
    inq = client.get("/students/2025-00001/clearance")
    assert inq.status_code == 200
    data = inq.json()
    assert data["is_fully_cleared"] is True
    token = data["clearance_slip_token"]
    assert token is not None

    ver = client.get(f"/verify-slip?token={token}")
    assert ver.status_code == 200
    assert ver.json()["valid"] is True

    client.post(
        "/offices/OSA/sign-off",
        json={"student_id": "2025-00001", "status": "HOLD", "remarks": "Violation found"},
        auth=("osa_officer", "OsaPass!2025"),
    )
    ver_revoked = client.get(f"/verify-slip?token={token}")
    assert ver_revoked.status_code == 409


def test_loa_student_registrar_hold():
    with TestingSessionLocal() as db:
        stats = process_registrar_records(
            db,
            [
                {
                    "student_id": "2025-00002",
                    "last_name": "LOPEZ",
                    "first_name": "Carlos",
                    "middle_initial": "D",
                    "program": "IT",
                    "year_level": 2,
                    "status": "LOA",
                }
            ],
        )
        assert stats["processed"] == 1
    resp = client.get("/students/2025-00002/clearance")
    assert resp.status_code == 200
    reg_office = [o for o in resp.json()["offices"] if o["office"] == "REGISTRAR"][0]
    assert reg_office["status"] == "HOLD"
    assert "LOA" in reg_office["remarks"]


def test_student_hold_summary_endpoint():
    resp = client.get("/students/2025-00001/hold-summary")
    assert resp.status_code == 200
    body = resp.json()
    assert body["masked_id"] == "2025-***01"
    assert body["pending_count"] == 1


def test_office_queue_endpoint():
    resp = client.get("/offices/OSA/queue", auth=("osa_officer", "OsaPass!2025"))
    assert resp.status_code == 200
    assert resp.json()["count"] == 1

    forbidden = client.get("/offices/ACCOUNTING/queue", auth=("osa_officer", "OsaPass!2025"))
    assert forbidden.status_code == 403


def test_admin_masked_audit_logs():
    resp = client.get("/admin/audit-logs", auth=("registrar_admin", "RegAdmin!2025"))
    assert resp.status_code == 200
    trail = resp.json()["clearance_audit_trail"]
    assert len(trail) > 0
    assert trail[0]["masked_student_id"] == "2025-***01"


def test_health_check_endpoint():
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "healthy"


def test_library_multi_card_aggregation(tmp_path: Path):
    xml_content = b"""<?xml version="1.0" encoding="UTF-8"?>
    <libraryExport>
        <borrower card="LIB-0001">
            <name>DELA CRUZ, Juan M.</name>
            <studentNo>2025-00001</studentNo>
            <program>BSIT</program>
            <yearLevel>3</yearLevel>
            <lastBorrowed>10/10/2026</lastBorrowed>
            <unreturnedBooks>0</unreturnedBooks>
            <unpaidFines>0.00</unpaidFines>
        </borrower>
        <borrower card="LIB-0099">
            <name>DELA CRUZ, Juan M.</name>
            <studentNo>2025-00001</studentNo>
            <program>BSIT</program>
            <yearLevel>3</yearLevel>
            <lastBorrowed>10/12/2026</lastBorrowed>
            <unreturnedBooks>1</unreturnedBooks>
            <unpaidFines>25.00</unpaidFines>
        </borrower>
    </libraryExport>"""
    xml_file = tmp_path / "lib.xml"
    xml_file.write_bytes(xml_content)
    sha256_hex = hashlib.sha256(xml_content).hexdigest()
    manifest_dict = {"file": "lib.xml", "source": "LIBRARY", "sha256": sha256_hex}
    body = json.dumps(manifest_dict, sort_keys=True, separators=(",", ":")).encode("utf-8")
    manifest_dict["signature"] = hmac.new(settings.STARTER_HMAC_KEY.encode("utf-8"), body, hashlib.sha256).hexdigest()
    manifest_file = tmp_path / "lib.xml.manifest.json"
    manifest_file.write_text(json.dumps(manifest_dict), encoding="utf-8")

    with TestingSessionLocal() as db:
        stats = ingest_library_xml(db, xml_file, manifest_file)
        assert stats["processed"] == 1

    resp = client.get("/students/2025-00001/clearance")
    lib_off = [o for o in resp.json()["offices"] if o["office"] == "LIBRARY"][0]
    assert lib_off["status"] == "HOLD"
    assert "LIB-0001, LIB-0099" in lib_off["remarks"]


def test_ghost_student_rejected(tmp_path: Path):
    xml_content = b"""<?xml version="1.0" encoding="UTF-8"?>
    <libraryExport>
        <borrower card="LIB-0050">
            <name>GHOST, Student A.</name>
            <studentNo>2023-55555</studentNo>
            <program>BSIT</program>
            <yearLevel>1</yearLevel>
            <lastBorrowed>10/10/2026</lastBorrowed>
            <unreturnedBooks>0</unreturnedBooks>
            <unpaidFines>0.00</unpaidFines>
        </borrower>
    </libraryExport>"""
    xml_file = tmp_path / "ghost.xml"
    xml_file.write_bytes(xml_content)
    sha256_hex = hashlib.sha256(xml_content).hexdigest()
    manifest_dict = {"file": "ghost.xml", "source": "LIBRARY", "sha256": sha256_hex}
    body = json.dumps(manifest_dict, sort_keys=True, separators=(",", ":")).encode("utf-8")
    manifest_dict["signature"] = hmac.new(settings.STARTER_HMAC_KEY.encode("utf-8"), body, hashlib.sha256).hexdigest()
    manifest_file = tmp_path / "ghost.xml.manifest.json"
    manifest_file.write_text(json.dumps(manifest_dict), encoding="utf-8")

    with TestingSessionLocal() as db:
        stats = ingest_library_xml(db, xml_file, manifest_file)
        assert stats["processed"] == 0
        assert stats["rejected"] == 1
