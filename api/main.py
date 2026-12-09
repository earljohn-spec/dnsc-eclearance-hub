import re
import csv
import io
import xml.etree.ElementTree as StdET
from contextlib import asynccontextmanager
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Optional, List, Dict, Any
from fastapi import FastAPI, Depends, HTTPException, status, Query, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse, FileResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import select, func
from sqlalchemy.orm import Session, selectinload
from core.database import Base, engine, get_db, SessionLocal
from core.models import (
    Student,
    ClearanceRecord,
    StaffUser,
    IngestionRejectionLog,
    OfficeType,
    ClearanceStatus,
)
from security.crypto import (
    hash_password,
    verify_password,
    generate_clearance_slip_token,
    decode_clearance_slip_token,
    compute_state_fingerprint,
    mask_student_id,
    SecurityError,
)
from services.holidays import calculate_clearance_deadline
from importers.pipeline import (
    scan_drop_folder,
    fetch_all_registrar_students,
    process_registrar_records,
    upsert_clearance,
)
# ---------------------------------------------------------------------------
# Local Schemas (Avoids importing missing core.schemas)
# ---------------------------------------------------------------------------
class SignOffPayload(BaseModel):
    student_id: str
    remarks: Optional[str] = "Cleared through Hub UI"
    status: Optional[ClearanceStatus] = ClearanceStatus.CLEARED

class VerifySlipPayload(BaseModel):
    token: Optional[str] = None

# ---------------------------------------------------------------------------
# Initial Staff User Seeding
# ---------------------------------------------------------------------------
def _seed_initial_staff() -> None:
    """Seeds the 4 default staff roles on startup if the database is fresh."""
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        count = db.scalar(select(func.count()).select_from(StaffUser))
        if count == 0:
            db.add_all([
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
                    username="accounting_staff",
                    password_hash=hash_password("AccPass!2025"),
                    office=OfficeType.ACCOUNTING,
                    is_admin=False,
                ),
                StaffUser(
                    username="registrar_admin",
                    password_hash=hash_password("RegAdmin!2025"),
                    office=OfficeType.REGISTRAR,
                    is_admin=True,
                ),
            ])
            db.commit()

# ---------------------------------------------------------------------------
# Application Lifespan & Instance
# ---------------------------------------------------------------------------
@asynccontextmanager
async def lifespan(app: FastAPI):
    await run_in_threadpool(_seed_initial_staff)
    yield

app = FastAPI(
    title="DNSC e-Clearance Hub API",
    description="Backend Integration Engine for Davao del Norte State College",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

static_dir = Path(__file__).parent.parent / "static"
if static_dir.exists():
    app.mount("/static", StaticFiles(directory=static_dir), name="static")

security_basic = HTTPBasic()

@app.get("/", include_in_schema=False)
async def serve_index_ui():
    index_file = static_dir / "index.html"
    if index_file.exists():
        return FileResponse(index_file)
    return {"message": "DNSC e-Clearance Hub API is running."}

# ---------------------------------------------------------------------------
# Auth Helpers
# ---------------------------------------------------------------------------
def get_current_staff(
    credentials: HTTPBasicCredentials = Depends(security_basic),
    db: Session = Depends(get_db),
) -> StaffUser:
    stmt = select(StaffUser).where(StaffUser.username == credentials.username)
    user = db.scalar(stmt)
    if not user or not verify_password(credentials.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
            headers={"WWW-Authenticate": "Basic"},
        )
    return user

def _extract_amount_due(remarks: Optional[str]) -> float:
    """Extracts monetary dues (fines or balances) embedded in hold remarks."""
    if not remarks:
        return 0.0
    m = re.search(r"(?:Fines|Balance):\s*(?:PHP\s*)?([0-9,]+(?:\.[0-9]{1,2})?)", remarks, re.IGNORECASE)
    if m:
        try:
            return float(m.group(1).replace(",", ""))
        except ValueError:
            return 0.0
    return 0.0

def _resolve_office(office_id: str) -> OfficeType:
    try:
        return OfficeType[office_id.upper()]
    except (KeyError, AttributeError):
        try:
            return OfficeType(office_id.upper())
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Invalid office identifier '{office_id}'. Permitted: REGISTRAR, LIBRARY, ACCOUNTING, OSA"
            )

def _fetch_student_with_records(db: Session, student_id: str) -> Student | None:
    stmt = (
        select(Student)
        .options(selectinload(Student.clearance_records))
        .where(Student.student_id == student_id)
    )
    return db.scalar(stmt)

# ---------------------------------------------------------------------------
# Core Endpoints
# ---------------------------------------------------------------------------
@app.get("/health")
def health_check(db: Session = Depends(get_db)):
    student_count = db.scalar(select(func.count()).select_from(Student)) or 0
    return {"status": "healthy", "golden_record_students": student_count}

@app.get("/clearance/status/{student_id}")
async def get_clearance_status(
    student_id: str,
    auth_factor: Optional[str] = Query(None, description="Registered DNSC institutional email or student surname for 2FA identity challenge"),
    db: Session = Depends(get_db),
):
    student = db.scalar(
        select(Student).where(Student.student_id == student_id)
    )
    if not student:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student record not found")

    # Enforce Knowledge-Based 2FA Challenge under RA 10173 if supplied
    if auth_factor:
        norm_factor = auth_factor.strip().lower()
        stud_email = getattr(student, "email", None) or ""
        email_match = bool(stud_email and stud_email.strip().lower() == norm_factor)
        stud_full_name = getattr(student, "full_name", None) or getattr(student, "name", "") or ""
        name_tokens = [tok.strip(",. ").lower() for tok in re.split(r"[\s,.]+", stud_full_name) if tok.strip(",. ")]
        name_match = (
            norm_factor in name_tokens
            or norm_factor == stud_full_name.strip().lower()
            or norm_factor in stud_full_name.strip().lower()
        )
        if not (email_match or name_match):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Identity verification challenge failed. Provided institutional email or surname does not match student records.",
            )

    records = db.scalars(
        select(ClearanceRecord).where(ClearanceRecord.student_id == student.student_id)
    ).all()

    records_by_office = {
        (r.office.value if hasattr(r.office, "value") else str(r.office)): r for r in records
    }

    # Calculate statutory SLA compliance target date (10 business days via Nager.Date API)
    try:
        deadline = await calculate_clearance_deadline(date.today(), business_days=10)
        deadline_str = deadline.isoformat() if hasattr(deadline, "isoformat") else str(deadline)
    except Exception:
        import datetime as _dt
        deadline_str = (date.today() + _dt.timedelta(days=14)).isoformat()

    is_overall_cleared = len(records) > 0 and all(c.status == ClearanceStatus.CLEARED for c in records)
    clearance_token = None
    display_name = getattr(student, "full_name", None) or getattr(student, "name", None) or student.student_id
    prog_display = getattr(student, "program_code", None) or getattr(student, "program_name", "N/A")
    masked_id_str = mask_student_id(student.student_id)

    if is_overall_cleared:
        records_state = [
            (
                c.office.value if hasattr(c.office, "value") else str(c.office),
                c.status.value if hasattr(c.status, "value") else str(c.status),
                c.updated_at.isoformat() if c.updated_at else "",
            )
            for c in records
        ]
        state_fp = compute_state_fingerprint(records_state)
        clearance_token = generate_clearance_slip_token(student.student_id, display_name, prog_display, state_fp)

    office_views = []
    clearances_compat = []
    for off_enum in OfficeType:
        off_key = off_enum.value
        rec = records_by_office.get(off_key)
        if rec:
            st_val = rec.status.value if hasattr(rec.status, "value") else str(rec.status)
            remarks_val = rec.remarks or ""
            reason_val = remarks_val if st_val == "HOLD" else ("Pending office action" if st_val == "PENDING" else remarks_val)
            cleared_by_val = rec.updated_by if st_val == "CLEARED" else None
            cleared_at_val = rec.updated_at.isoformat() if (rec.updated_at and st_val == "CLEARED") else (rec.updated_at.isoformat() if rec.updated_at else None)

            amt_due = _extract_amount_due(remarks_val) if st_val == "HOLD" else 0.0
            office_views.append({
                "office": off_key,
                "status": st_val,
                "hold_reason": remarks_val if st_val == "HOLD" else None,
                "reason": reason_val,
                "remarks": remarks_val,
                "cleared_by": cleared_by_val,
                "cleared_at": cleared_at_val,
                "amount_due": amt_due,
                "updated_at": rec.updated_at.isoformat() if rec.updated_at else None,
            })
            clearances_compat.append({
                "office": off_key,
                "status": st_val,
                "reason": reason_val,
                "remarks": remarks_val,
                "amount_due": amt_due,
                "updated_at": rec.updated_at.isoformat() if rec.updated_at else None,
            })
        else:
            office_views.append({
                "office": off_key,
                "status": "PENDING",
                "hold_reason": None,
                "reason": "Pending office action",
                "remarks": "Pending office action",
                "cleared_by": None,
                "cleared_at": None,
                "amount_due": 0.0,
                "updated_at": None,
            })
            clearances_compat.append({
                "office": off_key,
                "status": "PENDING",
                "reason": "Pending office action",
                "remarks": "Pending office action",
                "amount_due": 0.0,
                "updated_at": None,
            })

    return {
        "student_id": student.student_id,
        "masked_id": masked_id_str,
        "name": display_name,
        "full_name": display_name,
        "program": prog_display,
        "year_level": getattr(student, "year_level", 1),
        "status": "CLEARED" if is_overall_cleared else "PENDING_HOLDS",
        "is_cleared": is_overall_cleared,
        "is_fully_cleared": is_overall_cleared,
        "is_overall_cleared": is_overall_cleared,
        "clearance_token": clearance_token,
        "clearance_slip_token": clearance_token,
        "target_completion_date": deadline_str,
        "clearance_deadline": deadline_str,
        "business_days_remaining": 10,
        "offices": office_views,
        "clearances": clearances_compat,
        "academic_year": "2026-2027",
        "semester": "First Semester",
    }

@app.get("/students/{student_id}/clearance")
async def get_student_clearance(student_id: str, db: Session = Depends(get_db)):
    student = await run_in_threadpool(_fetch_student_with_records, db, student_id)
    if not student:
        raise HTTPException(status_code=404, detail=f"Student ID '{student_id}' not found.")

    records_by_office = {r.office: r for r in student.clearance_records}
    office_views = []
    fingerprint_tuples = []

    for off in OfficeType:
        rec = records_by_office.get(off)
        if rec:
            office_views.append({
                "office": rec.office.value,
                "status": rec.status.value,
                "hold_reason": rec.remarks if rec.status == ClearanceStatus.HOLD else None,
                "remarks": rec.remarks,
                "cleared_by": rec.updated_by if rec.status == ClearanceStatus.CLEARED else None,
                "cleared_at": rec.updated_at.isoformat() if rec.updated_at else None,
            })
            fingerprint_tuples.append((rec.office.value, rec.status.value, rec.updated_at.isoformat()))
        else:
            office_views.append({
                "office": off.value,
                "status": "PENDING",
                "hold_reason": "Pending office review",
                "remarks": "Pending office review",
                "cleared_by": None,
                "cleared_at": None,
            })

    is_fully_cleared = (
        len(office_views) == len(OfficeType)
        and all(v["status"] == "CLEARED" for v in office_views)
    )

    slip_token = None
    if is_fully_cleared:
        fp = compute_state_fingerprint(fingerprint_tuples)
        slip_token = generate_clearance_slip_token(
            student.student_id, student.full_name, student.program_code, fp
        )

    deadline = await calculate_clearance_deadline(date.today(), business_days=10)
    deadline_str = deadline.isoformat() if hasattr(deadline, "isoformat") else str(deadline)

    return {
        "student_id": student.student_id,
        "masked_id": mask_student_id(student.student_id),
        "full_name": student.full_name,
        "first_name": student.full_name.split()[0] if student.full_name else "",
        "last_name": student.full_name.split()[-1] if student.full_name else "",
        "program": student.program_code,
        "year_level": student.year_level,
        "is_enrolled": getattr(student, "is_enrolled", True),
        "academic_status": getattr(student, "academic_status", "Regular"),
        "is_cleared": is_fully_cleared,
        "is_fully_cleared": is_fully_cleared,
        "target_completion_date": deadline_str,
        "clearance_deadline": deadline_str,
        "business_days_remaining": 10,
        "offices": office_views,
        "clearance_slip_token": slip_token,
    }


@app.get("/students/{student_id}/hold-summary")
def get_student_hold_summary(student_id: str, db: Session = Depends(get_db)):
    student = db.scalar(select(Student).where(Student.student_id == student_id))
    if not student:
        raise HTTPException(status_code=404, detail=f"Student {student_id} not found")
    records = db.scalars(select(ClearanceRecord).where(ClearanceRecord.student_id == student_id)).all()
    pending_count = sum(1 for r in records if r.status != ClearanceStatus.CLEARED)
    return {
        "student_id": student.student_id,
        "masked_id": mask_student_id(student.student_id),
        "pending_count": pending_count,
        "records": [
            {
                "office": r.office.value,
                "status": r.status.value,
                "remarks": r.remarks,
            }
            for r in records
        ],
    }

@app.get("/offices/{office_id}/queue")
def get_office_queue(
    office_id: str,
    staff: StaffUser = Depends(get_current_staff),
    db: Session = Depends(get_db),
):
    target_office = _resolve_office(office_id)
    if staff.office != target_office and not staff.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"User {staff.username} cannot view queue for {target_office.value}",
        )

    stmt = select(ClearanceRecord).where(
        ClearanceRecord.office == target_office,
        ClearanceRecord.status != ClearanceStatus.CLEARED,
    )
    records = db.scalars(stmt).all()

    items = []
    for r in records:
        stu = db.scalar(select(Student).where(Student.student_id == r.student_id))
        amt = _extract_amount_due(r.remarks)
        items.append({
            "student_id": r.student_id,
            "masked_id": mask_student_id(r.student_id),
            "student_name": stu.full_name if stu else "Unknown Student",
            "program": stu.program_code if stu else "—",
            "office": target_office.value,
            "status": r.status.value,
            "hold_reason": r.remarks or "Active hold",
            "amount_due": f"{amt:.2f}",
            "updated_by": r.updated_by,
            "updated_at": r.updated_at.isoformat() if r.updated_at else None,
        })
    return {"count": len(items), "items": items}

@app.post("/offices/{office_id}/sign-off")
def staff_sign_off(
    office_id: str,
    payload: SignOffPayload,
    staff: StaffUser = Depends(get_current_staff),
    db: Session = Depends(get_db),
):
    target_office = _resolve_office(office_id)
    if staff.office != target_office and not staff.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"User {staff.username} is not authorized to sign off for {target_office.value}",
        )

    stmt = select(Student).where(Student.student_id == payload.student_id)
    student = db.scalar(stmt)
    if not student:
        raise HTTPException(status_code=404, detail=f"Student {payload.student_id} not found in Golden Record")

    upsert_clearance(
        db=db,
        student_id=payload.student_id,
        office=target_office,
        status=payload.status or ClearanceStatus.CLEARED,
        remarks=payload.remarks,
        updated_by=staff.username,
    )
    db.commit()

    return {
        "status": "success",
        "student_id": payload.student_id,
        "masked_id": mask_student_id(payload.student_id),
        "office": target_office.value,
        "new_status": "CLEARED",
        "cleared_by": staff.username,
    }

@app.post("/verify-slip")
@app.get("/verify-slip")
def verify_clearance_slip(
    payload: Optional[VerifySlipPayload] = None,
    token: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    actual_token = (payload.token if payload and payload.token else None) or token
    if not actual_token:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Token is required")

    try:
        claims = decode_clearance_slip_token(actual_token)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cryptographic Verification Failed: {str(exc)}"
        )

    student_id = claims.get("sub")
    stmt = select(ClearanceRecord).where(ClearanceRecord.student_id == student_id)
    records = db.scalars(stmt).all()

    if len(records) != len(OfficeType) or any(r.status != ClearanceStatus.CLEARED for r in records):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Clearance slip revoked: one or more offices are no longer CLEARED.",
        )

    live_fp = compute_state_fingerprint(
        [(r.office.value, r.status.value, r.updated_at.isoformat()) for r in records]
    )
    if live_fp != claims.get("fp"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Clearance slip state fingerprint mismatch: Records modified after issuance.",
        )

    return {
        "valid": True,
        "status": "VALID",
        "message": "Clearance Certificate is Authentic and Cryptographically Valid",
        "student_id": student_id,
        "masked_id": mask_student_id(student_id),
        "student_name": claims.get("name", "Unknown"),
        "program": claims.get("prog", claims.get("program", "Unknown")),
        "issued_at": datetime.fromtimestamp(claims.get("iat", 0), tz=timezone.utc).isoformat() if claims.get("iat") else date.today().isoformat(),
        "expires_at": datetime.fromtimestamp(claims.get("exp", 0), tz=timezone.utc).isoformat() if claims.get("exp") else date.today().isoformat(),
        "state_fingerprint": live_fp,
    }

@app.get("/admin/quarantine-log")
def get_quarantine_log(
    staff: StaffUser = Depends(get_current_staff),
    db: Session = Depends(get_db),
):
    if not staff.is_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin privileges required")
    rejections = db.scalars(
        select(IngestionRejectionLog).order_by(IngestionRejectionLog.created_at.desc()).limit(50)
    ).all()
    return [
        {
            "id": r.id,
            "office": r.source,
            "source_identifier": r.raw_payload or "N/A",
            "rejection_reason": r.reason,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rejections
    ]

@app.get("/admin/audit-logs")
def get_clearance_audit_logs(
    staff: StaffUser = Depends(get_current_staff),
    db: Session = Depends(get_db),
):
    if not staff.is_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin privileges required")
    records = db.scalars(
        select(ClearanceRecord).order_by(ClearanceRecord.updated_at.desc())
    ).all()
    trail = [
        {
            "student_id": r.student_id,
            "masked_student_id": mask_student_id(r.student_id),
            "office": r.office.value,
            "status": r.status.value,
            "remarks": r.remarks,
            "updated_by": r.updated_by,
            "updated_at": r.updated_at.isoformat() if r.updated_at else None,
        }
        for r in records
    ]
    return {"clearance_audit_trail": trail}

@app.post("/admin/trigger-import")
async def trigger_import_pipeline(
    poll_registrar: bool = True,
    staff: StaffUser = Depends(get_current_staff),
    db: Session = Depends(get_db),
):
    if not staff.is_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin privileges required")
    raw_students = await fetch_all_registrar_students()
    reg_stats = await run_in_threadpool(process_registrar_records, db, raw_students)
    drop_stats = await run_in_threadpool(scan_drop_folder, db)
    total_holds = db.scalar(
        select(func.count()).select_from(ClearanceRecord).where(ClearanceRecord.status != ClearanceStatus.CLEARED)
    ) or 0
    total_students = db.scalar(select(func.count()).select_from(Student)) or 0
    total_lib = db.scalar(
        select(func.count()).select_from(ClearanceRecord).where(ClearanceRecord.office == OfficeType.LIBRARY)
    ) or 0
    total_acc = db.scalar(
        select(func.count()).select_from(ClearanceRecord).where(ClearanceRecord.office == OfficeType.ACCOUNTING)
    ) or 0

    lib_processed = sum(
        v.get("records_processed", v.get("ingested", 0))
        for k, v in drop_stats.items()
        if "lib" in k.lower()
    )
    acc_processed = sum(
        v.get("records_processed", v.get("ingested", 0))
        for k, v in drop_stats.items()
        if "acc" in k.lower()
    )
    lib_count = lib_processed if lib_processed > 0 else (drop_stats.get("library", {}).get("ingested", drop_stats.get("library", {}).get("records_processed", 0)) or total_lib)
    acc_count = acc_processed if acc_processed > 0 else (drop_stats.get("accounting", {}).get("ingested", drop_stats.get("accounting", {}).get("records_processed", 0)) or total_acc)
    reg_count = reg_stats.get("synced", reg_stats.get("imported", len(raw_students)))
    hold_summary = {}
    for off in OfficeType:
        cnt = db.scalar(
            select(func.count()).select_from(ClearanceRecord).where(
                ClearanceRecord.office == off,
                ClearanceRecord.status != ClearanceStatus.CLEARED,
            )
        )
        hold_summary[off.value] = cnt or 0
    return {
        "status": "success",
        "registrar": {
            "imported_count": reg_count,
            "synced": reg_count,
            "total_fetched": len(raw_students),
        },
        "library": {
            "records_processed": lib_count,
            "ingested": lib_count,
        },
        "accounting": {
            "records_processed": acc_count,
            "ingested": acc_count,
        },
        "total_students": total_students,
        "total_library": total_lib,
        "total_accounting": total_acc,
        "total_holds": total_holds,
        "hold_summary_by_office": hold_summary,
    }
@app.get("/reports/clearance-summary")
@app.get("/reports/registrar")
def export_reports(
    format: str = Query("json", pattern="^(json|csv|xml)$"),
    db: Session = Depends(get_db),
):
    students = db.scalars(
        select(Student).options(selectinload(Student.clearance_records)).order_by(Student.student_id)
    ).all()
    records = []
    for s in students:
        status_map = {r.office.value: r.status.value for r in s.clearance_records}
        is_cleared = len(status_map) > 0 and all(status_map.get(o.value) == "CLEARED" for o in OfficeType)
        records.append({
            "student_id": s.student_id,
            "masked_id": mask_student_id(s.student_id),
            "name": s.full_name,
            "program": s.program_code,
            "year_level": s.year_level,
            "status": "CLEARED" if is_cleared else "HOLD",
            "fully_cleared": is_cleared,
        })
    if format == "csv":
        out = io.StringIO()
        w = csv.DictWriter(out, fieldnames=["student_id", "masked_id", "name", "program", "year_level", "status", "fully_cleared"])
        w.writeheader()
        w.writerows(records)
        return Response(content="\ufeff" + out.getvalue(), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": "attachment; filename=dnsc_clearance_summary_2026.csv"})
    if format == "xml":
        root = StdET.Element("ClearanceReport")
        for r in records:
            el = StdET.SubElement(root, "Student", id=r["student_id"], masked=r["masked_id"])
            for k, v in r.items():
                c = StdET.SubElement(el, k)
                c.text = str(v)
        return Response(content=StdET.tostring(root, encoding="utf-8"), media_type="application/xml")
    return {"records": records}
