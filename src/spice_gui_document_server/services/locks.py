"""Exclusive, lease-based document locks."""

import secrets
from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Document, DocumentLock, User
from ..models.base import utcnow
from .security import hash_secret, secret_matches
from .serializers import iso


async def active_lock(db: AsyncSession, document_id: str) -> DocumentLock | None:
    lock = await db.scalar(select(DocumentLock).where(DocumentLock.document_id == document_id, DocumentLock.released_at.is_(None)))
    if lock is None:
        return None
    if lock.expires_at <= utcnow():
        lock.released_at = utcnow()
        await db.flush()
        return None
    return lock


async def acquire(
    db: AsyncSession,
    doc: Document,
    user: User,
    *,
    ttl_seconds: int,
    token_id: str | None = None,
) -> tuple[DocumentLock, str]:
    if doc.deleted_at is not None:
        raise HTTPException(status_code=404, detail="document not found")
    existing = await active_lock(db, doc.id)
    secret = secrets.token_urlsafe(32)
    now = utcnow()
    if existing is not None:
        if existing.user_id != user.id:
            raise HTTPException(
                status_code=409,
                detail={
                    "message": "document is locked",
                    "lock": {
                        "id": existing.id,
                        "user_id": existing.user_id,
                        "expires_at": iso(existing.expires_at),
                    },
                },
            )
        existing.secret_hash = hash_secret(secret)
        existing.heartbeat_at = now
        existing.expires_at = now + timedelta(seconds=ttl_seconds)
        existing.token_id = token_id or existing.token_id
        await db.flush()
        return existing, secret

    lock = DocumentLock(
        document_id=doc.id,
        user_id=user.id,
        token_id=token_id,
        secret_hash=hash_secret(secret),
        heartbeat_at=now,
        expires_at=now + timedelta(seconds=ttl_seconds),
    )
    db.add(lock)
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=409, detail="document is locked") from None
    return lock, secret


async def heartbeat(db: AsyncSession, lock: DocumentLock, user: User, secret: str, ttl_seconds: int) -> DocumentLock:
    if lock.released_at is not None or lock.expires_at <= utcnow():
        raise HTTPException(status_code=410, detail="lock expired")
    if lock.user_id != user.id or not secret_matches(secret, lock.secret_hash):
        raise HTTPException(status_code=403, detail="lock secret does not match")
    now = utcnow()
    lock.heartbeat_at = now
    lock.expires_at = now + timedelta(seconds=ttl_seconds)
    await db.flush()
    return lock


async def release(db: AsyncSession, lock: DocumentLock, user: User, secret: str | None, *, force: bool = False) -> None:
    if lock.released_at is not None:
        return
    if not force and (lock.user_id != user.id or not secret or not secret_matches(secret, lock.secret_hash)):
        raise HTTPException(status_code=403, detail="lock secret does not match")
    lock.released_at = utcnow()
    await db.flush()


async def require_write_lock(
    db: AsyncSession,
    doc: Document,
    user: User,
    header: str | None,
) -> DocumentLock:
    if not header or ":" not in header:
        raise HTTPException(status_code=428, detail="missing X-SGDS-Lock header")
    lock_id, secret = header.split(":", 1)
    lock = await db.get(DocumentLock, lock_id)
    if lock is None or lock.document_id != doc.id:
        raise HTTPException(status_code=428, detail="lock not found for this document")
    if lock.released_at is not None or lock.expires_at <= utcnow():
        raise HTTPException(status_code=423, detail="lock expired")
    if lock.user_id != user.id:
        raise HTTPException(status_code=423, detail="document is locked by another user")
    if not secret_matches(secret, lock.secret_hash):
        raise HTTPException(status_code=403, detail="lock secret does not match")
    return lock
