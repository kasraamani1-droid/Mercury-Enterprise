"""AVIOPEC OEM manufacturer workspace — catalog, detail, relationships, isolation."""

from __future__ import annotations

from pathlib import Path

from app.findings.constants import DEMO_AIRCRAFT_ID, DEMO_ORG_ID, DEMO_REGISTRATION, DEMO_SITE_ID
from test_aviopec_hardening import client, login

FRONTEND = Path(__file__).resolve().parents[2] / "frontend"
OEM_API = "/api/v1/oem/manufacturers"


def _login_demo_admin() -> None:
    login("aviopec-admin")
    switched = client.post(
        "/api/v1/auth/context",
        json={"organization_id": DEMO_ORG_ID, "site_id": DEMO_SITE_ID},
    )
    assert switched.status_code == 200, switched.text


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_oem_catalog_loads():
    login("operator")
    response = client.get(OEM_API)
    assert response.status_code == 200, response.text
    rows = response.json()
    codes = {row["code"] for row in rows}
    names = {row["name"] for row in rows}
    assert {
        "atr",
        "airbus",
        "boeing",
        "bombardier",
        "collins",
        "embraer",
        "ge_aerospace",
        "garmin",
        "honeywell",
        "pratt_whitney",
        "rolls_royce",
        "safran",
        "bell",
        "gulfstream",
    } <= codes
    assert {
        "ATR",
        "Airbus",
        "Boeing",
        "Bombardier",
        "Collins Aerospace",
        "Embraer",
        "GE Aerospace",
        "Garmin",
        "Honeywell",
        "Pratt & Whitney",
        "Rolls-Royce",
        "Safran",
        "Bell",
        "Gulfstream Aerospace",
    } <= names
    assert all(row.get("integration_status") != "CONNECTED" for row in rows)
    bombardier = next(row for row in rows if row["code"] == "bombardier")
    assert bombardier["slug"] == "bombardier"
    assert bombardier["name"] == "Bombardier"
    assert bombardier["category"] == "airframe"
    assert bombardier["supported_domain"] == "airframe"
    assert bombardier["classifications"] == ["aircraft"]
    assert bombardier["manufacturer_type"] == "Aircraft Manufacturer"
    assert bombardier["product_focus"] == "Business Aircraft"
    assert bombardier["integration_status"] == "INTERNAL_REFERENCES"
    names = {item["name"] for item in bombardier.get("products") or []}
    assert "Challenger" in names

    bell = next(row for row in rows if row["code"] == "bell")
    assert bell["slug"] == "bell"
    assert bell["name"] == "Bell"
    assert bell["category"] == "rotorcraft"
    assert bell["supported_domain"] == "rotorcraft"
    assert bell["classifications"] == ["rotorcraft"]
    assert bell["manufacturer_type"] == "Rotorcraft Manufacturer"
    assert bell["product_focus"] == "Helicopters / Rotorcraft"
    assert bell["integration_status"] == "CATALOG_ONLY"
    bell_products = {item["name"] for item in bell.get("products") or []}
    assert "Bell 407" in bell_products
    assert {item["kind"] for item in bell.get("products") or []} == {"rotorcraft"}

    gulfstream = next(row for row in rows if row["code"] == "gulfstream")
    assert gulfstream["slug"] == "gulfstream"
    assert gulfstream["name"] == "Gulfstream Aerospace"
    assert gulfstream["category"] == "airframe"
    assert gulfstream["supported_domain"] == "airframe"
    assert gulfstream["classifications"] == ["aircraft"]
    assert gulfstream["manufacturer_type"] == "Aircraft Manufacturer"
    assert gulfstream["product_focus"] == "Business Aircraft"
    assert gulfstream["integration_status"] == "CATALOG_ONLY"
    gulf_products = {item["name"] for item in gulfstream.get("products") or []}
    assert "G650 / G700" in gulf_products
    assert all(item.get("group") == "Business aircraft" for item in gulfstream.get("products") or [])

    honeywell = next(row for row in rows if row["code"] == "honeywell")
    assert honeywell["category"] == "avionics"
    assert set(honeywell["classifications"]) == {"avionics", "engine", "systems"}
    assert honeywell["manufacturer_type"] == "Aerospace Systems Manufacturer"
    assert honeywell["product_focus"] == "Avionics / Engines / Systems"

    collins = next(row for row in rows if row["code"] == "collins")
    assert collins["category"] == "avionics"
    assert set(collins["classifications"]) == {"avionics", "systems"}
    assert collins["manufacturer_type"] == "Aerospace Systems Manufacturer"
    assert collins["product_focus"] == "Avionics / Systems"


def test_oem_manufacturer_detail_loads():
    login("operator")
    for code, name in (
        ("airbus", "Airbus"),
        ("honeywell", "Honeywell"),
        ("collins", "Collins Aerospace"),
        ("bell", "Bell"),
        ("gulfstream", "Gulfstream Aerospace"),
    ):
        response = client.get(f"{OEM_API}/{code}")
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["code"] == code
        assert body["name"] == name
        assert body["integration_status"] != "CONNECTED"
        assert "description" in body
        assert body["classifications"]
        assert body["manufacturer_type"]


def test_unknown_manufacturer_is_404():
    login("operator")
    response = client.get(f"{OEM_API}/not-a-real-oem-zz")
    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()


def test_bell_and_gulfstream_empty_operational_links():
    login("operator")
    for code in ("bell", "gulfstream"):
        aircraft = client.get(f"{OEM_API}/{code}/aircraft")
        assert aircraft.status_code == 200, aircraft.text
        assert aircraft.json() == []
        findings = client.get(f"{OEM_API}/{code}/findings")
        assert findings.status_code == 200, findings.text
        assert findings.json() == []
        work_items = client.get(f"{OEM_API}/{code}/work-items")
        assert work_items.status_code == 200, work_items.text
        assert work_items.json() == []
        refs = client.get(f"{OEM_API}/{code}/references")
        assert refs.status_code == 200, refs.text
        body = refs.json()
        assert body["publications"] == []
        assert body["operational_citations"] == []
        support = client.get(f"{OEM_API}/{code}/support")
        assert support.status_code == 200, support.text
        assert support.json() == []


def test_oem_search_and_filters():
    login("operator")
    search = client.get(OEM_API, params={"q": "bombardier"})
    assert search.status_code == 200, search.text
    codes = {row["code"] for row in search.json()}
    assert codes == {"bombardier"}

    product_search = client.get(OEM_API, params={"q": "Pro Line Fusion"})
    assert product_search.status_code == 200, product_search.text
    assert "collins" in {row["code"] for row in product_search.json()}

    bell_search = client.get(OEM_API, params={"q": "bell"})
    assert {row["code"] for row in bell_search.json()} == {"bell"}
    rotor_search = client.get(OEM_API, params={"q": "rotorcraft"})
    assert "bell" in {row["code"] for row in rotor_search.json()}
    helicopter_search = client.get(OEM_API, params={"q": "Bell 407"})
    assert {row["code"] for row in helicopter_search.json()} == {"bell"}
    gulf_search = client.get(OEM_API, params={"q": "gulfstream"})
    assert {row["code"] for row in gulf_search.json()} == {"gulfstream"}
    business_search = client.get(OEM_API, params={"q": "G650"})
    assert "gulfstream" in {row["code"] for row in business_search.json()}

    aircraft = client.get(OEM_API, params={"category": "aircraft"})
    assert aircraft.status_code == 200, aircraft.text
    aircraft_codes = {row["code"] for row in aircraft.json()}
    assert {"bombardier", "airbus", "boeing", "gulfstream", "embraer"} <= aircraft_codes
    assert "bell" not in aircraft_codes
    assert "honeywell" not in aircraft_codes
    assert all("aircraft" in row["classifications"] for row in aircraft.json())

    airframe_alias = client.get(OEM_API, params={"category": "airframe"})
    assert airframe_alias.status_code == 200, airframe_alias.text
    assert {row["code"] for row in airframe_alias.json()} == aircraft_codes

    rotorcraft = client.get(OEM_API, params={"category": "rotorcraft"})
    assert rotorcraft.status_code == 200, rotorcraft.text
    assert {row["code"] for row in rotorcraft.json()} == {"bell"}
    assert all(row["category"] == "rotorcraft" for row in rotorcraft.json())
    assert all(row["classifications"] == ["rotorcraft"] for row in rotorcraft.json())

    engines = client.get(OEM_API, params={"category": "engines"})
    assert engines.status_code == 200, engines.text
    engine_codes = {row["code"] for row in engines.json()}
    assert {"honeywell", "pratt_whitney", "ge_aerospace", "rolls_royce", "safran"} <= engine_codes
    assert "garmin" not in engine_codes
    assert "collins" not in engine_codes

    avionics = client.get(OEM_API, params={"category": "avionics"})
    assert avionics.status_code == 200, avionics.text
    avionics_codes = {row["code"] for row in avionics.json()}
    assert {"honeywell", "collins", "garmin"} <= avionics_codes
    assert "safran" not in avionics_codes

    components = client.get(OEM_API, params={"category": "components"})
    assert components.status_code == 200, components.text
    systems = client.get(OEM_API, params={"category": "systems"})
    assert systems.status_code == 200, systems.text
    systems_codes = {row["code"] for row in systems.json()}
    assert systems_codes == {row["code"] for row in components.json()}
    assert {"honeywell", "collins", "safran", "ge_aerospace"} <= systems_codes
    assert "garmin" not in systems_codes
    assert "bell" not in systems_codes

    catalog_only = client.get(OEM_API, params={"integration_status": "CATALOG_ONLY"})
    assert catalog_only.status_code == 200, catalog_only.text
    assert catalog_only.json()
    assert all(row["integration_status"] == "CATALOG_ONLY" for row in catalog_only.json())


def test_bombardier_related_demo_aircraft():
    _login_demo_admin()
    response = client.get(f"{OEM_API}/bombardier/aircraft")
    assert response.status_code == 200, response.text
    rows = response.json()
    ids = {row["id"] for row in rows}
    registrations = {row["registration"] for row in rows}
    assert DEMO_AIRCRAFT_ID in ids
    assert DEMO_REGISTRATION in registrations


def test_tenant_isolation_related_aircraft():
    login("operator")
    response = client.get(f"{OEM_API}/bombardier/aircraft")
    assert response.status_code == 200, response.text
    ids = {row["id"] for row in response.json()}
    assert DEMO_AIRCRAFT_ID not in ids
    registrations = {row["registration"] for row in response.json()}
    assert DEMO_REGISTRATION not in registrations


def test_tenant_isolation_related_findings():
    _login_demo_admin()
    created = client.post(
        "/api/v1/findings",
        json={
            "aircraft_id": DEMO_AIRCRAFT_ID,
            "title": "OEM workspace isolation probe",
            "description": "Synthetic finding used only to prove OEM related-finding tenant scoping.",
            "ata_chapter": "21",
            "aircraft_zone": "Cabin",
            "source": "LINE",
            "priority": "LOW",
            "severity": "MINOR",
            "operational_impact": "NONE",
            "facility_id": DEMO_SITE_ID,
        },
    )
    assert created.status_code == 201, created.text
    finding_id = created.json()["id"]
    demo_findings = client.get(f"{OEM_API}/bombardier/findings")
    assert demo_findings.status_code == 200, demo_findings.text
    demo_ids = {row["id"] for row in demo_findings.json()}
    assert finding_id in demo_ids

    login("operator")
    other = client.get(f"{OEM_API}/bombardier/findings")
    assert other.status_code == 200, other.text
    other_ids = {row["id"] for row in other.json()}
    assert finding_id not in other_ids
    assert DEMO_AIRCRAFT_ID not in {row["aircraft_id"] for row in other.json()}


def test_oem_manage_permission_and_support_directory():
    login("viewer")
    denied = client.post(
        f"{OEM_API}/honeywell/support",
        json={"support_type": "internal", "contact_label": "Engineering desk"},
    )
    assert denied.status_code == 403, denied.text

    login("operator")
    created = client.post(
        f"{OEM_API}/honeywell/support",
        json={
            "support_type": "internal",
            "contact_label": "Engineering desk",
            "account_ref": "INT-HW-001",
            "notes": "Organization-managed directory row",
            "internal_url": "https://internal.example.invalid/oem/honeywell",
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["contact_label"] == "Engineering desk"
    assert body["internal_url"].startswith("https://")

    listed = client.get(f"{OEM_API}/honeywell/support")
    assert listed.status_code == 200, listed.text
    assert any(row["id"] == body["id"] for row in listed.json())

    bad_url = client.post(
        f"{OEM_API}/honeywell/support",
        json={"support_type": "internal", "internal_url": "javascript:alert(1)"},
    )
    assert bad_url.status_code == 400, bad_url.text


def test_technical_reference_link_permission():
    login("viewer")
    denied = client.post(f"{OEM_API}/airbus/references", json={"publication_id": "pub-does-not-exist"})
    assert denied.status_code == 403, denied.text

    login("operator")
    garmin = client.post(f"{OEM_API}/garmin/references", json={"publication_id": "pub-does-not-exist"})
    assert garmin.status_code in {400, 404}, garmin.text

    pubs = client.get("/api/v1/publications", params={"limit": 20})
    assert pubs.status_code == 200, pubs.text
    payload = pubs.json()
    items = payload if isinstance(payload, list) else payload.get("items") or payload.get("results") or []
    if not items:
        return
    publication_id = items[0]["id"]
    linked = client.post(f"{OEM_API}/airbus/references", json={"publication_id": publication_id})
    assert linked.status_code in {200, 409}, linked.text
    refs = client.get(f"{OEM_API}/airbus/references")
    assert refs.status_code == 200, refs.text
    body = refs.json()
    assert "publications" in body
    assert "operational_citations" in body
    if linked.status_code == 200:
        assert any(row["publication_id"] == publication_id for row in body["publications"])


def test_oem_frontend_routes_and_cards():
    html = _read(FRONTEND / "index.html")
    index_js = _read(FRONTEND / "js" / "ux2" / "index.js")
    oem_js = _read(FRONTEND / "js" / "ux2" / "oem.js")
    workspaces = _read(FRONTEND / "js" / "ux2" / "workspaces.js")
    assert 'id="oemSearch"' in html
    assert 'id="oemDetailPanel"' in html
    assert "parseOemRoute" in index_js
    assert "oem/${" in index_js or "oem/" in index_js
    navigate_fn = index_js.split("export function navigate")[1].split("function ensureContextEmpty")[0]
    assert navigate_fn.index("replaceState") < navigate_fn.index("refreshUxWorkspace")
    assert "refreshUxWorkspace(id, oemRoute" in index_js
    assert 'data-ux2-goto="oem/' in oem_js
    assert "oem/bombardier" in oem_js or "oem/${" in oem_js
    assert 'class="mx-card oem-card"' in oem_js
    assert "Back to Manufacturer Catalog" in oem_js
    assert "No technical resources linked yet." in oem_js
    assert "No aircraft linked." in oem_js
    assert "forcedCode" in oem_js
    assert "rotorcraft" in oem_js
    assert 'label: "All Manufacturers"' in oem_js
    assert 'label: "Aircraft"' in oem_js
    assert 'label: "Rotorcraft"' in oem_js
    assert 'label: "Engines"' in oem_js
    assert 'label: "Avionics"' in oem_js
    assert 'label: "Systems & Components"' in oem_js
    assert "Aircraft Manufacturer" in oem_js
    assert "manufacturer_type" in oem_js
    assert "product_focus" in oem_js
    assert 'label: "Airframe"' not in oem_js
    assert "Overview" in oem_js
    assert "Products / Systems" in oem_js
    assert "Technical Resources" in oem_js
    assert "Active Records" in oem_js
    assert "Integrations" in oem_js
    assert "opsFinding:" in oem_js
    assert "canLinkReferences" in oem_js
    assert "refreshOemWorkspace" in workspaces
    assert "oem: refreshOemWorkspace" in workspaces
    assert "hashchange" in index_js


def test_aviopec_overlay_blocks_technician_oem_manage():
    _login_demo_admin()
    listed = client.get(OEM_API)
    assert listed.status_code == 200, listed.text

    login("aviopec-tech")
    switched = client.post(
        "/api/v1/auth/context",
        json={"organization_id": DEMO_ORG_ID, "site_id": DEMO_SITE_ID},
    )
    assert switched.status_code == 200, switched.text
    readable = client.get(OEM_API)
    assert readable.status_code == 200, readable.text
    denied = client.post(
        f"{OEM_API}/honeywell/support",
        json={"support_type": "internal", "contact_label": "Should be denied"},
    )
    assert denied.status_code == 403, denied.text
    link_denied = client.post(f"{OEM_API}/airbus/references", json={"publication_id": "pub-does-not-exist"})
    assert link_denied.status_code == 403, link_denied.text

    login("aviopec-supervisor")
    switched_sup = client.post(
        "/api/v1/auth/context",
        json={"organization_id": DEMO_ORG_ID, "site_id": DEMO_SITE_ID},
    )
    assert switched_sup.status_code == 200, switched_sup.text
    created = client.post(
        f"{OEM_API}/garmin/support",
        json={"support_type": "internal", "contact_label": "Supervisor directory row"},
    )
    assert created.status_code == 201, created.text
