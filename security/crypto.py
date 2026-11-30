import hashlib
import hmac
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
import bcrypt
import jwt
from core.config import settings


class SecurityError(Exception):
    pass


def hash_password(plain_password: str) -> str:
    """R12: Pre-hashes with SHA-256 to prevent bcrypt 72-byte truncation."""
    pre_hashed = hashlib.sha256(plain_password.encode("utf-8")).hexdigest().encode("ascii")
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(pre_hashed, salt).decode("ascii")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    pre_hashed = hashlib.sha256(plain_password.encode("utf-8")).hexdigest().encode("ascii")
    return bcrypt.checkpw(pre_hashed, hashed_password.encode("ascii"))


def verify_drop_file_manifest(file_path: Path, manifest_path: Path) -> bytes:
    """
    R14: Exact implementation of the official IT312 verify_manifest.py contract.
    Step 1: Verify HMAC signature of the canonicalized manifest JSON (without signature key).
    Step 2: Verify SHA-256 hash of payload file matches manifest 'sha256'.
    """
    if not file_path.exists() or not manifest_path.exists():
        raise SecurityError(f"Missing payload or manifest file for {file_path.name}")

    try:
        manifest_data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise SecurityError(f"Malformed manifest JSON {manifest_path.name}: {exc}") from exc

    required_keys = {"file", "source", "sha256", "signature"}
    if not required_keys.issubset(manifest_data.keys()):
        raise SecurityError(f"Manifest {manifest_path.name} missing required contract keys: {required_keys}")

    if manifest_data["file"] != file_path.name:
        raise SecurityError(
            f"Manifest file mismatch: declared {manifest_data['file']}, found {file_path.name}"
        )

    # Step 1: Canonicalize manifest body without 'signature'
    body = json.dumps(
        {k: v for k, v in manifest_data.items() if k != "signature"},
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")

    key = settings.STARTER_HMAC_KEY.encode("utf-8")
    expected_sig = hmac.new(key, body, hashlib.sha256).hexdigest()

    if not hmac.compare_digest(expected_sig, manifest_data["signature"]):
        raise SecurityError(f"REJECTED {file_path.name}: manifest signature invalid")

    # Step 2: Verify raw file SHA-256 digest
    raw_bytes = file_path.read_bytes()
    computed_file_sha256 = hashlib.sha256(raw_bytes).hexdigest()

    if computed_file_sha256 != manifest_data["sha256"]:
        raise SecurityError(f"REJECTED {file_path.name}: file altered after signing (hash mismatch)")

    return raw_bytes


# Alias for backward compatibility
verify_file_manifest = verify_drop_file_manifest


def generate_clearance_slip_token(
    student_id: str, full_name: str, program: str, state_fingerprint: str
) -> str:
    """R15: Cryptographic JWT slip with state fingerprint."""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": student_id,
        "name": full_name,
        "prog": program,
        "fp": state_fingerprint,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(days=30)).timestamp()),
        "iss": "DNSC_ECLEARANCE_HUB",
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_clearance_slip_token(token: str) -> dict[str, Any]:
    try:
        return jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
            issuer="DNSC_ECLEARANCE_HUB",
        )
    except jwt.PyJWTError as exc:
        raise SecurityError(f"Invalid or expired clearance slip token: {exc}") from exc


def compute_state_fingerprint(records: list[tuple[str, str, str]]) -> str:
    canonical_str = "|".join(f"{o}:{s}:{t}" for o, s, t in sorted(records))
    return hashlib.sha256(canonical_str.encode("utf-8")).hexdigest()[:32]

def mask_student_id(student_id: str) -> str:
    """Masks a student ID (e.g., '2026-29417' -> '2026-***17') for privacy-safe logging (R12)."""
    cleaned = str(student_id).strip()
    if len(cleaned) == 10 and "-" in cleaned:
        return f"{cleaned[:5]}***{cleaned[-2:]}"
    if len(cleaned) > 4:
        return "*" * (len(cleaned) - 2) + cleaned[-2:]
    return "***"
