import sqlite3

from conftest import login
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from spice_gui_document_server.database import create_schema

VALID = "0000-0002-1825-0097"
OTHER = "0000-0001-5109-3700"


async def test_profile_links_and_clears_an_orcid(client, admin):
    me = await client.get("/api/auth/me", headers=admin["headers"])
    assert me.json()["user"]["orcid"] is None

    linked = await client.patch(
        "/api/auth/me",
        json={"orcid": f"https://orcid.org/{VALID}"},
        headers=admin["headers"],
    )
    assert linked.status_code == 200, linked.text
    assert linked.json()["user"]["orcid"] == VALID

    again = await client.get("/api/auth/me", headers=admin["headers"])
    assert again.json()["user"]["orcid"] == VALID

    cleared = await client.patch(
        "/api/auth/me",
        json={"orcid": ""},
        headers=admin["headers"],
    )
    assert cleared.status_code == 200
    assert cleared.json()["user"]["orcid"] is None

    relinked = await client.patch(
        "/api/auth/me",
        json={"orcid": VALID},
        headers=admin["headers"],
    )
    assert relinked.status_code == 200
    assert relinked.json()["user"]["orcid"] == VALID


async def test_profile_rejects_an_invalid_orcid(client, admin):
    response = await client.patch(
        "/api/auth/me",
        json={"orcid": "0000-0002-1825-0098"},
        headers=admin["headers"],
    )
    assert response.status_code == 422


async def test_one_orcid_belongs_to_one_account(client, admin):
    created = await client.post(
        "/api/users",
        json={"username": "jane@lab.org", "password": "password123"},
        headers=admin["headers"],
    )
    assert created.status_code == 200, created.text

    first = await client.patch("/api/auth/me", json={"orcid": VALID}, headers=admin["headers"])
    assert first.status_code == 200

    jane = await login(client, "jane@lab.org")
    taken = await client.patch("/api/auth/me", json={"orcid": VALID}, headers=jane["headers"])
    assert taken.status_code == 409

    own = await client.patch("/api/auth/me", json={"orcid": OTHER}, headers=jane["headers"])
    assert own.status_code == 200
    assert own.json()["user"]["orcid"] == OTHER


async def test_schema_upgrade_adds_orcid_to_an_existing_database(tmp_path):
    path = tmp_path / "old.db"
    connection = sqlite3.connect(path)
    connection.execute(
        """
        CREATE TABLE users (
            id VARCHAR(40) PRIMARY KEY,
            username VARCHAR(64) UNIQUE,
            display_name VARCHAR(120),
            password_hash VARCHAR(255),
            role VARCHAR(16),
            disabled BOOLEAN,
            created_at DATETIME,
            updated_at DATETIME,
            last_login_at DATETIME
        )
        """
    )
    connection.execute(
        "INSERT INTO users (id, username, display_name, password_hash, role, disabled) "
        "VALUES ('usr_old', 'old@lab.org', 'Old User', 'x', 'admin', 0)"
    )
    connection.commit()
    connection.close()

    engine = create_async_engine(f"sqlite+aiosqlite:///{path}")
    try:
        await create_schema(engine)
        async with engine.connect() as db:
            columns = (await db.execute(text("PRAGMA table_info(users)"))).all()
            names = {row[1] for row in columns}
            assert "orcid" in names
            row = (await db.execute(text("SELECT username, orcid FROM users"))).one()
            assert row == ("old@lab.org", None)
    finally:
        await engine.dispose()
