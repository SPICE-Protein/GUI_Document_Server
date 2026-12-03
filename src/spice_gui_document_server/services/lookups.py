"""Batch lookups that keep list endpoints free of N+1 queries."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import DocumentLock, User
from ..models.base import utcnow


async def display_names(db: AsyncSession, user_ids: list[str] | set[str]) -> dict[str, str]:
    ids = {user_id for user_id in user_ids if user_id}
    if not ids:
        return {}
    rows = (await db.execute(select(User.id, User.display_name, User.username).where(User.id.in_(ids)))).all()
    return {user_id: display_name or username for user_id, display_name, username in rows}


async def active_locks(db: AsyncSession, document_ids: list[str] | set[str]) -> dict[str, tuple[DocumentLock, User | None]]:
    ids = {document_id for document_id in document_ids if document_id}
    if not ids:
        return {}
    rows = (
        await db.execute(
            select(DocumentLock, User)
            .outerjoin(User, User.id == DocumentLock.user_id)
            .where(
                DocumentLock.document_id.in_(ids),
                DocumentLock.released_at.is_(None),
                DocumentLock.expires_at > utcnow(),
            )
        )
    ).all()
    return {lock.document_id: (lock, user) for lock, user in rows}


async def active_lock_for(db: AsyncSession, document_id: str) -> tuple[DocumentLock, User | None] | None:
    locks = await active_locks(db, [document_id])
    return locks.get(document_id)
