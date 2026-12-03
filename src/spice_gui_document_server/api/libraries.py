"""Libraries, membership and per-library counters."""

from fastapi import APIRouter, HTTPException
from sqlalchemy import func, select

from ..models import (
    Board,
    BoardTask,
    Document,
    Folder,
    InventoryItem,
    Library,
    LibraryMember,
    Post,
    Thread,
    User,
)
from ..schemas.library import LibraryCreate, LibraryUpdate, MemberAdd, MemberUpdate
from ..services.events import audit, emit
from ..services.permissions import require_role
from ..services.serializers import iso, library_dict, user_brief
from .deps import CurrentPrincipal, DbSession

router = APIRouter(prefix="/api/libraries", tags=["libraries"])


def _member_count_subquery():
    return (
        select(func.count(LibraryMember.user_id)).where(LibraryMember.library_id == Library.id).correlate(Library).scalar_subquery()
    )


def _doc_count_subquery():
    return (
        select(func.count(Document.id))
        .where(Document.library_id == Library.id, Document.deleted_at.is_(None))
        .correlate(Library)
        .scalar_subquery()
    )


@router.get("")
async def list_libraries(principal: CurrentPrincipal, db: DbSession) -> dict:
    member_count = _member_count_subquery()
    doc_count = _doc_count_subquery()
    if principal.user.role == "admin":
        rows = (await db.execute(select(Library, member_count, doc_count).order_by(Library.created_at))).all()
        return {"libraries": [{**library_dict(library, "owner", count), "document_count": docs} for library, count, docs in rows]}
    rows = (
        await db.execute(
            select(Library, LibraryMember.role, member_count, doc_count)
            .join(LibraryMember, LibraryMember.library_id == Library.id)
            .where(LibraryMember.user_id == principal.user.id)
            .order_by(Library.created_at)
        )
    ).all()
    return {"libraries": [{**library_dict(library, role, count), "document_count": docs} for library, role, count, docs in rows]}


@router.post("")
async def create_library(body: LibraryCreate, principal: CurrentPrincipal, db: DbSession) -> dict:
    library = Library(
        name=body.name.strip(),
        description=body.description,
        created_by=principal.user.id,
    )
    db.add(library)
    await db.flush()
    db.add(LibraryMember(library_id=library.id, user_id=principal.user.id, role="owner"))
    emit(db, library_id=library.id, type_="library.created", payload={"id": library.id, "name": library.name}, actor=principal.user)
    audit(db, actor=principal.user, action="library_create", resource_type="library", resource_id=library.id, ip=principal.ip)
    await db.flush()
    return {"library": library_dict(library, "owner", 1)}


@router.get("/{library_id}")
async def get_library(library_id: str, principal: CurrentPrincipal, db: DbSession) -> dict:
    role = await require_role(db, principal.user, library_id, "viewer")
    library = await db.get(Library, library_id)
    if library is None:
        raise HTTPException(status_code=404, detail="library not found")
    counts = {
        "members": await db.scalar(select(func.count(LibraryMember.user_id)).where(LibraryMember.library_id == library_id)),
        "documents": await db.scalar(
            select(func.count(Document.id)).where(Document.library_id == library_id, Document.deleted_at.is_(None))
        ),
        "folders": await db.scalar(
            select(func.count(Folder.id)).where(Folder.library_id == library_id, Folder.deleted_at.is_(None))
        ),
        "threads": await db.scalar(
            select(func.count(Thread.id)).where(Thread.library_id == library_id, Thread.deleted_at.is_(None))
        ),
        "posts": await db.scalar(
            select(func.count(Post.id))
            .join(Thread, Thread.id == Post.thread_id)
            .where(Thread.library_id == library_id, Thread.deleted_at.is_(None), Post.deleted_at.is_(None))
        ),
        "boards": await db.scalar(select(func.count(Board.id)).where(Board.library_id == library_id)),
        "inventory": await db.scalar(
            select(func.count(InventoryItem.id)).where(InventoryItem.library_id == library_id, InventoryItem.deleted_at.is_(None))
        ),
        "tasks": await db.scalar(
            select(func.count(BoardTask.id))
            .join(Board, Board.id == BoardTask.board_id)
            .where(Board.library_id == library_id, BoardTask.archived.is_(False))
        ),
        "bytes": int(
            await db.scalar(
                select(func.coalesce(func.sum(Document.size), 0)).where(
                    Document.library_id == library_id, Document.deleted_at.is_(None)
                )
            )
            or 0
        ),
    }
    return {"library": {**library_dict(library, role, counts["members"]), "counts": counts}}


@router.patch("/{library_id}")
async def update_library(library_id: str, body: LibraryUpdate, principal: CurrentPrincipal, db: DbSession) -> dict:
    role = await require_role(db, principal.user, library_id, "owner")
    library = await db.get(Library, library_id)
    if library is None:
        raise HTTPException(status_code=404, detail="library not found")
    if body.name is not None:
        library.name = body.name.strip()
    if body.description is not None:
        library.description = body.description
    emit(db, library_id=library.id, type_="library.updated", payload={"id": library.id}, actor=principal.user)
    audit(
        db,
        actor=principal.user,
        action="library_update",
        resource_type="library",
        resource_id=library.id,
        detail=body.model_dump(exclude_unset=True),
        ip=principal.ip,
    )
    return {"library": library_dict(library, role)}


@router.delete("/{library_id}")
async def delete_library(library_id: str, principal: CurrentPrincipal, db: DbSession) -> dict:
    await require_role(db, principal.user, library_id, "owner")
    library = await db.get(Library, library_id)
    if library is None:
        raise HTTPException(status_code=404, detail="library not found")
    name = library.name
    await db.delete(library)
    emit(db, library_id=None, type_="library.deleted", payload={"id": library_id, "name": name}, actor=principal.user)
    audit(
        db,
        actor=principal.user,
        action="library_delete",
        resource_type="library",
        resource_id=library_id,
        detail={"name": name},
        ip=principal.ip,
    )
    return {"ok": True}


@router.get("/{library_id}/members")
async def list_members(library_id: str, principal: CurrentPrincipal, db: DbSession) -> dict:
    await require_role(db, principal.user, library_id, "viewer")
    rows = (
        await db.execute(
            select(LibraryMember, User)
            .join(User, User.id == LibraryMember.user_id)
            .where(LibraryMember.library_id == library_id)
            .order_by(LibraryMember.role.desc(), User.username)
        )
    ).all()
    return {
        "members": [
            {
                "user": user_brief(user),
                "role": member.role,
                "joined_at": iso(member.created_at),
                "disabled": user.disabled,
            }
            for member, user in rows
        ]
    }


@router.post("/{library_id}/members")
async def add_member(library_id: str, body: MemberAdd, principal: CurrentPrincipal, db: DbSession) -> dict:
    await require_role(db, principal.user, library_id, "owner")
    user = await db.get(User, body.user_id)
    if user is None or user.disabled:
        raise HTTPException(status_code=404, detail="user not found")
    existing = await db.get(LibraryMember, (library_id, body.user_id))
    if existing is not None:
        raise HTTPException(status_code=409, detail="user is already a member")
    member = LibraryMember(library_id=library_id, user_id=body.user_id, role=body.role)
    db.add(member)
    emit(
        db,
        library_id=library_id,
        type_="library.member_added",
        payload={"user_id": body.user_id, "role": body.role},
        actor=principal.user,
    )
    audit(
        db,
        actor=principal.user,
        action="member_add",
        resource_type="library",
        resource_id=library_id,
        detail={"user_id": body.user_id, "role": body.role},
        ip=principal.ip,
    )
    await db.flush()
    return {"member": {"user": user_brief(user), "role": member.role, "joined_at": iso(member.created_at)}}


async def _ensure_not_last_owner(db: DbSession, library_id: str, user_id: str) -> None:
    member = await db.get(LibraryMember, (library_id, user_id))
    if member is None or member.role != "owner":
        return
    owners = await db.scalar(
        select(func.count(LibraryMember.user_id)).where(LibraryMember.library_id == library_id, LibraryMember.role == "owner")
    )
    if (owners or 0) <= 1:
        raise HTTPException(status_code=400, detail="a library must keep at least one owner")


@router.patch("/{library_id}/members/{user_id}")
async def update_member(library_id: str, user_id: str, body: MemberUpdate, principal: CurrentPrincipal, db: DbSession) -> dict:
    await require_role(db, principal.user, library_id, "owner")
    member = await db.get(LibraryMember, (library_id, user_id))
    if member is None:
        raise HTTPException(status_code=404, detail="member not found")
    if body.role != "owner":
        await _ensure_not_last_owner(db, library_id, user_id)
    member.role = body.role
    emit(
        db,
        library_id=library_id,
        type_="library.member_updated",
        payload={"user_id": user_id, "role": body.role},
        actor=principal.user,
    )
    audit(
        db,
        actor=principal.user,
        action="member_update",
        resource_type="library",
        resource_id=library_id,
        detail={"user_id": user_id, "role": body.role},
        ip=principal.ip,
    )
    user = await db.get(User, user_id)
    return {"member": {"user": user_brief(user), "role": member.role, "joined_at": iso(member.created_at)}}


@router.delete("/{library_id}/members/{user_id}")
async def remove_member(library_id: str, user_id: str, principal: CurrentPrincipal, db: DbSession) -> dict:
    await require_role(db, principal.user, library_id, "owner")
    member = await db.get(LibraryMember, (library_id, user_id))
    if member is None:
        raise HTTPException(status_code=404, detail="member not found")
    await _ensure_not_last_owner(db, library_id, user_id)
    await db.delete(member)
    emit(db, library_id=library_id, type_="library.member_removed", payload={"user_id": user_id}, actor=principal.user)
    audit(
        db,
        actor=principal.user,
        action="member_remove",
        resource_type="library",
        resource_id=library_id,
        detail={"user_id": user_id},
        ip=principal.ip,
    )
    return {"ok": True}


@router.get("/{library_id}/stats")
async def library_stats(library_id: str, principal: CurrentPrincipal, db: DbSession) -> dict:
    await require_role(db, principal.user, library_id, "viewer")
    total_size = await db.scalar(
        select(func.coalesce(func.sum(Document.size), 0)).where(Document.library_id == library_id, Document.deleted_at.is_(None))
    )
    by_kind = (
        await db.execute(
            select(Document.kind, func.count(Document.id), func.coalesce(func.sum(Document.size), 0))
            .where(Document.library_id == library_id, Document.deleted_at.is_(None))
            .group_by(Document.kind)
        )
    ).all()
    return {
        "documents": await db.scalar(
            select(func.count(Document.id)).where(Document.library_id == library_id, Document.deleted_at.is_(None))
        ),
        "folders": await db.scalar(
            select(func.count(Folder.id)).where(Folder.library_id == library_id, Folder.deleted_at.is_(None))
        ),
        "threads": await db.scalar(
            select(func.count(Thread.id)).where(Thread.library_id == library_id, Thread.deleted_at.is_(None))
        ),
        "posts": await db.scalar(
            select(func.count(Post.id))
            .join(Thread, Thread.id == Post.thread_id)
            .where(Thread.library_id == library_id, Thread.deleted_at.is_(None), Post.deleted_at.is_(None))
        ),
        "boards": await db.scalar(select(func.count(Board.id)).where(Board.library_id == library_id)),
        "inventory": await db.scalar(
            select(func.count(InventoryItem.id)).where(InventoryItem.library_id == library_id, InventoryItem.deleted_at.is_(None))
        ),
        "tasks": await db.scalar(
            select(func.count(BoardTask.id))
            .join(Board, Board.id == BoardTask.board_id)
            .where(Board.library_id == library_id, BoardTask.archived.is_(False))
        ),
        "bytes": int(total_size or 0),
        "kinds": [{"kind": kind, "documents": count, "bytes": int(size or 0)} for kind, count, size in by_kind],
    }
