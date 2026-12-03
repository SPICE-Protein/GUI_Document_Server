"""Request bodies for libraries and membership."""

from typing import Literal

from pydantic import BaseModel, Field


class LibraryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=4000)


class LibraryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=4000)


class MemberAdd(BaseModel):
    user_id: str
    role: Literal["owner", "editor", "viewer"] = "editor"


class MemberUpdate(BaseModel):
    role: Literal["owner", "editor", "viewer"]
