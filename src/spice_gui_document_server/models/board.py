"""Lab project boards: columns live on the board, cards are rows."""

import copy
from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base, new_id, utcnow

DEFAULT_COLUMNS = [
    {"id": "backlog", "name": "Backlog", "color": "#64748b", "wip_limit": None, "dod": "", "done": False},
    {"id": "week", "name": "This week", "color": "#0ea5e9", "wip_limit": None, "dod": "", "done": False},
    {"id": "doing", "name": "In progress", "color": "#f59e0b", "wip_limit": 5, "dod": "", "done": False},
    {"id": "waiting", "name": "Waiting", "color": "#a855f7", "wip_limit": None, "dod": "", "done": False},
    {"id": "done", "name": "Done", "color": "#22c55e", "wip_limit": None, "dod": "", "done": True},
]


class Board(Base):
    __tablename__ = "boards"

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("brd_"))
    library_id: Mapped[str] = mapped_column(ForeignKey("libraries.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    columns: Mapped[list[dict]] = mapped_column(JSON, default=lambda: copy.deepcopy(DEFAULT_COLUMNS))
    swimlane: Mapped[str] = mapped_column(String(16), default="none")  # none | priority | assignee
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    tasks: Mapped[list["BoardTask"]] = relationship(back_populates="board", cascade="all, delete-orphan")


class BoardTask(Base):
    __tablename__ = "board_tasks"

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("tsk_"))
    board_id: Mapped[str] = mapped_column(ForeignKey("boards.id", ondelete="CASCADE"), index=True)
    column_id: Mapped[str] = mapped_column(String(64), index=True)
    position: Mapped[float] = mapped_column(Float, default=1024.0)
    title: Mapped[str] = mapped_column(String(240))
    description: Mapped[str] = mapped_column(Text, default="")
    priority: Mapped[str] = mapped_column(String(16), default="normal")  # low | normal | high | urgent
    labels: Mapped[list[str]] = mapped_column(JSON, default=list)
    assignee_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    links: Mapped[dict] = mapped_column(JSON, default=dict)
    checklist: Mapped[list[dict]] = mapped_column(JSON, default=list)
    rev: Mapped[int] = mapped_column(Integer, default=1)
    archived: Mapped[bool] = mapped_column(Boolean, default=False)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    updated_by: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    board: Mapped[Board] = relationship(back_populates="tasks")


class TaskComment(Base):
    __tablename__ = "task_comments"

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("cmt_"))
    task_id: Mapped[str] = mapped_column(ForeignKey("board_tasks.id", ondelete="CASCADE"), index=True)
    author_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    edited_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class TaskEvent(Base):
    __tablename__ = "task_events"

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("tev_"))
    task_id: Mapped[str] = mapped_column(ForeignKey("board_tasks.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(32))
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
