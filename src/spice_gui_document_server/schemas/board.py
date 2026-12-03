"""Request bodies for Lab project boards, cards and comments."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, field_validator

PRIORITIES = ("low", "normal", "high", "urgent")


class BoardColumn(BaseModel):
    id: str = Field(min_length=1, max_length=64, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    name: str = Field(min_length=1, max_length=80)
    color: str = Field(default="#64748b", max_length=32)
    wip_limit: int | None = Field(default=None, ge=1, le=999)
    dod: str = Field(default="", max_length=2000)
    done: bool = False


class BoardCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    columns: list[BoardColumn] | None = None
    swimlane: Literal["none", "priority", "assignee"] = "none"


class BoardUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    columns: list[BoardColumn] | None = None
    swimlane: Literal["none", "priority", "assignee"] | None = None


class ChecklistItem(BaseModel):
    id: str = Field(min_length=1, max_length=64)
    text: str = Field(min_length=1, max_length=500)
    done: bool = False


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=240)
    column_id: str = Field(default="backlog", max_length=64)
    description: str = Field(default="", max_length=100_000)
    priority: Literal["low", "normal", "high", "urgent"] = "normal"
    labels: list[str] = Field(default_factory=list, max_length=20)
    assignee_id: str | None = None
    start_date: date | None = None
    due_date: date | None = None
    links: dict[str, str] = Field(default_factory=dict)
    checklist: list[ChecklistItem] = Field(default_factory=list, max_length=200)
    position: float | None = None

    @field_validator("labels")
    @classmethod
    def clean_labels(cls, labels: list[str]) -> list[str]:
        return [label.strip()[:40] for label in labels if label.strip()]


class TaskUpdate(BaseModel):
    rev: int = Field(ge=1)
    title: str | None = Field(default=None, min_length=1, max_length=240)
    description: str | None = Field(default=None, max_length=100_000)
    priority: Literal["low", "normal", "high", "urgent"] | None = None
    labels: list[str] | None = Field(default=None, max_length=20)
    assignee_id: str | None = None
    start_date: date | None = None
    due_date: date | None = None
    links: dict[str, str] | None = None
    checklist: list[ChecklistItem] | None = Field(default=None, max_length=200)
    archived: bool | None = None


class TaskMove(BaseModel):
    rev: int = Field(ge=1)
    column_id: str = Field(min_length=1, max_length=64)
    position: float | None = None
    force: bool = False


class CommentCreate(BaseModel):
    body: str = Field(min_length=1, max_length=100_000)


class CommentUpdate(BaseModel):
    body: str = Field(min_length=1, max_length=100_000)
