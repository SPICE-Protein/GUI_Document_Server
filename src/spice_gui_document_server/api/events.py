"""Change feed: paginated history and a server-sent event stream."""

import asyncio
import json

from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy import func, select
from sse_starlette.sse import EventSourceResponse

from ..models import Event, LibraryMember
from ..services.lookups import display_names
from ..services.permissions import require_role, role_for
from ..services.serializers import event_dict
from .deps import CurrentPrincipal, DbSession, resolve_principal

router = APIRouter(prefix="/api/events", tags=["events"])


async def _allowed_libraries(db: DbSession, user, library_id: str | None) -> list[str] | None:
    """Return None when the caller may see every library (admin, no filter)."""
    if library_id:
        await require_role(db, user, library_id, "viewer")
        return [library_id]
    if user.role == "admin":
        return None
    return list((await db.scalars(select(LibraryMember.library_id).where(LibraryMember.user_id == user.id))).all())


@router.get("")
async def list_events(
    principal: CurrentPrincipal,
    db: DbSession,
    library_id: str | None = Query(default=None),
    since: int = Query(default=0, ge=0),
    type: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=100, ge=1, le=500),
) -> dict:
    allowed = await _allowed_libraries(db, principal.user, library_id)
    filters = [Event.id > since]
    if allowed is not None:
        filters.append(Event.library_id.in_(allowed) | Event.library_id.is_(None))
    if type:
        filters.append(Event.type.startswith(type))
    events = (await db.scalars(select(Event).where(*filters).order_by(Event.id).limit(limit))).all()
    names = await display_names(db, {event.actor_id for event in events if event.actor_id})
    return {
        "events": [{**event_dict(event), "actor_name": names.get(event.actor_id or "", "")} for event in events],
        "last_id": events[-1].id if events else since,
    }


@router.get("/stream")
async def stream_events(
    request: Request,
    library_id: str | None = Query(default=None),
    since: int | None = Query(default=None, ge=0),
):
    settings = request.app.state.settings
    factory = request.app.state.session_factory
    async with factory() as db:
        principal = await resolve_principal(request, db, allow_query_token=True)
        if principal is None:
            raise HTTPException(status_code=401, detail="authentication required")
        allowed = await _allowed_libraries(db, principal.user, library_id)
        if since is None:
            since = (await db.scalar(select(func.max(Event.id)))) or 0
        await db.commit()

    async def generate():
        cursor = since
        while True:
            if await request.is_disconnected():
                break
            async with factory() as db:
                filters = [Event.id > cursor]
                if allowed is not None:
                    filters.append(Event.library_id.in_(allowed) | Event.library_id.is_(None))
                rows = (await db.scalars(select(Event).where(*filters).order_by(Event.id).limit(200))).all()
            for row in rows:
                cursor = row.id
                yield {
                    "event": "change",
                    "id": str(row.id),
                    "data": json.dumps(event_dict(row), default=str),
                }
            await asyncio.sleep(settings.event_poll_seconds)

    return EventSourceResponse(generate(), ping=15, retry=3000)


@router.get("/{event_id}")
async def get_event(event_id: int, principal: CurrentPrincipal, db: DbSession) -> dict:
    event = await db.get(Event, event_id)
    if event is None:
        raise HTTPException(status_code=404, detail="event not found")
    if event.library_id:
        role = await role_for(db, principal.user, event.library_id)
        if role is None:
            raise HTTPException(status_code=404, detail="event not found")
    elif principal.user.role != "admin":
        raise HTTPException(status_code=404, detail="event not found")
    names = await display_names(db, {event.actor_id} if event.actor_id else set())
    return {**event_dict(event), "actor_name": names.get(event.actor_id or "", "")}
