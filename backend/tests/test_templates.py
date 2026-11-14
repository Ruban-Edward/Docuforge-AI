from app.db.default_template import DEFAULT_SECTIONS, DEFAULT_TEMPLATE


def _default_template(client, headers):
    resp = client.get("/api/v1/templates", headers=headers)
    assert resp.status_code == 200, resp.text
    matches = [t for t in resp.json() if t["code"] == DEFAULT_TEMPLATE["code"]]
    assert len(matches) == 1
    return matches[0]


def test_default_template_is_seeded_and_published(client, admin_headers):
    template = _default_template(client, admin_headers)

    versions = client.get(f"/api/v1/templates/{template['id']}/versions", headers=admin_headers).json()
    assert len(versions) == 1
    assert versions[0]["is_published"] is True

    sections = client.get(
        f"/api/v1/templates/{template['id']}/versions/{versions[0]['id']}/sections", headers=admin_headers
    ).json()
    assert [s["section_key"] for s in sections] == [s["section_key"] for s in DEFAULT_SECTIONS]
    assert [s["order_index"] for s in sections] == list(range(len(DEFAULT_SECTIONS)))
    assert all(s["description"] for s in sections)
    required = {s["section_key"] for s in sections if s["is_required"]}
    assert required == {"task_overview", "background", "requirements", "technical_approach", "testing"}


def test_default_template_seed_is_idempotent(client, admin_headers):
    import asyncio

    from app.database import AsyncSessionLocal
    from app.db.seed import seed_default_template

    async def reseed():
        async with AsyncSessionLocal() as db:
            await seed_default_template(db)

    asyncio.run(reseed())
    _default_template(client, admin_headers)  # still exactly one


def test_create_and_reorder_sections(client, admin_headers):
    template = client.post(
        "/api/v1/templates",
        json={"name": "Reorder Check", "code": "REORDER-CHECK"},
        headers=admin_headers,
    ).json()
    version = client.post(
        f"/api/v1/templates/{template['id']}/versions",
        json={"version_number": "0.1"},
        headers=admin_headers,
    ).json()
    base = f"/api/v1/templates/{template['id']}/versions/{version['id']}/sections"

    ids = []
    for key in ("a", "b", "c"):
        resp = client.post(
            base,
            json={"title": key.upper(), "section_key": key, "description": f"Section {key}"},
            headers=admin_headers,
        )
        assert resp.status_code == 200, resp.text
        ids.append(resp.json()["id"])

    new_order = [ids[2], ids[0], ids[1]]
    resp = client.put(f"{base}/reorder", json=new_order, headers=admin_headers)
    assert resp.status_code == 200, resp.text

    listed = client.get(base, headers=admin_headers).json()
    assert [s["id"] for s in listed] == new_order
