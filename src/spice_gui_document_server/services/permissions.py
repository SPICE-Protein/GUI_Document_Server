"""Library membership checks shared by every router."""

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Library, LibraryMember, User

ROLE_RANK = {"viewer": 1, "editor": 2, "owner": 3}


async def role_for(db: AsyncSession, user: User, library_id: str) -> str | None:
    if user.role == "admin":
        exists = await db.scalar(select(Library.id).where(Library.id == library_id))
        return "owner" if exists else None
    return await db.scalar(
        select(LibraryMember.role).where(LibraryMember.library_id == library_id, LibraryMember.user_id == user.id)
    )


async def require_role(db: AsyncSession, user: User, library_id: str, minimum: str = "viewer") -> str:
    role = await role_for(db, user, library_id)
    if role is None:
        raise HTTPException(status_code=404, detail="library not found")
    if ROLE_RANK[role] < ROLE_RANK[minimum]:
        raise HTTPException(status_code=403, detail="insufficient library role")
    return role


async def require_library(db: AsyncSession, user: User, library_id: str, minimum: str = "viewer") -> Library:
    await require_role(db, user, library_id, minimum)
    library = await db.get(Library, library_id)
    if library is None:
        raise HTTPException(status_code=404, detail="library not found")
    return library


async def is_member(db: AsyncSession, user_id: str, library_id: str) -> bool:
    return (
        await db.scalar(select(LibraryMember.role).where(LibraryMember.library_id == library_id, LibraryMember.user_id == user_id))
        is not None
    )


async def require_member_user(db: AsyncSession, user_id: str, library_id: str) -> User:
    member = await db.scalar(
        select(User)
        .join(LibraryMember, LibraryMember.user_id == User.id)
        .where(LibraryMember.library_id == library_id, User.id == user_id, User.disabled.is_(False))
    )
    if member is None:
        raise HTTPException(status_code=400, detail="assignee must be a library member")
    return member
