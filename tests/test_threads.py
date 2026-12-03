import httpx
from conftest import login, upload_document


async def _member(client, admin, library, username="student", role="editor"):
    created = await client.post(
        "/api/users",
        json={"username": username, "password": "password123", "display_name": username.title()},
        headers=admin["headers"],
    )
    assert created.status_code == 200, created.text
    added = await client.post(
        f"/api/libraries/{library['id']}/members",
        json={"user_id": created.json()["user"]["id"], "role": role},
        headers=admin["headers"],
    )
    assert added.status_code == 200, added.text
    other = httpx.AsyncClient(transport=client._transport, base_url="http://test")
    session = await login(other, username)
    return other, session


async def test_threads_posts_unread_and_lock(client, admin, library, token_headers):
    category = await client.post(
        f"/api/libraries/{library['id']}/thread-categories",
        json={"name": "Protocols"},
        headers=admin["headers"],
    )
    assert category.status_code == 200
    category_id = category.json()["category"]["id"]

    attachment = await upload_document(client, token_headers, library["id"], name="protocol.txt")
    attachment_id = attachment.json()["document"]["id"]

    thread = await client.post(
        f"/api/libraries/{library['id']}/threads",
        json={
            "title": "How do we run the assay?",
            "body_md": "Starting a thread.",
            "category_id": category_id,
            "attachments": [attachment_id],
        },
        headers=admin["headers"],
    )
    assert thread.status_code == 200, thread.text
    thread_id = thread.json()["thread"]["id"]

    detail = await client.get(f"/api/threads/{thread_id}")
    assert detail.status_code == 200
    assert detail.json()["posts"][0]["attachments"][0]["id"] == attachment_id

    other, student = await _member(client, admin, library)
    reply = await other.post(
        f"/api/threads/{thread_id}/posts",
        json={"body_md": "We use the standard protocol."},
        headers=student["headers"],
    )
    assert reply.status_code == 200, reply.text

    listing = await client.get(f"/api/libraries/{library['id']}/threads")
    payload = listing.json()["threads"][0]
    assert payload["post_count"] == 2
    assert payload["unread"] == 1
    assert payload["category_name"] == "Protocols"
    assert payload["last_post_author"] == "Student"

    marked = await client.post(f"/api/threads/{thread_id}/read", headers=admin["headers"])
    assert marked.status_code == 200
    listing = await client.get(f"/api/libraries/{library['id']}/threads")
    assert listing.json()["threads"][0]["unread"] == 0

    locked = await client.patch(
        f"/api/threads/{thread_id}",
        json={"locked": True, "pinned": True, "solved": True},
        headers=admin["headers"],
    )
    assert locked.status_code == 200
    assert locked.json()["thread"]["locked"] is True

    refused = await other.post(
        f"/api/threads/{thread_id}/posts",
        json={"body_md": "too late"},
        headers=student["headers"],
    )
    assert refused.status_code == 403

    edited = await other.patch(
        f"/api/posts/{reply.json()['post']['id']}",
        json={"body_md": "edited reply"},
        headers=student["headers"],
    )
    assert edited.status_code == 200
    assert edited.json()["post"]["body_md"] == "edited reply"
    await other.aclose()


async def test_viewer_can_post_but_not_moderate(client, admin, library):
    other, viewer = await _member(client, admin, library, username="viewer", role="viewer")
    refused = await other.post(
        f"/api/libraries/{library['id']}/thread-categories",
        json={"name": "Nope"},
        headers=viewer["headers"],
    )
    assert refused.status_code == 403

    thread = await other.post(
        f"/api/libraries/{library['id']}/threads",
        json={"title": "Question", "body_md": "Can viewers post?"},
        headers=viewer["headers"],
    )
    assert thread.status_code == 200
    thread_id = thread.json()["thread"]["id"]

    moderate = await other.patch(
        f"/api/threads/{thread_id}",
        json={"pinned": True},
        headers=viewer["headers"],
    )
    assert moderate.status_code == 403
    await other.aclose()


async def test_thread_deletion_hides_it(client, admin, library):
    thread = await client.post(
        f"/api/libraries/{library['id']}/threads",
        json={"title": "Temporary", "body_md": "Delete me"},
        headers=admin["headers"],
    )
    thread_id = thread.json()["thread"]["id"]
    deleted = await client.delete(f"/api/threads/{thread_id}", headers=admin["headers"])
    assert deleted.status_code == 200
    assert (await client.get(f"/api/threads/{thread_id}")).status_code == 404
    listing = await client.get(f"/api/libraries/{library['id']}/threads")
    assert listing.json()["total"] == 0
