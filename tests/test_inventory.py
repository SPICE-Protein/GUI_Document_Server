import sqlite3

from sqlalchemy import text

from spice_gui_document_server.database import create_engine, create_schema


async def _item(client, admin, **overrides):
    payload = {
        "kind": "primer",
        "name": "pUC19_Fwd_Seq",
        "alias": "M13 forward",
        "sequence": "GTAAAACGACGGCCAGT",
        "concentration": 100,
        "concentration_unit": "µM",
        "quantity": 45,
        "quantity_unit": "µL",
        "location": {"box": "Box A", "position": "A1"},
        "status": "available",
        "qc": "untested",
        "tags": ["lims-migrated"],
        **overrides,
    }
    return await client.post("/api/inventory", json=payload, headers=admin["headers"])


async def test_inventory_crud(client, admin):
    created = await _item(client, admin)
    assert created.status_code == 200, created.text
    item = created.json()["item"]
    assert item["id"].startswith("inv_")
    assert item["location"] == {"box": "Box A", "position": "A1"}
    assert item["tags"] == ["lims-migrated"]
    assert "library_id" not in item

    listing = await client.get("/api/inventory")
    assert listing.status_code == 200
    assert listing.json()["total"] == 1
    assert listing.json()["total_quantity"] == 45

    filtered = await client.get("/api/inventory?kind=plasmid")
    assert filtered.json()["items"] == []

    searched = await client.get("/api/inventory?q=m13")
    assert len(searched.json()["items"]) == 1

    updated = await client.patch(
        f"/api/inventory/{item['id']}",
        json={"quantity": 38, "status": "low", "location": {"box": "Box A", "position": "A2"}},
        headers=admin["headers"],
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["item"]["quantity"] == 38
    assert updated.json()["item"]["status"] == "low"
    assert updated.json()["item"]["location"]["position"] == "A2"

    deleted = await client.delete(f"/api/inventory/{item['id']}", headers=admin["headers"])
    assert deleted.status_code == 200
    gone = await client.get(f"/api/inventory/{item['id']}")
    assert gone.status_code == 404
    listing = await client.get("/api/inventory")
    assert listing.json()["total"] == 0


async def test_inventory_is_shared_by_every_account(client, admin):
    created = await _item(client, admin)
    assert created.status_code == 200

    added = await client.post(
        "/api/users",
        json={"username": "jane@lab.org", "password": "password123"},
        headers=admin["headers"],
    )
    assert added.status_code == 200, added.text
    login = await client.post("/api/auth/login", json={"username": "jane@lab.org", "password": "password123"})
    jane = login.json()
    headers = {"x-sgds-csrf": jane["csrf"]}

    listing = await client.get("/api/inventory", headers=headers)
    assert listing.status_code == 200
    assert listing.json()["total"] == 1

    edited = await client.patch(
        f"/api/inventory/{created.json()['item']['id']}",
        json={"quantity": 12},
        headers=headers,
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["item"]["quantity"] == 12


async def test_inventory_import_keeps_desktop_ids(client, admin):
    payload = {
        "items": [
            {
                "id": "inv_primer_legacy_1",
                "kind": "primer",
                "name": "EGFP_C_term_His",
                "quantity": 50,
                "quantity_unit": "µL",
                "tags": ["lims-migrated"],
            },
            {
                "id": "inv_primer_legacy_2",
                "kind": "primer",
                "name": "pUC19_Rev_Seq",
                "concentration": 100,
                "concentration_unit": "µM",
            },
        ]
    }
    imported = await client.post("/api/inventory/import", json=payload, headers=admin["headers"])
    assert imported.status_code == 200, imported.text
    assert imported.json()["count"] == 2
    assert {item["id"] for item in imported.json()["items"]} == {
        "inv_primer_legacy_1",
        "inv_primer_legacy_2",
    }

    again = await client.post(
        "/api/inventory/import",
        json={"items": [{**payload["items"][0], "quantity": 12}]},
        headers=admin["headers"],
    )
    assert again.status_code == 200
    assert again.json()["items"][0]["quantity"] == 12

    listing = await client.get("/api/inventory")
    assert listing.json()["total"] == 2


async def test_inventory_import_revives_a_deleted_item(client, admin):
    payload = {"id": "inv_primer_legacy_3", "kind": "primer", "name": "EGFP_C_term_His", "quantity": 50}
    first = await client.post("/api/inventory/import", json={"items": [payload]}, headers=admin["headers"])
    assert first.status_code == 200
    deleted = await client.delete("/api/inventory/inv_primer_legacy_3", headers=admin["headers"])
    assert deleted.status_code == 200

    revived = await client.post(
        "/api/inventory/import",
        json={"items": [{**payload, "quantity": 7}]},
        headers=admin["headers"],
    )
    assert revived.status_code == 200, revived.text
    assert revived.json()["items"][0]["id"] == "inv_primer_legacy_3"
    assert revived.json()["items"][0]["quantity"] == 7
    listing = await client.get("/api/inventory")
    assert listing.json()["total"] == 1


async def test_inventory_rejects_bad_values(client, admin):
    bad_kind = await _item(client, admin, kind="cell line")
    assert bad_kind.status_code == 422

    bad_quantity = await _item(client, admin, quantity=-1)
    assert bad_quantity.status_code == 422

    blank_name = await _item(client, admin, name="   ")
    assert blank_name.status_code == 422


async def test_schema_upgrade_drops_the_library_scope(tmp_path):
    path = tmp_path / "old.db"
    connection = sqlite3.connect(path)
    connection.execute(
        """
        CREATE TABLE inventory_items (
            id VARCHAR(40) PRIMARY KEY,
            library_id VARCHAR(40) NOT NULL,
            kind VARCHAR(16) NOT NULL,
            name VARCHAR(200) NOT NULL,
            alias VARCHAR(200) NOT NULL,
            description TEXT NOT NULL,
            organism VARCHAR(200) NOT NULL,
            genotype TEXT NOT NULL,
            sequence TEXT NOT NULL,
            concentration FLOAT,
            concentration_unit VARCHAR(24) NOT NULL,
            quantity FLOAT NOT NULL,
            quantity_unit VARCHAR(24) NOT NULL,
            location JSON NOT NULL,
            status VARCHAR(16) NOT NULL,
            qc VARCHAR(16) NOT NULL,
            tags JSON NOT NULL,
            parent_ids JSON NOT NULL,
            project_id VARCHAR(64) NOT NULL,
            doc_id VARCHAR(64) NOT NULL,
            created_by VARCHAR(40) NOT NULL,
            updated_by VARCHAR(40) NOT NULL,
            created_at DATETIME NOT NULL,
            updated_at DATETIME NOT NULL,
            deleted_at DATETIME
        )
        """
    )
    # The production engine turns foreign keys on; the row's author must exist.
    connection.execute("CREATE TABLE users (id VARCHAR(40) PRIMARY KEY)")
    connection.execute("INSERT INTO users (id) VALUES ('usr_1')")
    connection.execute(
        "INSERT INTO inventory_items ("
        "id, library_id, kind, name, alias, description, organism, genotype, sequence, "
        "concentration, concentration_unit, quantity, quantity_unit, location, status, qc, "
        "tags, parent_ids, project_id, doc_id, created_by, updated_by, created_at, updated_at"
        ") VALUES ('inv_old', 'lib_1', 'primer', 'Old primer', '', '', '', '', '', NULL, '', 3, 'vials', "
        "'{}', 'available', 'untested', '[]', '[]', '', '', 'usr_1', 'usr_1', "
        "'2026-01-01 00:00:00', '2026-01-01 00:00:00')"
    )
    connection.commit()
    connection.close()

    engine = create_engine(f"sqlite+aiosqlite:///{path}")
    try:
        await create_schema(engine)
        async with engine.connect() as db:
            columns = (await db.execute(text("PRAGMA table_info(inventory_items)"))).all()
            names = {row[1] for row in columns}
            assert "library_id" not in names
            row = (await db.execute(text("SELECT id, name, quantity FROM inventory_items"))).one()
            assert row == ("inv_old", "Old primer", 3.0)
    finally:
        await engine.dispose()
