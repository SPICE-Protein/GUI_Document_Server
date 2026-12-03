import httpx
from conftest import login, upload_document


async def _upload(client, token_headers, library_id, **kwargs):
    response = await upload_document(client, token_headers, library_id, **kwargs)
    assert response.status_code == 200, response.text
    return response.json()["document"]


async def test_file_content_is_token_only(client, admin, library, token_headers):
    refused = await upload_document(client, admin["headers"], library["id"])
    assert refused.status_code == 403

    document = await _upload(client, token_headers, library["id"])
    assert document["size"] == 11
    assert document["version"] == 1

    as_session = await client.get(f"/api/documents/{document['id']}/content")
    assert as_session.status_code == 403

    as_token = await client.get(f"/api/documents/{document['id']}/content", headers=token_headers)
    assert as_token.status_code == 200
    assert as_token.content == b"hello world"
    assert as_token.headers["etag"] == '"1"'

    cached = await client.get(
        f"/api/documents/{document['id']}/content",
        headers={**token_headers, "if-none-match": '"1"'},
    )
    assert cached.status_code == 304


async def test_lock_replace_versions_and_restore(client, admin, library, token_headers):
    document = await _upload(client, token_headers, library["id"])
    doc_id = document["id"]

    no_lock = await client.put(f"/api/documents/{doc_id}/content", headers=token_headers, content=b"x")
    assert no_lock.status_code == 428

    lock_response = await client.post(f"/api/documents/{doc_id}/lock", json={}, headers=token_headers)
    assert lock_response.status_code == 200, lock_response.text
    lock = lock_response.json()
    lock_headers = {**token_headers, "x-sgds-lock": lock["lock_header"]}

    missing_match = await client.put(f"/api/documents/{doc_id}/content", headers=lock_headers, content=b"changed")
    assert missing_match.status_code == 428

    stale = await client.put(
        f"/api/documents/{doc_id}/content",
        headers={**lock_headers, "if-match": '"9"'},
        content=b"changed",
    )
    assert stale.status_code == 412

    replaced = await client.put(
        f"/api/documents/{doc_id}/content",
        headers={**lock_headers, "if-match": '"1"', "content-type": "text/plain"},
        content=b"changed body",
    )
    assert replaced.status_code == 200, replaced.text
    assert replaced.json()["version"] == 2
    assert replaced.json()["document"]["size"] == len(b"changed body")

    downloaded = await client.get(f"/api/documents/{doc_id}/content", headers=token_headers)
    assert downloaded.content == b"changed body"

    versions = await client.get(f"/api/documents/{doc_id}/versions", headers=token_headers)
    assert [item["version"] for item in versions.json()["versions"]] == [2, 1]

    # Version metadata is metadata: the browser session may read it, bytes stay token-only.
    session_versions = await client.get(f"/api/documents/{doc_id}/versions")
    assert session_versions.status_code == 200
    session_version_bytes = await client.get(f"/api/documents/{doc_id}/versions/1/content")
    assert session_version_bytes.status_code == 403

    restored = await client.post(
        f"/api/documents/{doc_id}/versions/1/restore",
        headers={**lock_headers, "if-match": '"2"'},
    )
    assert restored.status_code == 200, restored.text
    assert restored.json()["version"] == 3
    original = await client.get(f"/api/documents/{doc_id}/content", headers=token_headers)
    assert original.content == b"hello world"

    released = await client.delete(f"/api/documents/{doc_id}/lock", headers=lock_headers)
    assert released.status_code == 200
    after_release = await client.put(
        f"/api/documents/{doc_id}/content",
        headers={**lock_headers, "if-match": '"3"'},
        content=b"late",
    )
    assert after_release.status_code == 423


async def test_second_editor_cannot_take_a_live_lock(client, admin, library, token_headers):
    document = await _upload(client, token_headers, library["id"])
    lock = (await client.post(f"/api/documents/{document['id']}/lock", json={}, headers=token_headers)).json()

    created = await client.post(
        "/api/users",
        json={"username": "editor", "password": "password123", "display_name": "Editor"},
        headers=admin["headers"],
    )
    user_id = created.json()["user"]["id"]
    added = await client.post(
        f"/api/libraries/{library['id']}/members",
        json={"user_id": user_id, "role": "editor"},
        headers=admin["headers"],
    )
    assert added.status_code == 200

    other = httpx.AsyncClient(transport=client._transport, base_url="http://test")
    async with other:
        session = await login(other, "editor")
        token_response = await other.post("/api/tokens", json={"name": "editor"}, headers=session["headers"])
        other_headers = {"authorization": f"Bearer {token_response.json()['token']}"}
        conflict = await other.post(f"/api/documents/{document['id']}/lock", json={}, headers=other_headers)
        assert conflict.status_code == 409

        admin_release = await client.delete(f"/api/admin/locks/{lock['lock']['id']}", headers=admin["headers"])
        assert admin_release.status_code == 200

        acquired = await other.post(f"/api/documents/{document['id']}/lock", json={}, headers=other_headers)
        assert acquired.status_code == 200


async def test_folders_tree_move_and_recursive_delete(client, admin, library, token_headers):
    root = await client.post(
        f"/api/libraries/{library['id']}/folders",
        json={"name": "Experiments"},
        headers=admin["headers"],
    )
    assert root.status_code == 200
    root_id = root.json()["folder"]["id"]
    child = await client.post(
        f"/api/libraries/{library['id']}/folders",
        json={"name": "Week 1", "parent_id": root_id},
        headers=admin["headers"],
    )
    child_id = child.json()["folder"]["id"]

    document = await _upload(client, token_headers, library["id"], folder_id=child_id)
    assert document["folder_id"] == child_id

    tree = await client.get(f"/api/libraries/{library['id']}/tree")
    assert tree.status_code == 200
    root_node = tree.json()["folders"][0]
    assert root_node["id"] == root_id
    assert root_node["children"][0]["id"] == child_id
    assert root_node["children"][0]["documents"][0]["id"] == document["id"]

    refused = await client.delete(f"/api/folders/{root_id}", headers=admin["headers"])
    assert refused.status_code == 409
    removed = await client.delete(f"/api/folders/{root_id}?recursive=true", headers=admin["headers"])
    assert removed.status_code == 200
    assert removed.json()["deleted_folders"] == 2
    assert (await client.get(f"/api/documents/{document['id']}")).status_code == 404

    rename = await client.patch(f"/api/folders/{child_id}", json={"name": "Week 2"}, headers=admin["headers"])
    assert rename.status_code == 404


async def test_metadata_patch_and_delete(client, admin, library, token_headers):
    document = await _upload(client, token_headers, library["id"])
    patched = await client.patch(
        f"/api/documents/{document['id']}",
        json={"name": "renamed.md", "note": "updated note"},
        headers=admin["headers"],
    )
    assert patched.status_code == 200
    assert patched.json()["document"]["name"] == "renamed.md"
    assert patched.json()["document"]["kind"] == "document"

    listing = await client.get(f"/api/libraries/{library['id']}/documents")
    assert listing.json()["total"] == 1

    deleted = await client.delete(f"/api/documents/{document['id']}", headers=admin["headers"])
    assert deleted.status_code == 200
    assert (await client.get(f"/api/documents/{document['id']}")).status_code == 404


async def test_library_detail_reports_all_counters(client, admin, library, token_headers):
    await upload_document(client, token_headers, library["id"], content=b"12345")

    thread = await client.post(
        f"/api/libraries/{library['id']}/threads",
        json={"title": "Counter check", "body_md": "Opening post."},
        headers=admin["headers"],
    )
    await client.post(
        f"/api/threads/{thread.json()['thread']['id']}/posts",
        json={"body_md": "A reply."},
        headers=admin["headers"],
    )

    board = await client.post(
        f"/api/libraries/{library['id']}/boards",
        json={"name": "Counter board"},
        headers=admin["headers"],
    )
    await client.post(
        f"/api/boards/{board.json()['board']['id']}/tasks",
        json={"title": "Counted task"},
        headers=admin["headers"],
    )

    counts = (await client.get(f"/api/libraries/{library['id']}")).json()["library"]["counts"]
    assert counts["documents"] == 1
    assert counts["bytes"] == 5
    assert counts["threads"] == 1
    assert counts["posts"] == 2
    assert counts["boards"] == 1
    assert counts["tasks"] == 1
