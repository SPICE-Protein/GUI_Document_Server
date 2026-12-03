import httpx


async def test_server_identity_settings(client, admin):
    updated = await client.patch(
        "/api/admin/settings",
        json={
            "lab_name": "Zhang Lab",
            "server_name": "Zhang Lab Files",
            "description": "Shared reagents and protocols",
            "accent_color": "#0f766e",
            "registration_mode": "invite",
        },
        headers=admin["headers"],
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["settings"]["lab_name"] == "Zhang Lab"

    public = await client.get("/api/server")
    assert public.json()["lab_name"] == "Zhang Lab"
    assert public.json()["server_name"] == "Zhang Lab Files"
    assert public.json()["accent_color"] == "#0f766e"

    status = await client.get("/api/auth/status")
    assert status.json()["server"]["lab_name"] == "Zhang Lab"


async def test_invite_lifecycle(client, admin, library):
    created = await client.post(
        "/api/admin/invites",
        json={"note": "rotation", "role": "admin", "library_id": library["id"], "max_uses": 2},
        headers=admin["headers"],
    )
    assert created.status_code == 200
    invite = created.json()["invite"]
    assert invite["status"] == "active"
    assert invite["library_name"] == "Lab Notebook"

    listing = await client.get("/api/admin/invites")
    assert len(listing.json()["invites"]) == 1

    revoked = await client.delete(f"/api/admin/invites/{invite['id']}", headers=admin["headers"])
    assert revoked.status_code == 200
    assert revoked.json()["invite"]["status"] == "revoked"

    used = await client.post(
        "/api/auth/register",
        json={"username": "late", "password": "password123", "invite_code": invite["code"]},
    )
    assert used.status_code == 403


async def test_admin_stats_audit_sessions_and_tokens(client, admin, library, token_headers):
    await client.post(
        f"/api/libraries/{library['id']}/folders",
        json={"name": "Raw data"},
        headers=admin["headers"],
    )
    stats = await client.get("/api/admin/stats", headers=admin["headers"])
    assert stats.status_code == 200
    body = stats.json()
    assert body["users"]["total"] == 1
    assert body["libraries"] == 1
    assert body["folders"] == 1
    assert body["tokens"] == 1

    audit = await client.get("/api/admin/audit", headers=admin["headers"])
    actions = {event["action"] for event in audit.json()["events"]}
    assert {"setup", "library_create", "folder_create", "token_create"} <= actions

    sessions = await client.get("/api/admin/sessions", headers=admin["headers"])
    assert sessions.json()["sessions"][0]["current"] is True

    tokens = await client.get("/api/admin/tokens", headers=admin["headers"])
    assert tokens.json()["tokens"][0]["name"] == "GUI"

    me = await client.get("/api/auth/me")
    assert me.json()["csrf"]


async def test_user_administration_guards(client, admin):
    created = await client.post(
        "/api/users",
        json={"username": "temp", "password": "password123"},
        headers=admin["headers"],
    )
    user_id = created.json()["user"]["id"]

    demoted = await client.patch(f"/api/users/{user_id}", json={"role": "admin"}, headers=admin["headers"])
    assert demoted.status_code == 200
    self_demote = await client.patch(f"/api/users/{admin['user']['id']}", json={"role": "user"}, headers=admin["headers"])
    assert self_demote.status_code == 400

    deleted = await client.delete(f"/api/users/{user_id}", headers=admin["headers"])
    assert deleted.status_code == 200


async def test_storage_gc_removes_orphans(client, app, admin):
    store = app.state.store
    sha, size = await store.save_async_stream(_chunks(b"orphan bytes"))
    assert size == 12
    response = await client.post("/api/admin/storage/gc?min_age_seconds=0", headers=admin["headers"])
    assert response.status_code == 200
    assert response.json()["removed"] == 1
    assert sha not in {name for name, _path in store.iter_blobs()}


async def _chunks(payload: bytes):
    yield payload


async def test_settings_are_admin_only(client, admin):
    created = await client.post(
        "/api/users",
        json={"username": "member", "password": "password123"},
        headers=admin["headers"],
    )
    assert created.status_code == 200

    other = httpx.AsyncClient(transport=client._transport, base_url="http://test")
    async with other:
        response = await other.post("/api/auth/login", json={"username": "member", "password": "password123"})
        headers = {"x-sgds-csrf": response.json()["csrf"]}
        refused = await other.get("/api/admin/settings", headers=headers)
        assert refused.status_code == 403
        update = await other.patch("/api/admin/settings", json={"lab_name": "Not mine"}, headers=headers)
        assert update.status_code == 403

    blank = await client.patch("/api/admin/settings", json={"lab_name": "   "}, headers=admin["headers"])
    assert blank.status_code == 400
    bad_colour = await client.patch("/api/admin/settings", json={"accent_color": "teal"}, headers=admin["headers"])
    assert bad_colour.status_code == 422
