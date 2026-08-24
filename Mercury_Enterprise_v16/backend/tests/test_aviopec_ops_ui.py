"""AVIOPEC operational UX contracts — navigation, workflow UI, role APIs."""

from __future__ import annotations

from pathlib import Path

from app.findings.constants import DEMO_AIRCRAFT_ID, DEMO_ORG_ID, DEMO_REGISTRATION, DEMO_SITE_ID
from test_aviopec_hardening import client, login

FRONTEND = Path(__file__).resolve().parents[2] / "frontend"


def _login_demo(operator: str) -> None:
    login(operator)
    switched = client.post(
        "/api/v1/auth/context",
        json={"organization_id": DEMO_ORG_ID, "site_id": DEMO_SITE_ID},
    )
    assert switched.status_code == 200, switched.text


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_aviopec_product_navigation_boundary():
    registry = _read(FRONTEND / "js" / "ux2" / "registry.js")
    html = _read(FRONTEND / "index.html")
    aviopec_js = _read(FRONTEND / "js" / "aviopec.js")
    assert "AVIOPEC_PRODUCT_NAV" in registry
    for label in (
        'label: "Dashboard"',
        'label: "Aircraft"',
        'label: "Findings"',
        'label: "My Work"',
        'label: "Inspection"',
        'label: "Technical Records"',
        'label: "Maintenance"',
        'label: "Manufacturers"',
        'label: "Administration"',
    ):
        assert label in registry
    assert 'perm: ["oem.view", "oem.read"]' in registry
    assert 'label: "Quality"' not in registry.split("AVIOPEC_PRODUCT_NAV", 1)[1]
    assert 'id="aviopecBreadcrumb"' in html
    assert 'id="aviopecFindingFilters"' in html
    assert "<h1>Aircraft</h1>" in html
    assert "<h1>Inspection</h1>" in html
    assert "setAviopecProductNav" in aviopec_js
    assert "aviopec-product" in aviopec_js


def test_findings_workflow_ui_is_wired():
    aviopec_js = _read(FRONTEND / "js" / "aviopec.js")
    workspaces = _read(FRONTEND / "js" / "ux2" / "workspaces.js")
    ops = _read(FRONTEND / "js" / "workspace-engine" / "aviopec-ops.js")
    types = _read(FRONTEND / "js" / "workspace-engine" / "types.js")
    assert "kpiCard(" in aviopec_js
    assert "countValue(value)" in aviopec_js
    assert 'label: "Awaiting Inspection"' in aviopec_js
    assert 'label: "Rejected / Rework"' in aviopec_js
    assert "Assigned to me" in aviopec_js
    assert "No work currently assigned to you." in aviopec_js
    assert "No findings awaiting inspection." in aviopec_js
    assert "controlled technician sign-off" in aviopec_js
    assert "confirm: true" in aviopec_js
    assert "Idempotency-Key" in aviopec_js
    assert "Creating…" in aviopec_js
    assert "Assigning…" in aviopec_js
    assert "Signing…" in aviopec_js
    assert "Accepting…" in aviopec_js
    assert "setOpsFindingOpener" in aviopec_js
    assert "setOpsFindingOpener(openFinding)" in aviopec_js
    engine_js = _read(FRONTEND / "js" / "workspace-engine" / "engine.js")
    assert "setOpsFindingOpener" in engine_js
    assert 'type === "opsFinding" && opsFindingOpener' in engine_js
    assert "cacheUsable" in engine_js
    assert 'status || "") !== "unavailable"' in engine_js
    assert "rememberFindingRecent" in aviopec_js
    assert "isUuidLike" in _read(FRONTEND / "js" / "workspace-engine" / "engine.js")
    assert "isUuidLike" in _read(FRONTEND / "js" / "ux2" / "index.js")
    assert 's.type === "opsFinding" || s.type === "finding"' in _read(FRONTEND / "js" / "ux2" / "index.js")
    assert "relabelObject" in _read(FRONTEND / "js" / "workspace-engine" / "store.js")
    assert "Independent inspection is required" in aviopec_js
    assert "Inspection rejected" in aviopec_js
    assert "Start rework" in aviopec_js
    assert "Reopen finding" in aviopec_js
    assert "Original record" in aviopec_js
    assert "Amendments" in aviopec_js
    assert "View Technical Record" in aviopec_js
    assert "Open Findings" in types
    assert 'id: "createFinding"' in types
    assert "C-GAVP" in aviopec_js or "ac-c-gavp" in aviopec_js
    assert "Open Findings" in ops
    assert "No open findings for this aircraft." in ops
    assert "No technical records available." in ops
    assert "Registration" in workspaces
    assert "Manufacturer" in workspaces
    assert "Open Findings" in workspaces
    assert "aircraft.create" in workspaces
    assert "Awaiting Inspection" in workspaces
    assert "Last activity" in workspaces


def test_dashboard_counts_are_numeric_for_roles():
    for operator, role in (
        ("aviopec-supervisor", "supervisor"),
        ("aviopec-tech", "technician"),
        ("aviopec-inspector", "inspector"),
        ("aviopec-admin", "administrator"),
    ):
        _login_demo(operator)
        me = client.get("/api/v1/ops/me")
        assert me.status_code == 200, me.text
        body = me.json()
        assert body["aviopec_role"] == role
        assert body["organization_id"] == DEMO_ORG_ID
        dash = client.get("/api/v1/ops/dashboard")
        assert dash.status_code == 200, dash.text
        summary = dash.json()["summary"]
        for key in ("open_findings", "awaiting_inspection", "rejected", "closed"):
            assert isinstance(summary[key], int)
            assert summary[key] >= 0


def test_demo_aircraft_cgavp_is_listable():
    _login_demo("aviopec-supervisor")
    rows = client.get("/api/v1/fleet/aircraft", params={"limit": 100})
    assert rows.status_code == 200, rows.text
    payload = rows.json()
    items = payload if isinstance(payload, list) else payload.get("items") or payload.get("results") or []
    aircraft = next(row for row in items if row["id"] == DEMO_AIRCRAFT_ID)
    assert aircraft.get("current_registration") == DEMO_REGISTRATION
    assert aircraft.get("manufacturer")
    assert aircraft.get("model") or aircraft.get("model_id")
    assert aircraft.get("serial_number") or aircraft.get("manufacturer_serial")
    assert aircraft.get("facility_id") == DEMO_SITE_ID or aircraft.get("home_base_site_id") == DEMO_SITE_ID


def test_role_restrictions_remain_authoritative():
    _login_demo("aviopec-tech")
    finding = client.post(
        "/api/v1/findings",
        json={
            "aircraft_id": DEMO_AIRCRAFT_ID,
            "title": "UX contract finding — technician cannot assign",
            "description": "Created to prove assignment is supervisor-only.",
            "ata_chapter": "24",
            "priority": "NORMAL",
            "facility_id": DEMO_SITE_ID,
        },
    )
    assert finding.status_code == 201, finding.text
    finding_id = finding.json()["id"]
    denied = client.post(f"/api/v1/findings/{finding_id}/assign", json={"assigned_user": "aviopec-tech"})
    assert denied.status_code == 403
    _login_demo("aviopec-inspector")
    inspect_denied = client.post(f"/api/v1/findings/{finding_id}/assign", json={"assigned_user": "aviopec-tech"})
    assert inspect_denied.status_code == 403
    _login_demo("aviopec-supervisor")
    assigned = client.post(f"/api/v1/findings/{finding_id}/assign", json={"assigned_user": "aviopec-tech"})
    assert assigned.status_code == 200, assigned.text
