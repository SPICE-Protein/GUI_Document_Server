import httpx
from conftest import login


async def test_status_reports_setup_and_server_identity(client):
    response = await client.get("/api/server")
    assert response.status_code == 200
    body = response.json()
    assert body["setup_required"] is True
    assert body["lab_name"] == "SPICE Lab"
    assert body["registration"]["mode"] == "invite"

    status = await client.get("/api/auth/status")
    assert status.status_code == 200
    assert status.json()["setup_required"] is True


async def test_setup_creates_admin_and_refuses_second_setup(client):
    response = await client.post(
        "/api/auth/setup",
        json={"username": "Admin", "password": "password123", "lab_name": "Zhang Lab"},
    )
    assert response.status_code == 200
    assert response.json()["user"]["role"] == "admin"
    assert response.json()["csrf"]

    again = await client.post(
        "/api/auth/setup",
        json={"username": "other", "password": "password123"},
    )
    assert again.status_code == 409

    server = await client.get("/api/server")
    assert server.json()["lab_name"] == "Zhang Lab"
    assert server.json()["setup_required"] is False


async def test_login_logout_and_password_change(client, admin):
    me = await client.get("/api/auth/me")
    assert me.status_code == 200

    logout = await client.post("/api/auth/logout", headers=admin["headers"])
    assert logout.status_code == 200
    assert (await client.get("/api/auth/me")).status_code == 401

    admin_session = await login(client, "admin")
    changed = await client.post(
        "/api/auth/password",
        json={"current_password": "password123", "new_password": "newpassword123"},
        headers=admin_session["headers"],
    )
    assert changed.status_code == 200

    fresh = httpx.AsyncClient(transport=client._transport, base_url="http://test")
    async with fresh:
        old = await fresh.post("/api/auth/login", json={"username": "admin", "password": "password123"})
        assert old.status_code == 401
        new = await fresh.post("/api/auth/login", json={"username": "admin", "password": "newpassword123"})
        assert new.status_code == 200


async def test_profile_update_changes_name_and_email(client, admin):
    created = await client.post(
        "/api/users",
        json={"username": "other@lab.org", "password": "password123"},
        headers=admin["headers"],
    )
    assert created.status_code == 200, created.text

    updated = await client.patch(
        "/api/auth/me",
        json={"display_name": "Jane Doe", "email": "Jane.Doe@Lab.org"},
        headers=admin["headers"],
    )
    assert updated.status_code == 200, updated.text
    user = updated.json()["user"]
    assert user["display_name"] == "Jane Doe"
    assert user["username"] == "jane.doe@lab.org"

    duplicate = await client.patch(
        "/api/auth/me",
        json={"email": "other@lab.org"},
        headers=admin["headers"],
    )
    assert duplicate.status_code == 409

    invalid = await client.patch(
        "/api/auth/me",
        json={"email": "not-an-email"},
        headers=admin["headers"],
    )
    assert invalid.status_code == 422

    signed_in = await client.post("/api/auth/login", json={"username": "jane.doe@lab.org", "password": "password123"})
    assert signed_in.status_code == 200


async def test_session_mutations_require_csrf(client, admin):
    response = await client.post("/api/libraries", json={"name": "No CSRF"})
    assert response.status_code == 403
    assert "CSRF" in response.text


async def test_invite_registration_flow(client, admin):
    # Invite mode is the default and requires a code.
    missing = await client.post(
        "/api/auth/register",
        json={"username": "student", "password": "password123"},
    )
    assert missing.status_code == 400

    created = await client.post(
        "/api/admin/invites",
        json={"note": "student", "max_uses": 1},
        headers=admin["headers"],
    )
    assert created.status_code == 200
    code = created.json()["invite"]["code"]

    wrong = await client.post(
        "/api/auth/register",
        json={"username": "student", "password": "password123", "invite_code": "SGDS-0000-0000"},
    )
    assert wrong.status_code == 403

    registered = await client.post(
        "/api/auth/register",
        json={"username": "student", "password": "password123", "invite_code": code.lower()},
    )
    assert registered.status_code == 200, registered.text
    assert registered.json()["user"]["role"] == "user"

    exhausted = await client.post(
        "/api/auth/register",
        json={"username": "student2", "password": "password123", "invite_code": code},
    )
    assert exhausted.status_code == 403


async def test_registration_modes(client, admin, library):
    closed = await client.patch(
        "/api/admin/settings",
        json={"registration_mode": "closed"},
        headers=admin["headers"],
    )
    assert closed.status_code == 200
    refused = await client.post("/api/auth/register", json={"username": "nobody", "password": "password123"})
    assert refused.status_code == 403

    await client.patch(
        "/api/admin/settings",
        json={"registration_mode": "open"},
        headers=admin["headers"],
    )
    opened = await client.post("/api/auth/register", json={"username": "openuser", "password": "password123"})
    assert opened.status_code == 200


async def test_invite_can_join_a_library(client, admin, library):
    created = await client.post(
        "/api/admin/invites",
        json={"library_id": library["id"], "library_role": "viewer"},
        headers=admin["headers"],
    )
    code = created.json()["invite"]["code"]
    response = await client.post(
        "/api/auth/register",
        json={"username": "viewer", "password": "password123", "invite_code": code},
    )
    assert response.status_code == 200
    assert response.json()["library"]["id"] == library["id"]

    other = httpx.AsyncClient(transport=client._transport, base_url="http://test")
    async with other:
        session = await login(other, "viewer")
        libraries = await other.get("/api/libraries")
        assert [item["id"] for item in libraries.json()["libraries"]] == [library["id"]]
        role = libraries.json()["libraries"][0]["role"]
        assert role == "viewer"

        forbidden = await other.post(
            f"/api/libraries/{library['id']}/folders",
            json={"name": "Nope"},
            headers=session["headers"],
        )
        assert forbidden.status_code == 403
