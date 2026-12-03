"""Request bodies for setup, login, accounts and tokens."""

import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator

USERNAME = r"^[A-Za-z0-9][A-Za-z0-9._@+-]{2,63}$"
EMAIL = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class SetupRequest(BaseModel):
    username: str = Field(pattern=USERNAME)
    password: str = Field(min_length=8, max_length=256)
    display_name: str = Field(default="", max_length=120)
    lab_name: str | None = Field(default=None, min_length=1, max_length=160)


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


def normalize_orcid(value: str) -> str:
    """Accept a bare iD or an orcid.org URL and return the dashed form."""
    trimmed = value.strip()
    trimmed = re.sub(r"^https?://(?:www\.)?(?:pub\.)?orcid\.org/", "", trimmed, flags=re.IGNORECASE)
    return re.sub(r"[^0-9X-]", "", trimmed.upper())


def is_valid_orcid(value: str) -> bool:
    digits = value.replace("-", "")
    if not re.fullmatch(r"\d{15}[\dX]", digits):
        return False
    total = 0
    for digit in digits[:15]:
        total = (total + int(digit)) * 2
    check = (12 - total % 11) % 11
    return ("X" if check == 10 else str(check)) == digits[15]


class ProfileUpdate(BaseModel):
    display_name: str | None = Field(default=None, max_length=120)
    email: str | None = Field(default=None, pattern=EMAIL, max_length=64)
    orcid: str | None = Field(default=None, max_length=64)

    @field_validator("orcid")
    @classmethod
    def _check_orcid(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not value.strip():
            return ""
        normalized = normalize_orcid(value)
        if not is_valid_orcid(normalized):
            raise ValueError("invalid ORCID iD")
        return normalized


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=8, max_length=256)


class ResetPassword(BaseModel):
    new_password: str = Field(min_length=8, max_length=256)


class UserCreate(BaseModel):
    username: str = Field(pattern=USERNAME)
    password: str = Field(min_length=8, max_length=256)
    display_name: str = Field(default="", max_length=120)
    role: Literal["admin", "user"] = "user"


class UserUpdate(BaseModel):
    display_name: str | None = Field(default=None, max_length=120)
    role: Literal["admin", "user"] | None = None
    disabled: bool | None = None


class TokenCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    scopes: list[str] = Field(default_factory=list)
    expires_in_days: int | None = Field(default=None, ge=1, le=3650)


ALL_SCOPES = [
    "documents:read",
    "documents:write",
    "threads:read",
    "threads:write",
    "boards:read",
    "boards:write",
    "libraries:read",
]
