"""Request bodies for the lab inventory."""

from typing import Literal

from pydantic import BaseModel, Field, field_validator

InventoryKind = Literal["strain", "plasmid", "primer", "reagent", "sample"]
InventoryStatus = Literal["available", "low", "depleted", "quarantine", "archived"]
InventoryQc = Literal["untested", "passed", "failed"]

ID_PATTERN = r"^[A-Za-z0-9_-]{1,40}$"


class InventoryLocation(BaseModel):
    freezer: str = Field(default="", max_length=120)
    rack: str = Field(default="", max_length=120)
    box: str = Field(default="", max_length=120)
    position: str = Field(default="", max_length=64)


def _clean_tags(values: list[str]) -> list[str]:
    seen: list[str] = []
    for value in values:
        tag = value.strip()[:40]
        if tag and tag not in seen:
            seen.append(tag)
    return seen


class InventoryItemCreate(BaseModel):
    # The desktop app keeps its own ids so lineage survives the first upload.
    id: str | None = Field(default=None, pattern=ID_PATTERN)
    kind: InventoryKind
    name: str = Field(min_length=1, max_length=200)
    alias: str = Field(default="", max_length=200)
    description: str = Field(default="", max_length=10_000)
    organism: str = Field(default="", max_length=200)
    genotype: str = Field(default="", max_length=10_000)
    sequence: str = Field(default="", max_length=100_000)
    concentration: float | None = Field(default=None, ge=0, le=1_000_000)
    concentration_unit: str = Field(default="", max_length=24)
    quantity: float = Field(default=0, ge=0, le=1_000_000)
    quantity_unit: str = Field(default="", max_length=24)
    location: InventoryLocation = Field(default_factory=InventoryLocation)
    status: InventoryStatus = "available"
    qc: InventoryQc = "untested"
    tags: list[str] = Field(default_factory=list, max_length=50)
    parent_ids: list[str] = Field(default_factory=list, max_length=200)
    project_id: str = Field(default="", max_length=64)
    doc_id: str = Field(default="", max_length=64)

    @field_validator("name", "alias", "organism", mode="before")
    @classmethod
    def strip_text(cls, value: str) -> str:
        return value.strip() if isinstance(value, str) else value

    @field_validator("tags")
    @classmethod
    def clean_tags(cls, values: list[str]) -> list[str]:
        return _clean_tags(values)


class InventoryItemUpdate(BaseModel):
    kind: InventoryKind | None = None
    name: str | None = Field(default=None, min_length=1, max_length=200)
    alias: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=10_000)
    organism: str | None = Field(default=None, max_length=200)
    genotype: str | None = Field(default=None, max_length=10_000)
    sequence: str | None = Field(default=None, max_length=100_000)
    concentration: float | None = Field(default=None, ge=0, le=1_000_000)
    concentration_unit: str | None = Field(default=None, max_length=24)
    quantity: float | None = Field(default=None, ge=0, le=1_000_000)
    quantity_unit: str | None = Field(default=None, max_length=24)
    location: InventoryLocation | None = None
    status: InventoryStatus | None = None
    qc: InventoryQc | None = None
    tags: list[str] | None = Field(default=None, max_length=50)
    parent_ids: list[str] | None = Field(default=None, max_length=200)
    project_id: str | None = Field(default=None, max_length=64)
    doc_id: str | None = Field(default=None, max_length=64)

    @field_validator("name", "alias", "organism", mode="before")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        return value.strip() if isinstance(value, str) else value

    @field_validator("tags")
    @classmethod
    def clean_tags(cls, values: list[str] | None) -> list[str] | None:
        return _clean_tags(values) if values is not None else None


class InventoryImport(BaseModel):
    items: list[InventoryItemCreate] = Field(min_length=1, max_length=5_000)
