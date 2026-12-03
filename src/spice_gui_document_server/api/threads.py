"""Forum categories, threads, replies, attachments and read markers."""

from datetime import datetime

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, select

from ..models import Document, Post, PostDocument, Thread, ThreadCategory, ThreadRead
from ..models.base import utcnow
from ..schemas.thread import (
    CategoryCreate,
    CategoryUpdate,
    PostCreate,
    PostUpdate,
    ThreadCreate,
    ThreadUpdate,
)
from ..services.events import audit, emit
from ..services.lookups import display_names
from ..services.permissions import require_library, require_role
from ..services.serializers import iso, post_dict, thread_dict
from .deps import CurrentPrincipal, DbSession

router = APIRouter(prefix="/api", tags=["threads"])

EPOCH = datetime(1970, 1, 1)


async def _thread_or_404(db: DbSession, thread_id: str) -> Thread:
    thread = await db.get(Thread, thread_id)
    if thread is None or thread.deleted_at is not None:
        raise HTTPException(status_code=404, detail="thread not found")
    return thread


def _unread_expression(user_id: str):
    read_at = (
        select(ThreadRead.last_read_at)
        .where(ThreadRead.thread_id == Thread.id, ThreadRead.user_id == user_id)
        .correlate(Thread)
        .scalar_subquery()
    )
    return (
        select(func.count(Post.id))
        .where(
            Post.thread_id == Thread.id,
            Post.deleted_at.is_(None),
            Post.author_id != user_id,
            Post.created_at > func.coalesce(read_at, EPOCH),
        )
        .correlate(Thread)
        .scalar_subquery()
    )


async def _category_ok(db: DbSession, library_id: str, category_id: str | None) -> ThreadCategory | None:
    if category_id is None:
        return None
    category = await db.get(ThreadCategory, category_id)
    if category is None or category.library_id != library_id:
        raise HTTPException(status_code=400, detail="category is not in this library")
    return category


async def _attachment_documents(db: DbSession, library_id: str, document_ids: list[str]) -> list[Document]:
    if not document_ids:
        return []
    unique = list(dict.fromkeys(document_ids))
    documents = (
        await db.scalars(
            select(Document).where(
                Document.id.in_(unique),
                Document.library_id == library_id,
                Document.deleted_at.is_(None),
            )
        )
    ).all()
    if len(documents) != len(unique):
        raise HTTPException(status_code=400, detail="attachment must be a live document in this library")
    return list(documents)


async def _attachment_payloads(db: DbSession, post_ids: list[str]) -> dict[str, list[dict]]:
    if not post_ids:
        return {}
    rows = (
        await db.execute(
            select(PostDocument.post_id, Document)
            .join(Document, Document.id == PostDocument.document_id)
            .where(PostDocument.post_id.in_(post_ids))
        )
    ).all()
    grouped: dict[str, list[dict]] = {}
    for post_id, document in rows:
        grouped.setdefault(post_id, []).append(
            {
                "id": document.id,
                "name": document.name,
                "kind": document.kind,
                "mime": document.mime,
                "size": document.size,
                "version": document.version,
                "updated_at": iso(document.updated_at),
            }
        )
    return grouped


async def _post_payloads(db: DbSession, posts: list[Post]) -> list[dict]:
    names = await display_names(db, {post.author_id for post in posts})
    attachments = await _attachment_payloads(db, [post.id for post in posts])
    return [post_dict(post, names=names, attachments=attachments.get(post.id, [])) for post in posts]


async def _thread_payload(db: DbSession, thread: Thread, user_id: str, role: str, unread: int | None = None) -> dict:
    names = await display_names(db, {thread.author_id})
    category_name = ""
    if thread.category_id:
        category = await db.get(ThreadCategory, thread.category_id)
        category_name = category.name if category else ""
    if unread is None:
        unread = (
            await db.scalar(
                select(func.count(Post.id)).where(
                    Post.thread_id == thread.id,
                    Post.deleted_at.is_(None),
                    Post.author_id != user_id,
                    Post.created_at
                    > func.coalesce(
                        select(ThreadRead.last_read_at)
                        .where(ThreadRead.thread_id == thread.id, ThreadRead.user_id == user_id)
                        .scalar_subquery(),
                        EPOCH,
                    ),
                )
            )
        ) or 0
    return thread_dict(thread, names=names, category_name=category_name, unread=unread)


@router.get("/libraries/{library_id}/thread-categories")
async def list_categories(library_id: str, principal: CurrentPrincipal, db: DbSession) -> dict:
    await require_library(db, principal.user, library_id, "viewer")
    categories = (
        await db.scalars(
            select(ThreadCategory)
            .where(ThreadCategory.library_id == library_id)
            .order_by(ThreadCategory.position, ThreadCategory.name)
        )
    ).all()
    counts = dict(
        (
            await db.execute(
                select(Thread.category_id, func.count(Thread.id))
                .where(Thread.library_id == library_id, Thread.deleted_at.is_(None))
                .group_by(Thread.category_id)
            )
        ).all()
    )
    return {
        "categories": [
            {
                "id": category.id,
                "library_id": category.library_id,
                "name": category.name,
                "position": category.position,
                "thread_count": counts.get(category.id, 0),
                "created_at": iso(category.created_at),
            }
            for category in categories
        ]
    }


@router.post("/libraries/{library_id}/thread-categories")
async def create_category(library_id: str, body: CategoryCreate, principal: CurrentPrincipal, db: DbSession) -> dict:
    await require_role(db, principal.user, library_id, "editor")
    exists = await db.scalar(
        select(ThreadCategory.id).where(ThreadCategory.library_id == library_id, ThreadCategory.name == body.name.strip())
    )
    if exists:
        raise HTTPException(status_code=409, detail="category name already exists")
    category = ThreadCategory(library_id=library_id, name=body.name.strip(), position=body.position)
    db.add(category)
    await db.flush()
    audit(
        db,
        actor=principal.user,
        action="category_create",
        resource_type="thread_category",
        resource_id=category.id,
        ip=principal.ip,
    )
    return {
        "category": {
            "id": category.id,
            "library_id": category.library_id,
            "name": category.name,
            "position": category.position,
            "thread_count": 0,
            "created_at": iso(category.created_at),
        }
    }


@router.patch("/thread-categories/{category_id}")
async def update_category(category_id: str, body: CategoryUpdate, principal: CurrentPrincipal, db: DbSession) -> dict:
    category = await db.get(ThreadCategory, category_id)
    if category is None:
        raise HTTPException(status_code=404, detail="category not found")
    await require_role(db, principal.user, category.library_id, "editor")
    if body.name is not None:
        category.name = body.name.strip()
    if body.position is not None:
        category.position = body.position
    return {
        "category": {
            "id": category.id,
            "library_id": category.library_id,
            "name": category.name,
            "position": category.position,
        }
    }


@router.delete("/thread-categories/{category_id}")
async def delete_category(category_id: str, principal: CurrentPrincipal, db: DbSession) -> dict:
    category = await db.get(ThreadCategory, category_id)
    if category is None:
        raise HTTPException(status_code=404, detail="category not found")
    await require_role(db, principal.user, category.library_id, "editor")
    await db.delete(category)
    audit(
        db,
        actor=principal.user,
        action="category_delete",
        resource_type="thread_category",
        resource_id=category_id,
        ip=principal.ip,
    )
    return {"ok": True}


@router.get("/libraries/{library_id}/threads")
async def list_threads(
    library_id: str,
    principal: CurrentPrincipal,
    db: DbSession,
    category_id: str | None = Query(default=None),
    q: str | None = Query(default=None, max_length=200),
    unread_only: bool = Query(default=False),
    mine: bool = Query(default=False),
    solved: bool | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> dict:
    await require_library(db, principal.user, library_id, "viewer")
    unread = _unread_expression(principal.user.id)
    filters = [Thread.library_id == library_id, Thread.deleted_at.is_(None)]
    if category_id:
        filters.append(Thread.category_id == category_id)
    if q:
        needle = f"%{q.strip()}%"
        filters.append(
            Thread.title.ilike(needle)
            | select(Post.id).where(Post.thread_id == Thread.id, Post.body_md.ilike(needle), Post.deleted_at.is_(None)).exists()
        )
    if mine:
        filters.append(Thread.author_id == principal.user.id)
    if solved is not None:
        filters.append(Thread.solved.is_(solved))
    if unread_only:
        filters.append(unread > 0)

    total = await db.scalar(select(func.count(Thread.id)).where(*filters))
    rows = (
        await db.execute(
            select(Thread, unread)
            .where(*filters)
            .order_by(Thread.pinned.desc(), Thread.last_post_at.desc())
            .limit(limit)
            .offset(offset)
        )
    ).all()
    threads = [row[0] for row in rows]
    categories = {
        category.id: category.name
        for category in (await db.scalars(select(ThreadCategory).where(ThreadCategory.library_id == library_id))).all()
    }
    names = await display_names(db, {thread.author_id for thread in threads})
    last_authors: dict[str, str] = {}
    if threads:
        recent = (
            await db.execute(
                select(Post.thread_id, Post.author_id)
                .where(Post.thread_id.in_([thread.id for thread in threads]), Post.deleted_at.is_(None))
                .order_by(Post.created_at.desc())
            )
        ).all()
        for thread_id, author_id in recent:
            last_authors.setdefault(thread_id, author_id)
    author_names = await display_names(db, set(last_authors.values()))
    return {
        "threads": [
            {
                **thread_dict(
                    thread,
                    names=names,
                    category_name=categories.get(thread.category_id or "", ""),
                    unread=count or 0,
                    last_post_author=author_names.get(last_authors.get(thread.id, ""), ""),
                ),
            }
            for thread, count in rows
        ],
        "total": total or 0,
        "limit": limit,
        "offset": offset,
    }


@router.post("/libraries/{library_id}/threads")
async def create_thread(library_id: str, body: ThreadCreate, principal: CurrentPrincipal, db: DbSession) -> dict:
    await require_role(db, principal.user, library_id, "viewer")
    await _category_ok(db, library_id, body.category_id)
    documents = await _attachment_documents(db, library_id, body.attachments)
    thread = Thread(
        library_id=library_id,
        category_id=body.category_id,
        title=body.title.strip(),
        author_id=principal.user.id,
        post_count=1,
        last_post_at=utcnow(),
    )
    db.add(thread)
    await db.flush()
    post = Post(thread_id=thread.id, author_id=principal.user.id, body_md=body.body_md)
    db.add(post)
    await db.flush()
    for document in documents:
        db.add(PostDocument(post_id=post.id, document_id=document.id))
    emit(db, library_id=library_id, type_="thread.created", payload={"id": thread.id, "title": thread.title}, actor=principal.user)
    audit(db, actor=principal.user, action="thread_create", resource_type="thread", resource_id=thread.id, ip=principal.ip)
    payload = await _thread_payload(db, thread, principal.user.id, "viewer", unread=0)
    return {"thread": payload, "post": (await _post_payloads(db, [post]))[0]}


@router.get("/threads/{thread_id}")
async def get_thread(thread_id: str, principal: CurrentPrincipal, db: DbSession) -> dict:
    thread = await _thread_or_404(db, thread_id)
    role = await require_role(db, principal.user, thread.library_id, "viewer")
    posts = (await db.scalars(select(Post).where(Post.thread_id == thread.id).order_by(Post.created_at))).all()
    return {
        "thread": await _thread_payload(db, thread, principal.user.id, role),
        "posts": await _post_payloads(db, list(posts)),
        "role": role,
    }


@router.patch("/threads/{thread_id}")
async def update_thread(thread_id: str, body: ThreadUpdate, principal: CurrentPrincipal, db: DbSession) -> dict:
    thread = await _thread_or_404(db, thread_id)
    role = await require_role(db, principal.user, thread.library_id, "viewer")
    is_editor = role in {"editor", "owner"} or principal.user.role == "admin"
    if thread.author_id != principal.user.id and not is_editor:
        raise HTTPException(status_code=403, detail="only the author or a library editor can edit this thread")
    moderation = {"pinned", "locked", "solved"}
    if not is_editor and moderation & body.model_fields_set:
        raise HTTPException(status_code=403, detail="only a library editor can pin, lock or solve threads")
    if body.title is not None:
        thread.title = body.title.strip()
    if "category_id" in body.model_fields_set:
        await _category_ok(db, thread.library_id, body.category_id)
        thread.category_id = body.category_id
    if body.pinned is not None:
        thread.pinned = body.pinned
    if body.locked is not None:
        thread.locked = body.locked
    if body.solved is not None:
        thread.solved = body.solved
    emit(db, library_id=thread.library_id, type_="thread.updated", payload={"id": thread.id}, actor=principal.user)
    audit(
        db,
        actor=principal.user,
        action="thread_update",
        resource_type="thread",
        resource_id=thread.id,
        detail=body.model_dump(exclude_unset=True),
        ip=principal.ip,
    )
    return {"thread": await _thread_payload(db, thread, principal.user.id, role)}


@router.delete("/threads/{thread_id}")
async def delete_thread(thread_id: str, principal: CurrentPrincipal, db: DbSession) -> dict:
    thread = await _thread_or_404(db, thread_id)
    role = await require_role(db, principal.user, thread.library_id, "viewer")
    is_editor = role in {"editor", "owner"} or principal.user.role == "admin"
    if thread.author_id != principal.user.id and not is_editor:
        raise HTTPException(status_code=403, detail="only the author or a library editor can delete this thread")
    thread.deleted_at = utcnow()
    emit(
        db,
        library_id=thread.library_id,
        type_="thread.deleted",
        payload={"id": thread.id, "title": thread.title},
        actor=principal.user,
    )
    audit(db, actor=principal.user, action="thread_delete", resource_type="thread", resource_id=thread.id, ip=principal.ip)
    return {"ok": True}


@router.post("/threads/{thread_id}/posts")
async def create_post(thread_id: str, body: PostCreate, principal: CurrentPrincipal, db: DbSession) -> dict:
    thread = await _thread_or_404(db, thread_id)
    await require_role(db, principal.user, thread.library_id, "viewer")
    if thread.locked:
        raise HTTPException(status_code=403, detail="thread is locked")
    if body.parent_id:
        parent = await db.get(Post, body.parent_id)
        if parent is None or parent.thread_id != thread.id or parent.deleted_at is not None:
            raise HTTPException(status_code=400, detail="parent post is not in this thread")
    documents = await _attachment_documents(db, thread.library_id, body.attachments)
    post = Post(
        thread_id=thread.id,
        parent_id=body.parent_id,
        author_id=principal.user.id,
        body_md=body.body_md,
    )
    db.add(post)
    await db.flush()
    for document in documents:
        db.add(PostDocument(post_id=post.id, document_id=document.id))
    thread.post_count += 1
    thread.last_post_at = utcnow()
    thread.updated_at = utcnow()
    emit(
        db, library_id=thread.library_id, type_="thread.posted", payload={"id": thread.id, "post_id": post.id}, actor=principal.user
    )
    audit(db, actor=principal.user, action="post_create", resource_type="post", resource_id=post.id, ip=principal.ip)
    return {"post": (await _post_payloads(db, [post]))[0], "post_count": thread.post_count}


@router.patch("/posts/{post_id}")
async def update_post(post_id: str, body: PostUpdate, principal: CurrentPrincipal, db: DbSession) -> dict:
    post = await db.get(Post, post_id)
    if post is None or post.deleted_at is not None:
        raise HTTPException(status_code=404, detail="post not found")
    thread = await _thread_or_404(db, post.thread_id)
    role = await require_role(db, principal.user, thread.library_id, "viewer")
    if post.author_id != principal.user.id and role not in {"owner"} and principal.user.role != "admin":
        raise HTTPException(status_code=403, detail="only the author can edit this post")
    post.body_md = body.body_md
    post.edited_at = utcnow()
    return {"post": (await _post_payloads(db, [post]))[0]}


@router.delete("/posts/{post_id}")
async def delete_post(post_id: str, principal: CurrentPrincipal, db: DbSession) -> dict:
    post = await db.get(Post, post_id)
    if post is None or post.deleted_at is not None:
        raise HTTPException(status_code=404, detail="post not found")
    thread = await _thread_or_404(db, post.thread_id)
    role = await require_role(db, principal.user, thread.library_id, "viewer")
    is_editor = role in {"editor", "owner"} or principal.user.role == "admin"
    if post.author_id != principal.user.id and not is_editor:
        raise HTTPException(status_code=403, detail="only the author or a library editor can delete this post")
    post.deleted_at = utcnow()
    thread.post_count = max(0, thread.post_count - 1)
    emit(
        db,
        library_id=thread.library_id,
        type_="thread.post_deleted",
        payload={"id": thread.id, "post_id": post.id},
        actor=principal.user,
    )
    return {"ok": True}


@router.post("/threads/{thread_id}/read")
async def mark_read(thread_id: str, principal: CurrentPrincipal, db: DbSession) -> dict:
    thread = await _thread_or_404(db, thread_id)
    await require_role(db, principal.user, thread.library_id, "viewer")
    marker = await db.get(ThreadRead, (thread.id, principal.user.id))
    now = utcnow()
    if marker is None:
        db.add(ThreadRead(thread_id=thread.id, user_id=principal.user.id, last_read_at=now))
    else:
        marker.last_read_at = now
    return {"ok": True, "unread": 0, "last_read_at": iso(now)}
