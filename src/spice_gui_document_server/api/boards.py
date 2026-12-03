"""Lab project boards: columns, cards, comments and their activity log."""

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, select

from ..models import Board, BoardTask, TaskComment, TaskEvent
from ..models.base import utcnow
from ..schemas.board import (
    BoardColumn,
    BoardCreate,
    BoardUpdate,
    CommentCreate,
    CommentUpdate,
    TaskCreate,
    TaskMove,
    TaskUpdate,
)
from ..services.events import audit, emit
from ..services.lookups import display_names
from ..services.permissions import require_library, require_role
from ..services.serializers import board_dict, comment_dict, iso, task_dict
from .deps import CurrentPrincipal, DbSession

router = APIRouter(prefix="/api", tags=["boards"])


async def _board_or_404(db: DbSession, board_id: str) -> Board:
    board = await db.get(Board, board_id)
    if board is None:
        raise HTTPException(status_code=404, detail="board not found")
    return board


async def _task_or_404(db: DbSession, task_id: str) -> BoardTask:
    task = await db.get(BoardTask, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="task not found")
    return task


def _normalize_columns(columns: list[BoardColumn]) -> list[dict]:
    if not columns:
        raise HTTPException(status_code=400, detail="a board needs at least one column")
    seen = set()
    for column in columns:
        if column.id in seen:
            raise HTTPException(status_code=400, detail=f"duplicate column id: {column.id}")
        seen.add(column.id)
    if not any(column.done for column in columns):
        raise HTTPException(status_code=400, detail="mark at least one column as done")
    return [column.model_dump() for column in columns]


def _column(board: Board, column_id: str) -> dict:
    for column in board.columns or []:
        if column.get("id") == column_id:
            return column
    raise HTTPException(status_code=400, detail=f"unknown column: {column_id}")


async def _comment_counts(db: DbSession, task_ids: list[str]) -> dict[str, int]:
    if not task_ids:
        return {}
    rows = (
        await db.execute(
            select(TaskComment.task_id, func.count(TaskComment.id))
            .where(TaskComment.task_id.in_(task_ids), TaskComment.deleted_at.is_(None))
            .group_by(TaskComment.task_id)
        )
    ).all()
    return {task_id: count for task_id, count in rows}


async def _task_payloads(db: DbSession, tasks: list[BoardTask]) -> list[dict]:
    names = await display_names(
        db,
        {task.created_by for task in tasks}
        | {task.updated_by for task in tasks}
        | {task.assignee_id for task in tasks if task.assignee_id},
    )
    counts = await _comment_counts(db, [task.id for task in tasks])
    return [task_dict(task, names=names, comment_count=counts.get(task.id, 0)) for task in tasks]


async def _check_assignee(db: DbSession, library_id: str, user_id: str | None) -> None:
    if user_id is None:
        return
    from ..services.permissions import require_member_user

    await require_member_user(db, user_id, library_id)


async def _check_wip(db: DbSession, board: Board, column: dict, moving_task_id: str, force: bool) -> None:
    limit = column.get("wip_limit")
    if not limit or force:
        return
    count = await db.scalar(
        select(func.count(BoardTask.id)).where(
            BoardTask.board_id == board.id,
            BoardTask.column_id == column["id"],
            BoardTask.archived.is_(False),
            BoardTask.id != moving_task_id,
        )
    )
    if (count or 0) >= limit:
        raise HTTPException(
            status_code=409,
            detail={"message": "column WIP limit reached", "column_id": column["id"], "wip_limit": limit},
        )


@router.get("/libraries/{library_id}/boards")
async def list_boards(library_id: str, principal: CurrentPrincipal, db: DbSession) -> dict:
    await require_library(db, principal.user, library_id, "viewer")
    counts = dict(
        (
            await db.execute(
                select(BoardTask.board_id, func.count(BoardTask.id))
                .join(Board, Board.id == BoardTask.board_id)
                .where(Board.library_id == library_id, BoardTask.archived.is_(False))
                .group_by(BoardTask.board_id)
            )
        ).all()
    )
    boards = (await db.scalars(select(Board).where(Board.library_id == library_id).order_by(Board.created_at))).all()
    names = await display_names(db, {board.created_by for board in boards})
    return {"boards": [board_dict(board, task_count=counts.get(board.id, 0), names=names) for board in boards]}


@router.post("/libraries/{library_id}/boards")
async def create_board(library_id: str, body: BoardCreate, principal: CurrentPrincipal, db: DbSession) -> dict:
    await require_role(db, principal.user, library_id, "editor")
    import copy

    from ..models.board import DEFAULT_COLUMNS

    columns = _normalize_columns(body.columns) if body.columns is not None else copy.deepcopy(DEFAULT_COLUMNS)
    board = Board(
        library_id=library_id,
        name=body.name.strip(),
        columns=columns,
        swimlane=body.swimlane,
        created_by=principal.user.id,
    )
    db.add(board)
    await db.flush()
    emit(db, library_id=library_id, type_="board.created", payload={"id": board.id, "name": board.name}, actor=principal.user)
    audit(db, actor=principal.user, action="board_create", resource_type="board", resource_id=board.id, ip=principal.ip)
    return {"board": board_dict(board, names={principal.user.id: principal.user.display_name or principal.user.username})}


@router.get("/boards/{board_id}")
async def get_board(
    board_id: str,
    principal: CurrentPrincipal,
    db: DbSession,
    include_archived: bool = Query(default=False),
) -> dict:
    board = await _board_or_404(db, board_id)
    role = await require_role(db, principal.user, board.library_id, "viewer")
    filters = [BoardTask.board_id == board.id]
    if not include_archived:
        filters.append(BoardTask.archived.is_(False))
    tasks = (await db.scalars(select(BoardTask).where(*filters).order_by(BoardTask.position, BoardTask.created_at))).all()
    names = await display_names(db, {board.created_by})
    return {
        "board": board_dict(board, task_count=len(tasks), names=names),
        "tasks": await _task_payloads(db, list(tasks)),
        "role": role,
    }


@router.patch("/boards/{board_id}")
async def update_board(board_id: str, body: BoardUpdate, principal: CurrentPrincipal, db: DbSession) -> dict:
    board = await _board_or_404(db, board_id)
    await require_role(db, principal.user, board.library_id, "editor")
    if body.name is not None:
        board.name = body.name.strip()
    if body.swimlane is not None:
        board.swimlane = body.swimlane
    if body.columns is not None:
        columns = _normalize_columns(body.columns)
        new_ids = {column["id"] for column in columns}
        removed = [column["id"] for column in board.columns or [] if column["id"] not in new_ids]
        if removed:
            occupied = (
                await db.scalars(
                    select(BoardTask.column_id).where(BoardTask.board_id == board.id, BoardTask.column_id.in_(removed)).limit(1)
                )
            ).first()
            if occupied:
                raise HTTPException(
                    status_code=409,
                    detail={"message": "cannot remove a column that still has tasks", "column_id": occupied},
                )
        board.columns = columns
    emit(db, library_id=board.library_id, type_="board.updated", payload={"id": board.id}, actor=principal.user)
    audit(
        db,
        actor=principal.user,
        action="board_update",
        resource_type="board",
        resource_id=board.id,
        detail=body.model_dump(exclude_unset=True),
        ip=principal.ip,
    )
    return {"board": board_dict(board)}


@router.delete("/boards/{board_id}")
async def delete_board(board_id: str, principal: CurrentPrincipal, db: DbSession) -> dict:
    board = await _board_or_404(db, board_id)
    await require_role(db, principal.user, board.library_id, "owner")
    name = board.name
    await db.delete(board)
    emit(db, library_id=board.library_id, type_="board.deleted", payload={"id": board_id, "name": name}, actor=principal.user)
    audit(
        db,
        actor=principal.user,
        action="board_delete",
        resource_type="board",
        resource_id=board_id,
        detail={"name": name},
        ip=principal.ip,
    )
    return {"ok": True}


@router.get("/boards/{board_id}/tasks")
async def list_tasks(
    board_id: str,
    principal: CurrentPrincipal,
    db: DbSession,
    include_archived: bool = Query(default=False),
) -> dict:
    board = await _board_or_404(db, board_id)
    await require_role(db, principal.user, board.library_id, "viewer")
    filters = [BoardTask.board_id == board.id]
    if not include_archived:
        filters.append(BoardTask.archived.is_(False))
    tasks = (await db.scalars(select(BoardTask).where(*filters).order_by(BoardTask.position, BoardTask.created_at))).all()
    return {"tasks": await _task_payloads(db, list(tasks))}


@router.post("/boards/{board_id}/tasks")
async def create_task(board_id: str, body: TaskCreate, principal: CurrentPrincipal, db: DbSession) -> dict:
    board = await _board_or_404(db, board_id)
    await require_role(db, principal.user, board.library_id, "editor")
    column = _column(board, body.column_id)
    await _check_assignee(db, board.library_id, body.assignee_id)
    await _check_wip(db, board, column, "", force=False)
    position = body.position
    if position is None:
        maximum = await db.scalar(
            select(func.max(BoardTask.position)).where(BoardTask.board_id == board.id, BoardTask.column_id == body.column_id)
        )
        position = (maximum or 0) + 1024
    task = BoardTask(
        board_id=board.id,
        column_id=body.column_id,
        position=position,
        title=body.title.strip(),
        description=body.description,
        priority=body.priority,
        labels=body.labels,
        assignee_id=body.assignee_id,
        start_date=body.start_date,
        due_date=body.due_date,
        links=body.links,
        checklist=[item.model_dump() for item in body.checklist],
        completed_at=utcnow() if column.get("done") else None,
        created_by=principal.user.id,
        updated_by=principal.user.id,
    )
    db.add(task)
    await db.flush()
    db.add(TaskEvent(task_id=task.id, user_id=principal.user.id, kind="created", detail={"column_id": task.column_id}))
    emit(
        db,
        library_id=board.library_id,
        type_="task.created",
        payload={"id": task.id, "board_id": board.id, "column_id": task.column_id},
        actor=principal.user,
    )
    audit(db, actor=principal.user, action="task_create", resource_type="task", resource_id=task.id, ip=principal.ip)
    return {"task": (await _task_payloads(db, [task]))[0]}


@router.get("/tasks/{task_id}")
async def get_task(task_id: str, principal: CurrentPrincipal, db: DbSession) -> dict:
    task = await _task_or_404(db, task_id)
    board = await _board_or_404(db, task.board_id)
    await require_role(db, principal.user, board.library_id, "viewer")
    return {"task": (await _task_payloads(db, [task]))[0]}


@router.patch("/tasks/{task_id}")
async def update_task(task_id: str, body: TaskUpdate, principal: CurrentPrincipal, db: DbSession) -> dict:
    task = await _task_or_404(db, task_id)
    board = await _board_or_404(db, task.board_id)
    await require_role(db, principal.user, board.library_id, "editor")
    data = body.model_dump(exclude_unset=True)
    expected = data.pop("rev")
    if expected != task.rev:
        raise HTTPException(
            status_code=409,
            detail={"message": "task was modified by someone else", "rev": task.rev, "task": (await _task_payloads(db, [task]))[0]},
        )
    if "assignee_id" in data:
        await _check_assignee(db, board.library_id, data["assignee_id"])
    if "labels" in data:
        data["labels"] = [label.strip()[:40] for label in data["labels"] if label.strip()]
    if "checklist" in data:
        data["checklist"] = [item.model_dump() if hasattr(item, "model_dump") else item for item in body.checklist or []]
    for field, value in data.items():
        setattr(task, field, value)
    task.rev += 1
    task.updated_by = principal.user.id
    task.updated_at = utcnow()
    db.add(TaskEvent(task_id=task.id, user_id=principal.user.id, kind="updated", detail={"fields": sorted(data)}))
    emit(
        db,
        library_id=board.library_id,
        type_="task.updated",
        payload={"id": task.id, "board_id": board.id, "rev": task.rev},
        actor=principal.user,
    )
    audit(
        db,
        actor=principal.user,
        action="task_update",
        resource_type="task",
        resource_id=task.id,
        detail={"fields": sorted(data)},
        ip=principal.ip,
    )
    return {"task": (await _task_payloads(db, [task]))[0]}


@router.post("/tasks/{task_id}/move")
async def move_task(task_id: str, body: TaskMove, principal: CurrentPrincipal, db: DbSession) -> dict:
    task = await _task_or_404(db, task_id)
    board = await _board_or_404(db, task.board_id)
    await require_role(db, principal.user, board.library_id, "editor")
    if body.rev != task.rev:
        raise HTTPException(
            status_code=409,
            detail={"message": "task was modified by someone else", "rev": task.rev, "task": (await _task_payloads(db, [task]))[0]},
        )
    target = _column(board, body.column_id)
    if body.column_id != task.column_id:
        await _check_wip(db, board, target, task.id, body.force)
    position = body.position
    if position is None:
        maximum = await db.scalar(
            select(func.max(BoardTask.position)).where(BoardTask.board_id == board.id, BoardTask.column_id == body.column_id)
        )
        position = (maximum or 0) + 1024
    previous = task.column_id
    task.column_id = body.column_id
    task.position = position
    if target.get("done"):
        if task.completed_at is None:
            task.completed_at = utcnow()
    else:
        task.completed_at = None
    task.rev += 1
    task.updated_by = principal.user.id
    task.updated_at = utcnow()
    db.add(TaskEvent(task_id=task.id, user_id=principal.user.id, kind="moved", detail={"from": previous, "to": task.column_id}))
    emit(
        db,
        library_id=board.library_id,
        type_="task.moved",
        payload={"id": task.id, "board_id": board.id, "from": previous, "to": task.column_id},
        actor=principal.user,
    )
    audit(
        db,
        actor=principal.user,
        action="task_move",
        resource_type="task",
        resource_id=task.id,
        detail={"from": previous, "to": task.column_id},
        ip=principal.ip,
    )
    return {"task": (await _task_payloads(db, [task]))[0]}


@router.delete("/tasks/{task_id}")
async def delete_task(task_id: str, principal: CurrentPrincipal, db: DbSession) -> dict:
    task = await _task_or_404(db, task_id)
    board = await _board_or_404(db, task.board_id)
    await require_role(db, principal.user, board.library_id, "editor")
    await db.delete(task)
    emit(db, library_id=board.library_id, type_="task.deleted", payload={"id": task_id, "board_id": board.id}, actor=principal.user)
    audit(db, actor=principal.user, action="task_delete", resource_type="task", resource_id=task_id, ip=principal.ip)
    return {"ok": True}


@router.get("/tasks/{task_id}/comments")
async def list_comments(task_id: str, principal: CurrentPrincipal, db: DbSession) -> dict:
    task = await _task_or_404(db, task_id)
    board = await _board_or_404(db, task.board_id)
    await require_role(db, principal.user, board.library_id, "viewer")
    comments = (
        await db.scalars(
            select(TaskComment)
            .where(TaskComment.task_id == task.id, TaskComment.deleted_at.is_(None))
            .order_by(TaskComment.created_at)
        )
    ).all()
    names = await display_names(db, {comment.author_id for comment in comments})
    return {"comments": [comment_dict(comment, names=names) for comment in comments]}


@router.post("/tasks/{task_id}/comments")
async def create_comment(task_id: str, body: CommentCreate, principal: CurrentPrincipal, db: DbSession) -> dict:
    task = await _task_or_404(db, task_id)
    board = await _board_or_404(db, task.board_id)
    await require_role(db, principal.user, board.library_id, "editor")
    comment = TaskComment(task_id=task.id, author_id=principal.user.id, body=body.body)
    db.add(comment)
    await db.flush()
    db.add(TaskEvent(task_id=task.id, user_id=principal.user.id, kind="commented", detail={"comment_id": comment.id}))
    emit(
        db,
        library_id=board.library_id,
        type_="task.commented",
        payload={"id": task.id, "board_id": board.id, "comment_id": comment.id},
        actor=principal.user,
    )
    audit(db, actor=principal.user, action="task_comment", resource_type="task", resource_id=task.id, ip=principal.ip)
    return {"comment": comment_dict(comment, names={principal.user.id: principal.user.display_name or principal.user.username})}


async def _comment_or_404(db: DbSession, comment_id: str) -> TaskComment:
    comment = await db.get(TaskComment, comment_id)
    if comment is None:
        raise HTTPException(status_code=404, detail="comment not found")
    return comment


async def _comment_can_edit(db: DbSession, comment: TaskComment, principal: CurrentPrincipal) -> None:
    task = await _task_or_404(db, comment.task_id)
    board = await _board_or_404(db, task.board_id)
    role = await require_role(db, principal.user, board.library_id, "viewer")
    if comment.author_id != principal.user.id and role != "owner" and principal.user.role != "admin":
        raise HTTPException(status_code=403, detail="only the author or a library owner can edit this comment")


@router.patch("/comments/{comment_id}")
async def update_comment(comment_id: str, body: CommentUpdate, principal: CurrentPrincipal, db: DbSession) -> dict:
    comment = await _comment_or_404(db, comment_id)
    await _comment_can_edit(db, comment, principal)
    comment.body = body.body
    comment.edited_at = utcnow()
    return {"comment": comment_dict(comment)}


@router.delete("/comments/{comment_id}")
async def delete_comment(comment_id: str, principal: CurrentPrincipal, db: DbSession) -> dict:
    comment = await _comment_or_404(db, comment_id)
    await _comment_can_edit(db, comment, principal)
    comment.deleted_at = utcnow()
    return {"ok": True}


@router.get("/tasks/{task_id}/events")
async def task_events(task_id: str, principal: CurrentPrincipal, db: DbSession) -> dict:
    task = await _task_or_404(db, task_id)
    board = await _board_or_404(db, task.board_id)
    await require_role(db, principal.user, board.library_id, "viewer")
    events = (await db.scalars(select(TaskEvent).where(TaskEvent.task_id == task.id).order_by(TaskEvent.created_at.desc()))).all()
    names = await display_names(db, {event.user_id for event in events})
    return {
        "events": [
            {
                "id": event.id,
                "kind": event.kind,
                "detail": event.detail,
                "user": {"id": event.user_id, "display_name": names.get(event.user_id, "")},
                "created_at": iso(event.created_at),
            }
            for event in events
        ]
    }
