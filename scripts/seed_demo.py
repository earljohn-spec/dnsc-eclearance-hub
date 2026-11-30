import hashlib
import hmac
import json
import sys
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Header, HTTPException, Response

# Ensure project root is in sys.path when executed as `python scripts/seed_demo.py`
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.config import settings


def write_signed_drop_file(drop_dir: Path, filename: str, content: str, tamper_hmac: bool = False) -> None:
    """Writes payload file and companion .manifest.json with HMAC-SHA256 signature."""
    file_path = drop_dir / filename
    manifest_path = drop_dir / f"{filename}.manifest.json"

    raw_bytes = content.encode("utf-8")
    file_path.write_bytes(raw_bytes)

    computed_hmac = hmac.new(
        settings.IMPORT_HMAC_SECRET.encode("utf-8"),
        msg=raw_bytes,
        digestmod=hashlib.sha256,
    ).hexdigest()

    if tamper_hmac:
        # Deliberately corrupt the signature to trigger R14 quarantine
        computed_hmac = "0000000000000000" + computed_hmac[16:]

    manifest_payload = {
        "filename": filename,
        "sha256_hmac": computed_hmac,
        "algorithm": "HMAC-SHA256",
    }
    manifest_path.write_text(json.dumps(manifest_payload, indent=2), encoding="utf-8")


def generate_drop_folder_bundles() -> None:
    drop_dir = Path(settings.DROP_FOLDER_PATH)
    drop_dir.mkdir(parents=True, exist_ok=True)

    # 1. Valid Library XML with 2 valid students, 1 ghost student (Golden Record violation), 1 negative book count
    library_xml_content = """<?xml version="1.0" encoding="UTF-8"?>
<LibraryClearanceBatch>
    <Record>
        <StudentID>2025-0001</StudentID>
        <UnreturnedBooks>0</UnreturnedBooks>
        <OverdueFines>0.00</OverdueFines>
    </Record>
    <Record>
        <StudentID>2025-0002</StudentID>
        <UnreturnedBooks>2</UnreturnedBooks>
        <OverdueFines>150.00</OverdueFines>
    </Record>
    <Record>
        <StudentID>2025-9999</StudentID>
        <UnreturnedBooks>0</UnreturnedBooks>
        <OverdueFines>0.00</OverdueFines>
    </Record>
    <Record>
        <StudentID>2025-0001</StudentID>
        <UnreturnedBooks>-3</UnreturnedBooks>
        <OverdueFines>0.00</OverdueFines>
    </Record>
</LibraryClearanceBatch>
"""
    write_signed_drop_file(drop_dir, "library_batch_01.xml", library_xml_content, tamper_hmac=False)

    # 2. Tampered Library XML (R14 Security Quarantine Proof)
    tampered_xml_content = """<?xml version="1.0" encoding="UTF-8"?>
<LibraryClearanceBatch>
    <Record>
        <StudentID>2025-0002</StudentID>
        <UnreturnedBooks>0</UnreturnedBooks>
        <OverdueFines>0.00</OverdueFines>
    </Record>
</LibraryClearanceBatch>
"""
    write_signed_drop_file(drop_dir, "library_tampered_02.xml", tampered_xml_content, tamper_hmac=True)

    # 3. Accounting CSV with 2 valid records, 1 ghost student, 1 non-numeric balance
    accounting_csv_content = (
        "student_id,balance,status_flag\n"
        "2025-0001,0.00,OK\n"
        "2025-0002,4500.50,UNPAID\n"
        "2025-8888,0.00,OK\n"
        "2025-0001,NOT_A_NUMBER,OK\n"
    )
    write_signed_drop_file(drop_dir, "accounting_batch_01.csv", accounting_csv_content, tamper_hmac=False)
    print(f"[SRE] Generated signed XML/CSV drop bundles in: {drop_dir.resolve()}")


# --- Mock Registrar Server with R5 Transient 503 Chaos Simulation ---
mock_registrar_app = FastAPI(title="DNSC Mock Registrar API (Source System)")
_REQUEST_COUNTER = {"count": 0}


@mock_registrar_app.get("/api/v1/masterlist")
def get_registrar_masterlist(
    response: Response,
    x_api_key: str | None = Header(default=None),
):
    if x_api_key != settings.REGISTRAR_API_KEY:
        raise HTTPException(status_code=401, detail="Invalid Registrar API Key")

    _REQUEST_COUNTER["count"] += 1
    attempt = _REQUEST_COUNTER["count"]

    # R5: Fail the first 2 attempts with 503 Service Unavailable to trigger exponential backoff
    if attempt % 3 != 0:
        response.status_code = 503
        return {"error": f"Simulated transient Registrar DB overload (Attempt {attempt}). Retry required."}

    # Attempt 3 succeeds: returns 2 valid Golden Records + 2 deliberately invalid records (R9)
    return [
        {
            "stud_no": "2025-0001",
            "name": "Dela Cruz, Juan P.",
            "course": "bsit",
            "yr_lvl": 4,
            "enrolled": True,
            "reg_clear": True,
        },
        {
            "stud_no": "2025-0002",
            "name": "Santos, Maria Clara L.",
            "course": "bsis",
            "yr_lvl": 3,
            "enrolled": True,
            "reg_clear": False,
        },
        {
            "stud_no": "INVALID-ID-FORMAT",
            "name": "Ghost Student Bad ID",
            "course": "BSIT",
            "yr_lvl": 2,
            "enrolled": True,
            "reg_clear": True,
        },
        {
            "stud_no": "2025-0003",
            "name": "Invalid Year Level Student",
            "course": "BSIT",
            "yr_lvl": 99,
            "enrolled": True,
            "reg_clear": True,
        },
    ]


if __name__ == "__main__":
    generate_drop_folder_bundles()
    print("[SRE] Starting Mock Registrar API on http://127.0.0.1:8001 (Simulating 503s on attempts 1 & 2)...")
    uvicorn.run(mock_registrar_app, host="127.0.0.1", port=8001)