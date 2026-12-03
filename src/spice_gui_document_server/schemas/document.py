"""Request bodies for folders, document metadata and locks."""

from pydantic import BaseModel, Field


class FolderCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    parent_id: str | None = None


class FolderUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    parent_id: str | None = None


class DocumentPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    note: str | None = Field(default=None, max_length=20000)
    folder_id: str | None = None


class DocumentReplace(BaseModel):
    note: str = Field(default="", max_length=20000)


class LockAcquire(BaseModel):
    ttl_seconds: int | None = Field(default=None, ge=30, le=86_400)


class LockRelease(BaseModel):
    secret: str | None = None
    force: bool = False
