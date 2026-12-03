"""Password hashing, opaque tokens and filename hygiene."""

import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

_hasher = PasswordHasher()
_UNSAFE = re.compile(r"[\x00-\x1f\x7f/\\]")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def hash_secret(secret: str) -> str:
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()


def secret_matches(secret: str, expected_hash: str) -> bool:
    return hmac.compare_digest(hash_secret(secret), expected_hash)


def random_secret(bytes_: int = 32) -> str:
    return secrets.token_urlsafe(bytes_)


@dataclass(frozen=True)
class IssuedToken:
    token: str
    prefix: str
    secret_hash: str
    token_id: str


def issue_token() -> IssuedToken:
    """Tokens look like `sgds_<public id>_<secret>`; only the hash is stored."""
    public_id = secrets.token_hex(12)
    secret = random_secret(32)
    prefix = f"sgds_{public_id}_"
    return IssuedToken(token=f"{prefix}{secret}", prefix=prefix, secret_hash=hash_secret(secret), token_id=public_id)


def parse_token(raw: str) -> tuple[str, str] | None:
    if not raw.startswith("sgds_"):
        return None
    parts = raw.split("_", 2)
    if len(parts) != 3 or not parts[1] or not parts[2]:
        return None
    return parts[1], parts[2]


def clean_filename(name: str, fallback: str = "file") -> str:
    name = _UNSAFE.sub("", name or "").strip().strip(".")
    name = name.replace("..", ".")
    if not name:
        name = fallback
    return name[:240]


def extension(name: str) -> str:
    if "." not in name:
        return ""
    return name.rsplit(".", 1)[1].lower()


def kind_for(name: str, mime: str = "") -> str:
    ext = extension(name)
    if ext == "spiceproj":
        return "project"
    if ext == "spicefig":
        return "figure"
    if ext == "spicedata":
        return "data"
    if ext in {"png", "jpg", "jpeg", "gif", "webp", "tif", "tiff", "svg"} or mime.startswith("image/"):
        return "image"
    if ext in {"csv", "tsv", "xlsx", "xls", "ods"}:
        return "table"
    if ext in {"pdf", "doc", "docx", "pptx", "ppt", "txt", "md"}:
        return "document"
    if ext in {"zip", "tar", "gz", "7z"}:
        return "archive"
    return "file"


def parse_etag(value: str | None) -> int | None:
    """Accept `3`, `\"3\"`, `W/\"3\"` and return the version number."""
    if not value:
        return None
    cleaned = value.strip().strip('"')
    if cleaned.startswith("W/"):
        cleaned = cleaned[2:].strip('"')
    if "-" in cleaned:
        cleaned = cleaned.split("-", 1)[0]
    try:
        return int(cleaned)
    except ValueError:
        return None
