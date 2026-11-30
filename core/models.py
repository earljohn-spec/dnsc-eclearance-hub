import enum
from datetime import datetime, timezone
from sqlalchemy import (
    String,
    Integer,
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    UniqueConstraint,
    Index,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from core.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class OfficeType(str, enum.Enum):
    REGISTRAR = "REGISTRAR"
    LIBRARY = "LIBRARY"
    ACCOUNTING = "ACCOUNTING"
    OSA = "OSA"


class ClearanceStatus(str, enum.Enum):
    CLEARED = "CLEARED"
    PENDING = "PENDING"
    HOLD = "HOLD"


class Student(Base):
    __tablename__ = "students"

    student_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    program_code: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    program_name: Mapped[str] = mapped_column(String(150), nullable=False)
    year_level: Mapped[int] = mapped_column(Integer, nullable=False)
    email: Mapped[str | None] = mapped_column(String(120), nullable=True)
    academic_status: Mapped[str] = mapped_column(String(20), default="ENROLLED", nullable=False)
    is_enrolled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    clearance_records: Mapped[list["ClearanceRecord"]] = relationship(
        "ClearanceRecord", back_populates="student", cascade="all, delete-orphan"
    )


class ClearanceRecord(Base):
    __tablename__ = "clearance_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    student_id: Mapped[str] = mapped_column(
        String(20), ForeignKey("students.student_id", ondelete="CASCADE"), nullable=False
    )
    office: Mapped[OfficeType] = mapped_column(Enum(OfficeType), nullable=False)
    status: Mapped[ClearanceStatus] = mapped_column(
        Enum(ClearanceStatus), default=ClearanceStatus.PENDING, nullable=False
    )
    remarks: Mapped[str | None] = mapped_column(String(255), nullable=True)
    updated_by: Mapped[str] = mapped_column(String(60), default="SYSTEM_IMPORT", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    student: Mapped["Student"] = relationship("Student", back_populates="clearance_records")

    __table_args__ = (
        UniqueConstraint("student_id", "office", name="uq_student_office"),
        Index("ix_clearance_student_status", "student_id", "status"),
        Index("ix_clearance_office_status", "office", "status"),
    )


class IngestionRejectionLog(Base):
    __tablename__ = "ingestion_rejections"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    raw_payload: Mapped[str] = mapped_column(Text, nullable=False)
    reason: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)


class StaffUser(Base):
    __tablename__ = "staff_users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    office: Mapped[OfficeType] = mapped_column(Enum(OfficeType), nullable=False)
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)