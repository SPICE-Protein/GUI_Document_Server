"""Change feed and audit helpers. Callers commit the surrounding session."""

from sqlalchemy.ext.asyncio import AsyncSession

from ..models import AuditEvent, Event, User


def emit(
    db: AsyncSession,
    *,
    library_id: str | None,
    type_: str,
    payload: dict,
    actor: User | None = None,
) -> None:
    db.add(
        Event(
            library_id=library_id,
            type=type_,
            payload=payload,
            actor_id=actor.id if actor else None,
        )
    )


def audit(
    db: AsyncSession,
    *,
    actor: User | None,
    action: str,
    resource_type: str,
    resource_id: str = "",
    detail: dict | None = None,
    ip: str = "",
) -> None:
    db.add(
        AuditEvent(
            user_id=actor.id if actor else None,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            detail=detail or {},
            ip=ip,
        )
    )
