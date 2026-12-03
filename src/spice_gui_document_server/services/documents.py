"""Document helpers shared by the metadata, content and version routers."""

import asyncio
import mimetypes
from pathlib import Path

from fastapi import HTTPException, Request, UploadFile
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Document, DocumentVersion, Folder, User
from ..models.base import utcnow
from .lookups import active_locks, display_names
from .security import clean_filename, parse_etag
from .serializers import document_dict
from .storage import BlobStore


async def get_document(db: AsyncSession, document_id: str) -> Document:
    document = await db.get(Document, document_id)
    if document is None or document.deleted_at is not None:
        raise HTTPException(status_code=404, detail="document not found")
    return document


async def ensure_folder(db: AsyncSession, library_id: str, folder_id: str | None) -> Folder | None:
    if folder_id is None:
        return None
    folder = await db.get(Folder, folder_id)
    if folder is None or folder.deleted_at is not None or folder.library_id != library_id:
        raise HTTPException(status_code=400, detail="folder is not in this library")
    return folder


async def document_payloads(db: AsyncSession, documents: list[Document]) -> list[dict]:
    names = await display_names(
        db,
        {doc.created_by for doc in documents} | {doc.updated_by for doc in documents},
    )
    locks = await active_locks(db, [doc.id for doc in documents])
    payloads = []
    for doc in documents:
        lock, holder = locks.get(doc.id, (None, None))
        payloads.append(document_dict(doc, lock=lock, lock_holder=holder, names=names))
    return payloads


def guessed_mime(name: str, content_type: str | None) -> str:
    if content_type and content_type != "application/octet-stream":
        return content_type
    guessed, _ = mimetypes.guess_type(name)
    return guessed or content_type or "application/octet-stream"


def upload_size(upload: UploadFile) -> int | None:
    file = upload.file
    try:
        position = file.tell()
        file.seek(0, 2)
        size = file.tell()
        file.seek(position)
        return size
    except (AttributeError, OSError):
        return None


async def store_upload(store: BlobStore, upload: UploadFile, max_bytes: int) -> tuple[str, int]:
    size = upload_size(upload)
    if size is not None and size > max_bytes:
        raise HTTPException(status_code=413, detail=f"file exceeds {max_bytes // (1024 * 1024)} MB")
    upload.file.seek(0)
    return await asyncio.to_thread(store.save_stream, upload.file)


async def add_version(
    db: AsyncSession,
    document: Document,
    *,
    sha256: str,
    size: int,
    mime: str,
    user: User,
    note: str | None = None,
) -> DocumentVersion:
    version = DocumentVersion(
        document_id=document.id,
        version=document.version + 1,
        sha256=sha256,
        size=size,
        mime=mime,
        note=note or "",
        created_by=user.id,
    )
    db.add(version)
    document.version += 1
    document.sha256 = sha256
    document.size = size
    document.mime = mime
    if note is not None:
        document.note = note
    document.updated_by = user.id
    document.updated_at = utcnow()
    try:
        await db.flush()
    except IntegrityError:
        raise HTTPException(status_code=409, detail="another writer created this version; refresh and retry") from None
    return version


def require_if_match(request: Request, document: Document) -> None:
    value = request.headers.get("if-match")
    if value is None:
        raise HTTPException(status_code=428, detail="If-Match is required")
    if value.strip() == "*":
        return
    version = parse_etag(value)
    if version is None:
        raise HTTPException(status_code=400, detail="malformed If-Match header")
    if version != document.version:
        raise HTTPException(
            status_code=412,
            detail={"message": "document changed", "version": document.version},
        )


def etag_for(version: int) -> str:
    return f'"{version}"'


def content_disposition(name: str) -> str:
    from urllib.parse import quote

    safe = clean_filename(name)
    return f"attachment; filename*=UTF-8''{quote(safe)}"


def path_for(store, sha256: str) -> Path:
    return store.path_for(sha256)
