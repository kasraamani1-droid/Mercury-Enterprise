"""AVIOPEC operational integrity contracts — workflow UI, Recents, role APIs."""

from __future__ import annotations

from pathlib import Path

from app.findings.constants import DEMO_AIRCRAFT_ID, DEMO_ORG_ID, DEMO_SITE_ID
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


def test_findings_workflow_ui_is_wired():
    aviopec_js = _read(FRONTEND / "js" / "aviopec.js")
    engine_js = _read(FRONTEND / "js" / "workspace-engine" / "engine.js")
    store_js = _read(FRONTEND / "js" / "workspace-engine" / "store.js")
    ux2_js = _read(FRONTEND / "js" / "ux2" / "index.js")
    assert "confirm: true" in aviopec_js
    assert "Idempotency-Key" in aviopec_js
    assert "Creating…" in aviopec_js
    assert "Assigning…" in aviopec_js
    assert "Signing…" in aviopec_js
    assert "Accepting…" in aviopec_js
    assert "setOpsFindingOpener" in aviopec_js
    assert "setOpsFindingOpener(openFinding)" in aviopec_js
    assert "setOpsFindingOpener" in engine_js
    assert 'type === "opsFinding" && opsFindingOpener' in engine_js
    assert "rememberFindingRecent" in aviopec_js
    assert "isUuidLike" in engine_js
    assert "isUuidLike" in ux2_js
    assert 's.type === "opsFinding" || s.type === "finding"' in ux2_js
    assert "relabelObject" in store_js
    assert "controlled technician sign-off" in aviopec_js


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
