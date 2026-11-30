import re
from datetime import datetime, date
from decimal import Decimal, InvalidOperation
from typing import Any
from pydantic import BaseModel, Field, field_validator, model_validator
from core.models import OfficeType, ClearanceStatus

STUDENT_ID_REGEX = re.compile(r"^\d{4}-\d{5}$")
NAME_FORMAT_REGEX = re.compile(r"^[A-Z\s\-]+,\s+[A-Za-z\s\.\-]+(?:\s+[A-Za-z0-9\.\-]+)*$")

PROGRAM_CANONICAL_MAP = {
    "IT": "BSIT",
    "IS": "BSIS",
    "CRIM": "BSCRIM",
    "AGRI": "BSA",
    "EDMATH": "BSED-MATH",
    "BSIT": "BSIT",
    "BSIS": "BSIS",
    "BSCRIM": "BSCRIM",
    "BSA": "BSA",
    "BSED-MATH": "BSED-MATH",
    "BSMB": "BSMB",
    "BSF": "BSF",
    "BSFT": "BSFT",
    "BPA": "BPA",
    "BTLED": "BTLED",
    "BSED-ENG": "BSED-ENG",
    "BSED-FIL": "BSED-FIL",
    "BSED": "BSED",
}


class RegistrarStudentItem(BaseModel):
    student_id: str
    last_name: str = Field(min_length=1, max_length=80)
    first_name: str = Field(min_length=1, max_length=80)
    middle_initial: str | None = Field(default=None, max_length=10)
    program_code: str
    program_name: str
    year_level: int = Field(ge=1, le=6)
    email: str | None = None
    status: str

    @model_validator(mode="before")
    @classmethod
    def normalize_fields(cls, data: Any) -> Any:
        if isinstance(data, dict):
            data = dict(data)
            if "student_id" not in data and "student_no" in data:
                data["student_id"] = data["student_no"]
            if "student_id" not in data and "studentNo" in data:
                data["student_id"] = data["studentNo"]
            if "program_code" not in data and "program" in data:
                data["program_code"] = data["program"]
            if "program_name" not in data and "program_code" in data:
                data["program_name"] = data["program_code"]
        return data

    @field_validator("student_id")
    @classmethod
    def validate_student_id(cls, v: str) -> str:
        cleaned = str(v).strip()
        if not STUDENT_ID_REGEX.match(cleaned):
            raise ValueError(f"Malformed student ID format: {cleaned}")
        return cleaned

    @field_validator("program_code")
    @classmethod
    def validate_program(cls, v: str) -> str:
        code = str(v).strip().upper()
        if code not in PROGRAM_CANONICAL_MAP:
            raise ValueError(f"Unknown academic program code: {code}")
        return PROGRAM_CANONICAL_MAP[code]

    @property
    def full_name(self) -> str:
        mi = f" {self.middle_initial.strip()}." if self.middle_initial and self.middle_initial.strip() else ""
        return f"{self.last_name.strip()}, {self.first_name.strip()}{mi}"


class AccountingCSVRow(BaseModel):
    student_no: str
    name: str
    term: str
    assessed: Decimal
    paid: Decimal
    balance: Decimal
    last_payment_date: date | None = None

    @model_validator(mode="before")
    @classmethod
    def parse_and_sanitize(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data

        def parse_curr(val: Any, field_name: str) -> Decimal:
            if isinstance(val, (int, float, Decimal)):
                return Decimal(str(val))
            if isinstance(val, str):
                cleaned = val.replace(",", "").replace('"', "").strip()
                if not cleaned:
                    return Decimal("0.00")
                try:
                    return Decimal(cleaned)
                except InvalidOperation as exc:
                    raise ValueError(f"Non-numeric currency amount in {field_name}: '{val}'") from exc
            raise ValueError(f"Invalid currency type in {field_name}: {type(val)}")

        def parse_date(val: Any) -> date | None:
            if not val or not str(val).strip():
                return None
            raw = str(val).strip()
            try:
                return datetime.strptime(raw, "%Y-%m-%d").date()
            except ValueError as exc:
                raise ValueError(f"Invalid ISO date format: '{raw}'") from exc

        return {
            "student_no": str(data.get("StudentNo", data.get("student_no", ""))).strip(),
            "name": str(data.get("Name", data.get("name", ""))).strip(),
            "term": str(data.get("Term", data.get("term", ""))).strip(),
            "assessed": parse_curr(data.get("Assessed", data.get("assessed", "0")), "Assessed"),
            "paid": parse_curr(data.get("Paid", data.get("paid", "0")), "Paid"),
            "balance": parse_curr(data.get("Balance", data.get("balance", "0")), "Balance"),
            "last_payment_date": parse_date(data.get("LastPaymentDate", data.get("last_payment_date"))),
        }

    @field_validator("student_no")
    @classmethod
    def validate_id(cls, v: str) -> str:
        if not STUDENT_ID_REGEX.match(v):
            raise ValueError(f"Invalid student ID format: {v}")
        return v


class LibraryBorrowerItem(BaseModel):
    card: str
    name: str
    student_no: str
    program: str
    year_level: int = Field(ge=1, le=6)
    email: str | None = None
    last_borrowed: date | None = None
    unreturned_books: int = Field(ge=0)
    unpaid_fines: Decimal = Field(ge=Decimal("0.00"))

    @field_validator("student_no")
    @classmethod
    def validate_id(cls, v: str) -> str:
        cleaned = v.strip()
        if not STUDENT_ID_REGEX.match(cleaned):
            raise ValueError(f"Malformed library student number: {cleaned}")
        return cleaned

    @field_validator("name")
    @classmethod
    def validate_name_format(cls, v: str) -> str:
        cleaned = v.strip()
        if not NAME_FORMAT_REGEX.match(cleaned):
            raise ValueError(f"Name not in 'LAST, First M.' format: {cleaned}")
        return cleaned

    @field_validator("program")
    @classmethod
    def validate_program(cls, v: str) -> str:
        code = v.strip().upper()
        if code not in PROGRAM_CANONICAL_MAP:
            raise ValueError(f"Unknown academic program code: {code}")
        return PROGRAM_CANONICAL_MAP[code]

    @model_validator(mode="before")
    @classmethod
    def parse_library_date(cls, data: Any) -> Any:
        if isinstance(data, dict):
            data = dict(data)
            if "last_borrowed" in data:
                raw_date = str(data["last_borrowed"]).strip()
                if raw_date:
                    try:
                        data["last_borrowed"] = datetime.strptime(raw_date, "%m/%d/%Y").date()
                    except ValueError as exc:
                        raise ValueError(f"Impossible or invalid calendar date: {raw_date}") from exc
                else:
                    data["last_borrowed"] = None
        return data


class SignOffRequest(BaseModel):
    student_id: str
    status: ClearanceStatus
    remarks: str | None = Field(default=None, max_length=255)


class OfficeClearanceView(BaseModel):
    office: OfficeType
    status: ClearanceStatus
    remarks: str | None
    updated_by: str
    updated_at: datetime


class StudentClearanceResponse(BaseModel):
    student_id: str
    full_name: str
    program: str
    year_level: int
    is_enrolled: bool
    academic_status: str
    is_fully_cleared: bool
    clearance_deadline: date
    offices: list[OfficeClearanceView]
    clearance_slip_token: str | None = None
