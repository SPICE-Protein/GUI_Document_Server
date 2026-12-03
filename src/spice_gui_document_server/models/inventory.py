"""Lab inventory: strains, plasmids, primers, reagents and samples.

One inventory per server, not per library: a strain is the lab's strain, and
the web and every SPICE GUI install read the same rows. The shape mirrors the
SPICE GUI Lab workspace so both edit the same records: location is a small JSON
object, tags and lineage are JSON arrays, and every write records the user who
made it.
"""

from datetime import datetime

from sqlalchemy import JSON, DateTime, Float, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, new_id, utcnow


class InventoryItem(Base):
    __tablename__ = "inventory_items"

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("inv_"))
    kind: Mapped[str] = mapped_column(String(16), index=True)
    name: Mapped[str] = mapped_column(String(200), index=True)
    alias: Mapped[str] = mapped_column(String(200), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    organism: Mapped[str] = mapped_column(String(200), default="")
    genotype: Mapped[str] = mapped_column(Text, default="")
    sequence: Mapped[str] = mapped_column(Text, default="")
    concentration: Mapped[float | None] = mapped_column(Float, nullable=True)
    concentration_unit: Mapped[str] = mapped_column(String(24), default="")
    quantity: Mapped[float] = mapped_column(Float, default=0)
    quantity_unit: Mapped[str] = mapped_column(String(24), default="")
    location: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(16), default="available", index=True)
    qc: Mapped[str] = mapped_column(String(16), default="untested")
    tags: Mapped[list[str]] = mapped_column(JSON, default=list)
    parent_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    project_id: Mapped[str] = mapped_column(String(64), default="")
    doc_id: Mapped[str] = mapped_column(String(64), default="")
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    updated_by: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
