"""Server identity and invitation codes."""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, new_id, utcnow


class ServerSettings(Base):
    """Single-row table (id = 1) holding the lab-facing identity."""

    __tablename__ = "server_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    lab_name: Mapped[str] = mapped_column(String(160), default="SPICE Lab")
    server_name: Mapped[str] = mapped_column(String(160), default="SPICE GUI Document Server")
    description: Mapped[str] = mapped_column(Text, default="")
    accent_color: Mapped[str] = mapped_column(String(32), default="#2563eb")
    registration_mode: Mapped[str] = mapped_column(String(16), default="invite")  # invite | open | closed
    updated_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class Invite(Base):
    __tablename__ = "invites"

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("inv_"))
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    note: Mapped[str] = mapped_column(String(200), default="")
    role: Mapped[str] = mapped_column(String(16), default="user")  # user | admin
    library_id: Mapped[str | None] = mapped_column(ForeignKey("libraries.id", ondelete="SET NULL"), nullable=True)
    library_role: Mapped[str] = mapped_column(String(16), default="editor")  # owner | editor | viewer
    max_uses: Mapped[int] = mapped_column(Integer, default=1)
    uses: Mapped[int] = mapped_column(Integer, default=0)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
