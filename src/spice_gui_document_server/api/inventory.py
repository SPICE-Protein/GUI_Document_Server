"""Lab inventory CRUD, scoped to a library."""

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, or_, select

from ..models import InventoryItem
from ..models.base import utcnow
from ..schemas.inventory import InventoryImport, InventoryItemCreate, InventoryItemUpdate
from ..services.events import audit, emit
from ..services.serializers import inventory_dict
from .deps import CurrentPrincipal, DbSession

router = APIRouter(prefix="/api", tags=["inventory"])

# `require_role` lives in services.permissions; imported here to keep the
# router's import list short in the same style as boards.py.
from ..services.permissions import require_role  # noqa: E402


async def _item_or_404(db: DbSession, item_id: str) -> InventoryItem:
    item = await db.get(InventoryItem, item_id)
    if item is None or item.deleted_at is not None:
        raise HTTPException(status_code=404, detail="inventory item not found")
    return item


def _payload(body: InventoryItemCreate | InventoryItemUpdate) -> dict:
    data = body.model_dump(exclude_unset=True, exclude={"id"})
    if "location" in data and data["location"] is not None:
        data["location"] = {
            key: value.strip() if isinstance(value, str) else value for key, value in data["location"].items() if value
        }
    if data.get("name") is not None:
        data["name"] = data["name"].strip()
    return data


def _rollup(item: InventoryItem) -> float:
    return float(item.quantity or 0)


@router.get("/libraries/{library_id}/inventory")
async def list_inventory(
    library_id: str,
    principal: CurrentPrincipal,
    db: DbSession,
    kind: str | None = Query(default=None),
    status: str | None = Query(default=None),
    query: str | None = Query(default=None, alias="q"),
) -> dict:
    await require_role(db, principal.user, library_id, "viewer")
    filters = [InventoryItem.library_id == library_id, InventoryItem.deleted_at.is_(None)]
    if kind:
        filters.append(InventoryItem.kind == kind)
    if status:
        filters.append(InventoryItem.status == status)
    if query and query.strip():
        needle = f"%{query.strip().lower()}%"
        filters.append(
            or_(
                func.lower(InventoryItem.name).like(needle),
                func.lower(InventoryItem.alias).like(needle),
                func.lower(InventoryItem.description).like(needle),
            )
        )
    items = (await db.scalars(select(InventoryItem).where(*filters).order_by(InventoryItem.kind, InventoryItem.name))).all()
    return {
        "items": [inventory_dict(item) for item in items],
        "total": len(items),
        "total_quantity": round(sum(_rollup(item) for item in items), 3),
    }


@router.post("/libraries/{library_id}/inventory")
async def create_inventory_item(
    library_id: str,
    body: InventoryItemCreate,
    principal: CurrentPrincipal,
    db: DbSession,
) -> dict:
    await require_role(db, principal.user, library_id, "editor")
    item_id = body.id
    if item_id:
        existing = await db.get(InventoryItem, item_id)
        if existing is not None:
            raise HTTPException(status_code=409, detail="inventory id already exists")
    item = InventoryItem(
        **({"id": item_id} if item_id else {}),
        library_id=library_id,
        created_by=principal.user.id,
        updated_by=principal.user.id,
        **_payload(body),
    )
    db.add(item)
    await db.flush()
    emit(
        db,
        library_id=library_id,
        type_="inventory.created",
        payload={"id": item.id, "name": item.name, "kind": item.kind},
        actor=principal.user,
    )
    audit(
        db,
        actor=principal.user,
        action="inventory_create",
        resource_type="inventory",
        resource_id=item.id,
        detail={"name": item.name, "kind": item.kind},
        ip=principal.ip,
    )
    return {"item": inventory_dict(item)}


@router.get("/inventory/{item_id}")
async def get_inventory_item(item_id: str, principal: CurrentPrincipal, db: DbSession) -> dict:
    item = await _item_or_404(db, item_id)
    await require_role(db, principal.user, item.library_id, "viewer")
    return {"item": inventory_dict(item)}


@router.patch("/inventory/{item_id}")
async def update_inventory_item(
    item_id: str,
    body: InventoryItemUpdate,
    principal: CurrentPrincipal,
    db: DbSession,
) -> dict:
    item = await _item_or_404(db, item_id)
    await require_role(db, principal.user, item.library_id, "editor")
    data = _payload(body)
    for field, value in data.items():
        setattr(item, field, value)
    item.updated_by = principal.user.id
    item.updated_at = utcnow()
    emit(
        db,
        library_id=item.library_id,
        type_="inventory.updated",
        payload={"id": item.id, "fields": sorted(data)},
        actor=principal.user,
    )
    audit(
        db,
        actor=principal.user,
        action="inventory_update",
        resource_type="inventory",
        resource_id=item.id,
        detail={"fields": sorted(data)},
        ip=principal.ip,
    )
    return {"item": inventory_dict(item)}


@router.delete("/inventory/{item_id}")
async def delete_inventory_item(item_id: str, principal: CurrentPrincipal, db: DbSession) -> dict:
    item = await _item_or_404(db, item_id)
    await require_role(db, principal.user, item.library_id, "editor")
    item.deleted_at = utcnow()
    item.updated_by = principal.user.id
    emit(
        db,
        library_id=item.library_id,
        type_="inventory.deleted",
        payload={"id": item.id, "name": item.name},
        actor=principal.user,
    )
    audit(
        db,
        actor=principal.user,
        action="inventory_delete",
        resource_type="inventory",
        resource_id=item.id,
        detail={"name": item.name},
        ip=principal.ip,
    )
    return {"ok": True}


@router.post("/libraries/{library_id}/inventory/import")
async def import_inventory(
    library_id: str,
    body: InventoryImport,
    principal: CurrentPrincipal,
    db: DbSession,
) -> dict:
    """Upsert a batch, keeping the ids the desktop app already uses.

    Ids are global, so an id owned by another library is a conflict. A soft
    deleted row in this library is revived: the desktop cache may predate the
    delete, and re-importing the same id should restore the record rather than
    fail the whole batch.
    """
    await require_role(db, principal.user, library_id, "editor")
    requested = [item.id for item in body.items if item.id]
    rows = (await db.scalars(select(InventoryItem).where(InventoryItem.id.in_(requested)))).all() if requested else []
    existing = {row.id: row for row in rows}
    saved: list[InventoryItem] = []
    for entry in body.items:
        data = _payload(entry)
        found = existing.get(entry.id) if entry.id else None
        if found is not None:
            if found.library_id != library_id:
                raise HTTPException(status_code=409, detail=f"inventory id is taken: {entry.id}")
            for field, value in data.items():
                setattr(found, field, value)
            found.deleted_at = None
            found.updated_by = principal.user.id
            found.updated_at = utcnow()
            saved.append(found)
            continue
        item = InventoryItem(
            **({"id": entry.id} if entry.id else {}),
            library_id=library_id,
            created_by=principal.user.id,
            updated_by=principal.user.id,
            **data,
        )
        db.add(item)
        saved.append(item)
    await db.flush()
    emit(
        db,
        library_id=library_id,
        type_="inventory.imported",
        payload={"count": len(saved)},
        actor=principal.user,
    )
    audit(
        db,
        actor=principal.user,
        action="inventory_import",
        resource_type="inventory",
        resource_id=library_id,
        detail={"count": len(saved)},
        ip=principal.ip,
    )
    return {"items": [inventory_dict(item) for item in saved], "count": len(saved)}
