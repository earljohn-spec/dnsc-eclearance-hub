import csv
import io
import xml.etree.ElementTree as StdET
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from fastapi import FastAPI, Depends, HTTPException, status, Query
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse, FileResponse, Response
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.staticfiles import StaticFiles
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
from core.schemas import (
    SignOffRequest,
    StudentClearanceResponse,
    OfficeClearanceView,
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


def _seed_initial_staff() -> None:
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        count = db.scalar(select(func.count()).select_from(StaffUser))
        if count == 0:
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
                ]
            )
            db.commit()


@asynccontextmanager
async def lifespan(app: FastAPI):
    await run_in_threadpool(_seed_initial_staff)
    yield


app = FastAPI(
    title="DNSC e-Clearance Hub API",
    version="2.0.0",
    lifespan=lifespan,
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
    return {"message": "DNSC e-Clearance Hub API is running. Access /docs for Swagger UI."}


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


def _fetch_student_with_records(db: Session, student_id: str) -> Student | None:
    stmt = (
        select(Student)
        .options(selectinload(Student.clearance_records))
        .where(Student.student_id == student_id)
    )
    return db.scalar(stmt)


@app.get("/health")
def health_check(db: Session = Depends(get_db)):
    student_count = db.scalar(select(func.count()).select_from(Student)) or 0
    return {"status": "healthy", "golden_record_students": student_count}


@app.get("/students/{student_id}/clearance", response_model=StudentClearanceResponse)
async def get_student_clearance(student_id: str, db: Session = Depends(get_db)):
    student = await run_in_threadpool(_fetch_student_with_records, db, student_id)
    if not student:
        raise HTTPException(status_code=404, detail=f"Student {student_id} not found")

    records_by_office = {r.office: r for r in student.clearance_records}
    office_views: list[OfficeClearanceView] = []
    fingerprint_tuples: list[tuple[str, str, str]] = []

    for off in OfficeType:
        rec = records_by_office.get(off)
        if rec:
            office_views.append(
                OfficeClearanceView(
                    office=rec.office,
                    status=rec.status,
                    remarks=rec.remarks,
                    updated_by=rec.updated_by,
                    updated_at=rec.updated_at,
                )
            )
            fingerprint_tuples.append((rec.office.value, rec.status.value, rec.updated_at.isoformat()))

    is_fully_cleared = (
        len(office_views) == len(OfficeType)
        and all(v.status == ClearanceStatus.CLEARED for v in office_views)
    )

    slip_token = None
    if is_fully_cleared:
        fp = compute_state_fingerprint(fingerprint_tuples)
        slip_token = generate_clearance_slip_token(
            student.student_id, student.full_name, student.program_code, fp
        )

    deadline = await calculate_clearance_deadline(date.today(), business_days=10)

    return StudentClearanceResponse(
        student_id=student.student_id,
        full_name=student.full_name,
        program=student.program_code,
        year_level=student.year_level,
        is_enrolled=student.is_enrolled,
        academic_status=student.academic_status,
        is_fully_cleared=is_fully_cleared,
        clearance_deadline=deadline,
        offices=office_views,
        clearance_slip_token=slip_token,
    )


@app.get("/students/{student_id}/hold-summary")
def get_student_hold_summary(student_id: str, db: Session = Depends(get_db)):
    student = _fetch_student_with_records(db, student_id)
    if not student:
        raise HTTPException(status_code=404, detail=f"Student {student_id} not found")

    holds = [
        {"office": r.office.value, "status": r.status.value, "remarks": r.remarks}
        for r in student.clearance_records
        if r.status in (ClearanceStatus.HOLD, ClearanceStatus.PENDING)
    ]
    return {
        "student_id": student.student_id,
        "masked_id": mask_student_id(student.student_id),
        "full_name": student.full_name,
        "hold_count": sum(1 for h in holds if h["status"] == "HOLD"),
        "pending_count": sum(1 for h in holds if h["status"] == "PENDING"),
        "active_issues": holds,
    }


@app.post("/offices/{office_id}/sign-off")
def staff_sign_off(
    office_id: OfficeType,
    payload: SignOffRequest,
    staff: StaffUser = Depends(get_current_staff),
    db: Session = Depends(get_db),
):
    if staff.office != office_id and not staff.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"User {staff.username} is not authorized to sign off for {office_id.value}",
        )

    stmt = select(Student).where(Student.student_id == payload.student_id)
    student = db.scalar(stmt)
    if not student:
        raise HTTPException(status_code=404, detail=f"Student {payload.student_id} not found in Golden Record")

    upsert_clearance(
        db=db,
        student_id=payload.student_id,
        office=office_id,
        status=payload.status,
        remarks=payload.remarks,
        updated_by=staff.username,
    )
    db.commit()
    return {
        "status": "success",
        "student_id": payload.student_id,
        "masked_id": mask_student_id(payload.student_id),
        "office": office_id,
        "new_status": payload.status,
    }


@app.get("/offices/{office_id}/queue")
def get_office_queue(
    office_id: OfficeType,
    status_filter: ClearanceStatus | None = None,
    staff: StaffUser = Depends(get_current_staff),
    db: Session = Depends(get_db),
):
    if staff.office != office_id and not staff.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"User {staff.username} cannot view queue for {office_id.value}",
        )

    stmt = select(ClearanceRecord).where(ClearanceRecord.office == office_id)
    if status_filter:
        stmt = stmt.where(ClearanceRecord.status == status_filter)
    records = db.scalars(stmt).all()

    return {
        "office": office_id.value,
        "count": len(records),
        "items": [
            {
                "student_id": r.student_id,
                "masked_id": mask_student_id(r.student_id),
                "status": r.status.value,
                "remarks": r.remarks,
                "updated_by": r.updated_by,
                "updated_at": r.updated_at,
            }
            for r in records
        ],
    }


@app.get("/reports/registrar")
def export_registrar_report(
    format: str = Query("json", pattern="^(json|csv|xml)$"),
    staff: StaffUser = Depends(get_current_staff),
    db: Session = Depends(get_db),
):
    if staff.office != OfficeType.REGISTRAR and not staff.is_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Registrar or Admin access required")

    stmt = (
        select(Student)
        .options(selectinload(Student.clearance_records))
        .order_by(Student.student_id)
    )
    students = db.scalars(stmt).all()
    rows = []
    for s in students:
        status_map = {r.office.value: r.status.value for r in s.clearance_records}
        fully_cleared = all(status_map.get(o.value) == "CLEARED" for o in OfficeType)
        rows.append(
            {
                "student_id": s.student_id,
                "masked_id": mask_student_id(s.student_id),
                "full_name": s.full_name,
                "program": s.program_code,
                "year_level": s.year_level,
                "academic_status": s.academic_status,
                "REGISTRAR": status_map.get("REGISTRAR", "PENDING"),
                "LIBRARY": status_map.get("LIBRARY", "PENDING"),
                "ACCOUNTING": status_map.get("ACCOUNTING", "PENDING"),
                "OSA": status_map.get("OSA", "PENDING"),
                "fully_cleared": fully_cleared,
            }
        )

    if format == "csv":
        output = io.StringIO()
        fieldnames = [
            "student_id", "masked_id", "full_name", "program", "year_level", "academic_status",
            "REGISTRAR", "LIBRARY", "ACCOUNTING", "OSA", "fully_cleared"
        ]
        writer = csv.DictWriter(output, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
        output.seek(0)
        return StreamingResponse(
            iter([output.getvalue()]),
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=registrar_clearance_report.csv"},
        )

    if format == "xml":
        root = StdET.Element("ClearanceReport", count=str(len(rows)))
        for row in rows:
            s_elem = StdET.SubElement(root, "Student", id=str(row["student_id"]), masked=str(row["masked_id"]))
            for k, v in row.items():
                if k not in ("student_id", "masked_id"):
                    child = StdET.SubElement(s_elem, k)
                    child.text = str(v)
        xml_bytes = StdET.tostring(root, encoding="utf-8", xml_declaration=True)
        return Response(
            content=xml_bytes,
            media_type="application/xml",
            headers={"Content-Disposition": "attachment; filename=registrar_clearance_report.xml"},
        )

    return {"count": len(rows), "records": rows}


@app.get("/verify-slip")
def verify_clearance_slip(token: str, db: Session = Depends(get_db)):
    try:
        claims = decode_clearance_slip_token(token)
    except SecurityError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    student_id = claims["sub"]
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
            detail="Clearance slip state fingerprint mismatch; re-issue required.",
        )

    return {
        "valid": True,
        "student_id": student_id,
        "masked_id": mask_student_id(student_id),
        "name": claims["name"],
        "program": claims["prog"],
    }


@app.get("/admin/audit-logs")
def get_masked_audit_logs(
    staff: StaffUser = Depends(get_current_staff),
    db: Session = Depends(get_db),
):
    if not staff.is_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin privileges required")

    records = db.scalars(
        select(ClearanceRecord).order_by(ClearanceRecord.updated_at.desc()).limit(50)
    ).all()
    rejections = db.scalars(
        select(IngestionRejectionLog).order_by(IngestionRejectionLog.created_at.desc()).limit(50)
    ).all()

    return {
        "clearance_audit_trail": [
            {
                "masked_student_id": mask_student_id(r.student_id),
                "office": r.office.value,
                "status": r.status.value,
                "remarks": r.remarks,
                "updated_by": r.updated_by,
                "updated_at": r.updated_at,
            }
            for r in records
        ],
        "rejection_audit_trail": [
            {
                "source": rej.source,
                "reason": rej.reason,
                "created_at": rej.created_at,
            }
            for rej in rejections
        ],
    }


@app.post("/admin/trigger-import")
async def trigger_import_pipeline(
    poll_registrar: bool = False,
    staff: StaffUser = Depends(get_current_staff),
    db: Session = Depends(get_db),
):
    if not staff.is_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin privileges required")

    if poll_registrar:
        raw_students = await fetch_all_registrar_students()
        reg_stats = await run_in_threadpool(process_registrar_records, db, raw_students)
    else:
        reg_stats = {"skipped": 1}

    drop_stats = await run_in_threadpool(scan_drop_folder, db)

    def _get_summary(session: Session):
        rejections = session.scalars(
            select(IngestionRejectionLog).order_by(IngestionRejectionLog.created_at.desc()).limit(20)
        ).all()
        hold_counts = {}
        for off in OfficeType:
            cnt = session.scalar(
                select(func.count()).select_from(ClearanceRecord).where(
                    ClearanceRecord.office == off,
                    ClearanceRecord.status == ClearanceStatus.HOLD,
                )
            )
            hold_counts[off.value] = cnt or 0
        return rejections, hold_counts

    rejections, hold_summary = await run_in_threadpool(_get_summary, db)
    return {
        "registrar_poll": reg_stats,
        "drop_folder": drop_stats,
        "hold_summary_by_office": hold_summary,
        "recent_rejections": [
            {"source": r.source, "reason": r.reason, "payload": r.raw_payload, "time": r.created_at}
            for r in rejections
        ],
    }
