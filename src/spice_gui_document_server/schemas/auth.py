"""Request bodies for setup, login, accounts and tokens."""

from typing import Literal

from pydantic import BaseModel, Field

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


class ProfileUpdate(BaseModel):
    display_name: str | None = Field(default=None, max_length=120)
    email: str | None = Field(default=None, pattern=EMAIL, max_length=64)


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
