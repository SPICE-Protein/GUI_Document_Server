async def _item(client, admin, library, **overrides):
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
    return await client.post(
        f"/api/libraries/{library['id']}/inventory",
        json=payload,
        headers=admin["headers"],
    )


async def test_inventory_crud_and_counts(client, admin, library):
    created = await _item(client, admin, library)
    assert created.status_code == 200, created.text
    item = created.json()["item"]
    assert item["id"].startswith("inv_")
    assert item["location"] == {"box": "Box A", "position": "A1"}
    assert item["tags"] == ["lims-migrated"]

    listing = await client.get(f"/api/libraries/{library['id']}/inventory")
    assert listing.status_code == 200
    assert listing.json()["total"] == 1
    assert listing.json()["total_quantity"] == 45

    filtered = await client.get(f"/api/libraries/{library['id']}/inventory?kind=plasmid")
    assert filtered.json()["items"] == []

    searched = await client.get(f"/api/libraries/{library['id']}/inventory?q=m13")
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

    detail = await client.get(f"/api/libraries/{library['id']}")
    assert detail.json()["library"]["counts"]["inventory"] == 1

    deleted = await client.delete(f"/api/inventory/{item['id']}", headers=admin["headers"])
    assert deleted.status_code == 200
    gone = await client.get(f"/api/inventory/{item['id']}")
    assert gone.status_code == 404
    listing = await client.get(f"/api/libraries/{library['id']}/inventory")
    assert listing.json()["total"] == 0


async def test_inventory_import_keeps_desktop_ids(client, admin, library):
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
    imported = await client.post(
        f"/api/libraries/{library['id']}/inventory/import",
        json=payload,
        headers=admin["headers"],
    )
    assert imported.status_code == 200, imported.text
    assert imported.json()["count"] == 2
    assert {item["id"] for item in imported.json()["items"]} == {
        "inv_primer_legacy_1",
        "inv_primer_legacy_2",
    }

    again = await client.post(
        f"/api/libraries/{library['id']}/inventory/import",
        json={"items": [{**payload["items"][0], "quantity": 12}]},
        headers=admin["headers"],
    )
    assert again.status_code == 200
    assert again.json()["items"][0]["quantity"] == 12

    listing = await client.get(f"/api/libraries/{library['id']}/inventory")
    assert listing.json()["total"] == 2


async def test_inventory_import_revives_a_deleted_item(client, admin, library):
    payload = {"id": "inv_primer_legacy_3", "kind": "primer", "name": "EGFP_C_term_His", "quantity": 50}
    first = await client.post(
        f"/api/libraries/{library['id']}/inventory/import",
        json={"items": [payload]},
        headers=admin["headers"],
    )
    assert first.status_code == 200
    deleted = await client.delete("/api/inventory/inv_primer_legacy_3", headers=admin["headers"])
    assert deleted.status_code == 200

    revived = await client.post(
        f"/api/libraries/{library['id']}/inventory/import",
        json={"items": [{**payload, "quantity": 7}]},
        headers=admin["headers"],
    )
    assert revived.status_code == 200, revived.text
    assert revived.json()["items"][0]["id"] == "inv_primer_legacy_3"
    assert revived.json()["items"][0]["quantity"] == 7
    listing = await client.get(f"/api/libraries/{library['id']}/inventory")
    assert listing.json()["total"] == 1


async def test_inventory_rejects_bad_values(client, admin, library):
    bad_kind = await _item(client, admin, library, kind="cell line")
    assert bad_kind.status_code == 422

    bad_quantity = await _item(client, admin, library, quantity=-1)
    assert bad_quantity.status_code == 422

    blank_name = await _item(client, admin, library, name="   ")
    assert blank_name.status_code == 422
