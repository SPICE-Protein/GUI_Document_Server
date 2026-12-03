COLUMNS = [
    {"id": "backlog", "name": "Backlog", "done": False},
    {"id": "doing", "name": "Doing", "wip_limit": 2, "done": False},
    {"id": "done", "name": "Done", "done": True},
]


async def _board(client, admin, library):
    response = await client.post(
        f"/api/libraries/{library['id']}/boards",
        json={"name": "Project board", "columns": COLUMNS},
        headers=admin["headers"],
    )
    assert response.status_code == 200, response.text
    return response.json()["board"]


async def _task(client, admin, board, title="Task", column="backlog", **extra):
    response = await client.post(
        f"/api/boards/{board['id']}/tasks",
        json={"title": title, "column_id": column, **extra},
        headers=admin["headers"],
    )
    return response


async def test_board_task_flow_rev_and_completion(client, admin, library):
    board = await _board(client, admin, library)
    assert [column["id"] for column in board["columns"]] == ["backlog", "doing", "done"]

    created = await _task(client, admin, board, "Read the paper", priority="high", labels=["reading"])
    assert created.status_code == 200, created.text
    task = created.json()["task"]
    assert task["rev"] == 1
    assert task["position"] > 0

    updated = await client.patch(
        f"/api/tasks/{task['id']}",
        json={"rev": 1, "title": "Read two papers", "checklist": [{"id": "c1", "text": "PDF", "done": True}]},
        headers=admin["headers"],
    )
    assert updated.status_code == 200
    assert updated.json()["task"]["rev"] == 2
    assert updated.json()["task"]["checklist"][0]["done"] is True

    stale = await client.patch(
        f"/api/tasks/{task['id']}",
        json={"rev": 1, "title": "Lost update"},
        headers=admin["headers"],
    )
    assert stale.status_code == 409
    assert "rev" in stale.json()["detail"]

    moved = await client.post(
        f"/api/tasks/{task['id']}/move",
        json={"rev": 2, "column_id": "done"},
        headers=admin["headers"],
    )
    assert moved.status_code == 200
    assert moved.json()["task"]["completed_at"] is not None
    assert moved.json()["task"]["rev"] == 3

    back = await client.post(
        f"/api/tasks/{task['id']}/move",
        json={"rev": 3, "column_id": "backlog"},
        headers=admin["headers"],
    )
    assert back.json()["task"]["completed_at"] is None

    events = await client.get(f"/api/tasks/{task['id']}/events")
    assert [event["kind"] for event in events.json()["events"]] == ["moved", "moved", "updated", "created"]


async def test_wip_limit_and_force(client, admin, library):
    board = await _board(client, admin, library)
    for index in range(2):
        assert (await _task(client, admin, board, f"Active {index}", column="doing")).status_code == 200

    refused = await _task(client, admin, board, "One too many", column="doing")
    assert refused.status_code == 409
    assert refused.json()["detail"]["wip_limit"] == 2

    waiting = await _task(client, admin, board, "Waiting", column="backlog")
    task_id = waiting.json()["task"]["id"]
    blocked = await client.post(
        f"/api/tasks/{task_id}/move",
        json={"rev": 1, "column_id": "doing"},
        headers=admin["headers"],
    )
    assert blocked.status_code == 409
    forced = await client.post(
        f"/api/tasks/{task_id}/move",
        json={"rev": 1, "column_id": "doing", "force": True},
        headers=admin["headers"],
    )
    assert forced.status_code == 200


async def test_board_columns_and_comments(client, admin, library):
    board = await _board(client, admin, library)
    task = (await _task(client, admin, board)).json()["task"]

    occupied = await client.patch(
        f"/api/boards/{board['id']}",
        json={"columns": [column for column in COLUMNS if column["id"] != "backlog"]},
        headers=admin["headers"],
    )
    assert occupied.status_code == 409

    comment = await client.post(
        f"/api/tasks/{task['id']}/comments",
        json={"body": "Looks good"},
        headers=admin["headers"],
    )
    assert comment.status_code == 200
    listed = await client.get(f"/api/tasks/{task['id']}/comments")
    assert listed.json()["comments"][0]["body"] == "Looks good"

    detail = await client.get(f"/api/boards/{board['id']}")
    assert detail.json()["tasks"][0]["comment_count"] == 1

    archived = await client.patch(
        f"/api/tasks/{task['id']}",
        json={"rev": 1, "archived": True},
        headers=admin["headers"],
    )
    assert archived.status_code == 200
    assert (await client.get(f"/api/boards/{board['id']}")).json()["tasks"] == []
    with_archived = await client.get(f"/api/boards/{board['id']}?include_archived=true")
    assert len(with_archived.json()["tasks"]) == 1
