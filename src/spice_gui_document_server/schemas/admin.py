"""Request bodies for server identity and invitations."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from .auth import USERNAME


class ServerSettingsUpdate(BaseModel):
    lab_name: str | None = Field(default=None, min_length=1, max_length=160)
    server_name: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=4000)
    accent_color: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    registration_mode: Literal["invite", "open", "closed"] | None = None


class InviteCreate(BaseModel):
    note: str = Field(default="", max_length=200)
    role: Literal["user", "admin"] = "user"
    library_id: str | None = None
    library_role: Literal["owner", "editor", "viewer"] = "editor"
    max_uses: int = Field(default=1, ge=1, le=1000)
    expires_at: datetime | None = None


class RegisterRequest(BaseModel):
    username: str = Field(pattern=USERNAME)
    password: str = Field(min_length=8, max_length=256)
    display_name: str = Field(default="", max_length=120)
    invite_code: str | None = Field(default=None, max_length=64)
