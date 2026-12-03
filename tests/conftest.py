import httpx
import pytest
import pytest_asyncio

from spice_gui_document_server.config import Settings
from spice_gui_document_server.main import create_app


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'test.db'}",
        storage_dir=tmp_path / "storage",
        frontend_dir=tmp_path / "frontend",
        secure_cookies=False,
        cors_origins="",
    )


@pytest_asyncio.fixture
async def app(settings):
    application = create_app(settings)
    async with application.router.lifespan_context(application):
        yield application


@pytest_asyncio.fixture
async def client(app):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        yield http


@pytest_asyncio.fixture
async def admin(client):
    response = await client.post(
        "/api/auth/setup",
        json={
            "username": "admin",
            "password": "password123",
            "display_name": "Lab Admin",
            "lab_name": "Test Lab",
        },
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    return {
        "user": payload["user"],
        "csrf": payload["csrf"],
        "headers": {"x-sgds-csrf": payload["csrf"]},
    }


@pytest_asyncio.fixture
async def library(client, admin):
    response = await client.post(
        "/api/libraries",
        json={"name": "Lab Notebook", "description": "Shared lab files"},
        headers=admin["headers"],
    )
    assert response.status_code == 200, response.text
    return response.json()["library"]


@pytest_asyncio.fixture
async def api_token(client, admin):
    response = await client.post(
        "/api/tokens",
        json={"name": "GUI", "scopes": []},
        headers=admin["headers"],
    )
    assert response.status_code == 200, response.text
    return response.json()["token"]


@pytest.fixture
def token_headers(api_token):
    return {"authorization": f"Bearer {api_token}"}


async def upload_document(client, headers, library_id, content=b"hello world", name="notes.txt", folder_id=None):
    data = {"note": "uploaded"}
    if folder_id:
        data["folder_id"] = folder_id
    return await client.post(
        f"/api/libraries/{library_id}/documents",
        headers=headers,
        files={"file": (name, content, "text/plain")},
        data=data,
    )


async def login(client, username: str, password: str = "password123"):
    response = await client.post("/api/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200, response.text
    payload = response.json()
    return {"user": payload["user"], "headers": {"x-sgds-csrf": payload["csrf"]}}
