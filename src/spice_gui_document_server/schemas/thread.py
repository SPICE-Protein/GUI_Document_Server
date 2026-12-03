"""Request bodies for forum categories, threads and posts."""

from pydantic import BaseModel, Field


class CategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    position: int = Field(default=0, ge=0, le=10_000)


class CategoryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    position: int | None = Field(default=None, ge=0, le=10_000)


class ThreadCreate(BaseModel):
    title: str = Field(min_length=1, max_length=240)
    body_md: str = Field(min_length=1, max_length=200_000)
    category_id: str | None = None
    attachments: list[str] = Field(default_factory=list, max_length=20)


class ThreadUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=240)
    category_id: str | None = None
    pinned: bool | None = None
    locked: bool | None = None
    solved: bool | None = None


class PostCreate(BaseModel):
    body_md: str = Field(min_length=1, max_length=200_000)
    parent_id: str | None = None
    attachments: list[str] = Field(default_factory=list, max_length=20)


class PostUpdate(BaseModel):
    body_md: str = Field(min_length=1, max_length=200_000)
