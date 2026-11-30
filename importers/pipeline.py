import asyncio
import csv
import io
import json
import logging
from collections import defaultdict
from decimal import Decimal
from pathlib import Path
from typing import Any
import defusedxml.ElementTree as ET
import httpx
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from core.config import settings
from core.models import (
    Student,
    ClearanceRecord,
    IngestionRejectionLog,
    OfficeType,
    ClearanceStatus,
)
from core.schemas import (
    RegistrarStudentItem,
    LibraryBorrowerItem,
    AccountingCSVRow,
)
from security.crypto import verify_drop_file_manifest, SecurityError

logger = logging.getLogger("zenith.importer")


def log_rejection(db: Session, source: str, raw_payload: str, reason: str) -> None:
    db.add(
        IngestionRejectionLog(
            source=source,
            raw_payload=raw_payload[:2000],
            reason=reason[:255],
        )
    )


def upsert_clearance(
    db: Session,
    student_id: str,
    office: OfficeType,
    status: ClearanceStatus,
    remarks: str | None,
    updated_by: str = "SYSTEM_IMPORT",
) -> None:
    stmt = select(ClearanceRecord).where(
        ClearanceRecord.student_id == student_id,
        ClearanceRecord.office == office,
    )
    record = db.scalar(stmt)
    if record:
        record.status = status
        record.remarks = remarks
        record.updated_by = updated_by
    else:
        db.add(
            ClearanceRecord(
                student_id=student_id,
                office=office,
                status=status,
                remarks=remarks,
                updated_by=updated_by,
            )
        )
    db.flush()


async def fetch_all_registrar_students() -> list[dict[str, Any]]:
    all_students: list[dict[str, Any]] = []
    page = 1
    size = 20

    async with httpx.AsyncClient(timeout=10.0) as client:
        while True:
            url = f"{settings.REGISTRAR_API_URL}?page={page}&size={size}"
            retries = 3
            data_page = None

            for attempt in range(retries):
                resp = await client.get(url, headers={"X-API-Key": settings.REGISTRAR_API_KEY})
                if resp.status_code == 503:
                    retry_after = int(resp.headers.get("Retry-After", "2"))
                    logger.warning("Registrar 503 received. Sleeping for %d seconds (R5)", retry_after)
                    await asyncio.sleep(retry_after)
                    continue
                resp.raise_for_status()
                data_page = resp.json()
                break

            if not data_page or "data" not in data_page:
                break

            all_students.extend(data_page["data"])
            if not data_page.get("has_next", False):
                break
            page += 1

    return all_students


def process_registrar_records(db: Session, raw_records: list[dict[str, Any]]) -> dict[str, int]:
    stats = {"processed": 0, "rejected": 0}

    for item in raw_records:
        try:
            validated = RegistrarStudentItem.model_validate(item)
        except (ValidationError, ValueError) as exc:
            log_rejection(db, "REGISTRAR_API", json.dumps(item, default=str), f"Validation failed: {str(exc)}")
            stats["rejected"] += 1
            continue

        stmt = select(Student).where(Student.student_id == validated.student_id)
        student = db.scalar(stmt)
        is_enrolled = validated.status.upper() == "ENROLLED"

        if not student:
            student = Student(
                student_id=validated.student_id,
                full_name=validated.full_name,
                program_code=validated.program_code,
                program_name=validated.program_name,
                year_level=validated.year_level,
                email=validated.email,
                academic_status=validated.status.upper(),
                is_enrolled=is_enrolled,
            )
            db.add(student)
            db.flush()
            for off in (OfficeType.LIBRARY, OfficeType.ACCOUNTING, OfficeType.OSA):
                upsert_clearance(db, student.student_id, off, ClearanceStatus.PENDING, "Pending office action")
        else:
            student.full_name = validated.full_name
            student.program_code = validated.program_code
            student.program_name = validated.program_name
            student.year_level = validated.year_level
            student.email = validated.email
            student.academic_status = validated.status.upper()
            student.is_enrolled = is_enrolled

        if validated.status.upper() == "LOA":
            upsert_clearance(
                db,
                student.student_id,
                OfficeType.REGISTRAR,
                ClearanceStatus.HOLD,
                "Student on Leave of Absence (LOA) - Academic clearance withheld",
            )
        else:
            upsert_clearance(
                db,
                student.student_id,
                OfficeType.REGISTRAR,
                ClearanceStatus.CLEARED,
                "Cleared by Registrar",
            )

        stats["processed"] += 1

    db.commit()
    return stats


def ingest_library_xml(db: Session, xml_path: Path, manifest_path: Path) -> dict[str, int]:
    raw_bytes = verify_drop_file_manifest(xml_path, manifest_path)
    stats = {"processed": 0, "rejected": 0}

    try:
        root = ET.fromstring(raw_bytes.decode("utf-8"))
    except Exception as exc:
        log_rejection(db, "LIBRARY_XML", xml_path.name, f"Malformed XML syntax: {exc}")
        db.commit()
        raise SecurityError(f"Malformed XML in {xml_path.name}") from exc

    card_aggregates = defaultdict(lambda: {"books": 0, "fines": Decimal("0.00"), "cards": []})

    for elem in root.findall("./borrower"):
        raw_dict = {
            "card": elem.attrib.get("card", "UNKNOWN"),
            "name": elem.findtext("name", default="").strip(),
            "student_no": elem.findtext("studentNo", default="").strip(),
            "program": elem.findtext("program", default="").strip(),
            "year_level": elem.findtext("yearLevel", default="1").strip(),
            "email": elem.findtext("email", default="").strip(),
            "last_borrowed": elem.findtext("lastBorrowed", default="").strip(),
            "unreturned_books": elem.findtext("unreturnedBooks", default="0").strip(),
            "unpaid_fines": elem.findtext("unpaidFines", default="0.00").strip(),
        }

        try:
            validated = LibraryBorrowerItem.model_validate(raw_dict)
        except (ValidationError, ValueError) as exc:
            err_msg = exc.errors()[0]["msg"] if isinstance(exc, ValidationError) else str(exc)
            log_rejection(
                db,
                "LIBRARY_XML",
                json.dumps(raw_dict, default=str),
                f"Trap caught ({raw_dict['card']}): {err_msg}",
            )
            stats["rejected"] += 1
            continue

        stmt = select(Student.student_id).where(Student.student_id == validated.student_no)
        if not db.scalar(stmt):
            log_rejection(
                db,
                "LIBRARY_XML",
                json.dumps(raw_dict, default=str),
                f"Golden Record Violation: student {validated.student_no} not in Registrar",
            )
            stats["rejected"] += 1
            continue

        card_aggregates[validated.student_no]["books"] += validated.unreturned_books
        card_aggregates[validated.student_no]["fines"] += validated.unpaid_fines
        card_aggregates[validated.student_no]["cards"].append(validated.card)

    for student_id, agg in card_aggregates.items():
        is_clear = agg["books"] == 0 and agg["fines"] == Decimal("0.00")
        status = ClearanceStatus.CLEARED if is_clear else ClearanceStatus.HOLD
        remarks = f"Books: {agg['books']}, Fines: PHP {agg['fines']:.2f} (Cards: {', '.join(agg['cards'])})"
        upsert_clearance(db, student_id, OfficeType.LIBRARY, status, remarks)
        stats["processed"] += 1

    db.commit()
    return stats


def ingest_accounting_csv(db: Session, csv_path: Path, manifest_path: Path) -> dict[str, int]:
    raw_bytes = verify_drop_file_manifest(csv_path, manifest_path)
    stats = {"processed": 0, "rejected": 0}

    reader = csv.DictReader(io.StringIO(raw_bytes.decode("utf-8")))
    for row in reader:
        try:
            validated = AccountingCSVRow.model_validate(row)
        except (ValidationError, ValueError) as exc:
            err_msg = exc.errors()[0]["msg"] if isinstance(exc, ValidationError) else str(exc)
            log_rejection(db, "ACCOUNTING_CSV", json.dumps(row, default=str), f"Trap caught: {err_msg}")
            stats["rejected"] += 1
            continue

        stmt = select(Student.student_id).where(Student.student_id == validated.student_no)
        if not db.scalar(stmt):
            log_rejection(
                db,
                "ACCOUNTING_CSV",
                json.dumps(row, default=str),
                f"Golden Record Violation: student {validated.student_no} not in Registrar",
            )
            stats["rejected"] += 1
            continue

        is_clear = validated.balance <= Decimal("0.00")
        status = ClearanceStatus.CLEARED if is_clear else ClearanceStatus.HOLD
        remarks = f"Balance: PHP {validated.balance:.2f} (Term: {validated.term})"
        upsert_clearance(db, validated.student_no, OfficeType.ACCOUNTING, status, remarks)
        stats["processed"] += 1

    db.commit()
    return stats


def scan_drop_folder(db: Session) -> dict[str, dict[str, int]]:
    drop_dir = Path(settings.DROP_FOLDER_PATH)
    drop_dir.mkdir(parents=True, exist_ok=True)
    processed_dir = drop_dir / "processed"
    quarantine_dir = drop_dir / "quarantine"
    processed_dir.mkdir(exist_ok=True)
    quarantine_dir.mkdir(exist_ok=True)

    results: dict[str, dict[str, int]] = {}

    for file_path in sorted(drop_dir.iterdir()):
        if file_path.is_dir() or file_path.name.endswith(".manifest.json"):
            continue

        manifest_path = drop_dir / f"{file_path.name}.manifest.json"
        if not manifest_path.exists():
            continue

        try:
            if file_path.suffix.lower() == ".xml":
                results[file_path.name] = ingest_library_xml(db, file_path, manifest_path)
            elif file_path.suffix.lower() == ".csv":
                results[file_path.name] = ingest_accounting_csv(db, file_path, manifest_path)
            else:
                continue

            dest_file = processed_dir / file_path.name
            dest_manifest = processed_dir / manifest_path.name
            if dest_file.exists():
                dest_file.unlink()
            if dest_manifest.exists():
                dest_manifest.unlink()
            file_path.replace(dest_file)
            manifest_path.replace(dest_manifest)
        except SecurityError as exc:
            log_rejection(db, "DROP_FOLDER_SEC", file_path.name, str(exc))
            db.commit()
            dest_file = quarantine_dir / file_path.name
            dest_manifest = quarantine_dir / manifest_path.name
            if dest_file.exists():
                dest_file.unlink()
            if dest_manifest.exists():
                dest_manifest.unlink()
            file_path.replace(dest_file)
            if manifest_path.exists():
                manifest_path.replace(dest_manifest)
            results[file_path.name] = {"processed": 0, "rejected": 1}

    return results