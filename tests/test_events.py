import httpx


async def test_event_history_is_scoped_and_cursorable(client, admin, library):
    first = await client.get("/api/events", headers=admin["headers"])
    assert first.status_code == 200
    initial = first.json()["last_id"]
    assert initial >= 1

    await client.post(
        f"/api/libraries/{library['id']}/folders",
        json={"name": "Events"},
        headers=admin["headers"],
    )
    page = await client.get(f"/api/events?since={initial}&library_id={library['id']}", headers=admin["headers"])
    assert page.status_code == 200
    types = [event["type"] for event in page.json()["events"]]
    assert "folder.created" in types
    assert page.json()["last_id"] > initial

    anonymous = httpx.AsyncClient(transport=client._transport, base_url="http://test")
    async with anonymous:
        missing = await anonymous.get("/api/events/stream")
        assert missing.status_code == 401
