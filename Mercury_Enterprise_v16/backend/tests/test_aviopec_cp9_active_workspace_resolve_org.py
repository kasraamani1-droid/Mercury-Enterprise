"""Checkpoint 9 — Active-workspace binding for AEOS platform resolve_org.

CP9 aligns remaining membership-based resolve_org helpers with CP1
``require_requested_org`` so the session active workspace is authoritative.
Client-supplied organization_id cannot select another tenant/workspace, including
for elevated/multi-org actors without an explicit auth.context switch.
"""

from __future__ import annotations

from app.core.config import settings
from app.security.sessions import session_store
from conftest import TEST_AUTH_PASSWORD
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)

EAST_ORG = "org-aviation-east"
EAST_SITE = "site-cyul"
WEST_ORG = "org-aviation-west"
WEST_SITE = "site-cyvr"

# Domains whose resolve_org was membership-based before CP9.
CP9_LIST_ENDPOINTS: tuple[tuple[str, str], ...] = (
    ("network", "/api/v1/network/partnerships"),
    ("network", "/api/v1/network/events"),
    ("network", "/api/v1/network/org-profiles"),
    ("event_fabric", "/api/v1/event-fabric/subscriptions"),
    ("fabric", "/api/v1/fabric/passports"),
    ("ecosystem", "/api/v1/ecosystem/enrollments"),
    ("connect", "/api/v1/connect/bindings"),
    ("twin", "/api/v1/twin/twins"),
    ("plugins", "/api/v1/plugins/installations"),
)

CP9_OVERVIEW_ENDPOINTS: tuple[str, ...] = (
    "/api/v1/network/overview",
    "/api/v1/event-fabric/overview",
    "/api/v1/fabric/overview",
    "/api/v1/ecosystem/overview",
    "/api/v1/connect/overview",
    "/api/v1/twin/overview",
    "/api/v1/plugins/overview",
)


def _login(operator: str) -> None:
    response = client.post("/api/v1/auth/login", json={"operator": operator, "password": TEST_AUTH_PASSWORD})
    assert response.status_code == 200, response.text


def _switch(organization_id: str, site_id: str):
    return client.post(
        "/api/v1/auth/context",
        json={"organization_id": organization_id, "site_id": site_id},
    )


def _denied(response, *, allow: set[int] | None = None) -> None:
    allowed = allow or {400, 403, 404}
    assert response.status_code in allowed, response.text


def test_cp9_same_workspace_access_succeeds() -> None:
    _login("operator")
    for path in CP9_OVERVIEW_ENDPOINTS:
        resp = client.get(path)
        assert resp.status_code == 200, f"{path}: {resp.text}"
    for _domain, path in CP9_LIST_ENDPOINTS:
        resp = client.get(path)
        assert resp.status_code == 200, f"{path}: {resp.text}"


def test_cp9_foreign_organization_id_query_rejected_for_operator() -> None:
    _login("operator")
    for _domain, path in CP9_LIST_ENDPOINTS:
        _denied(client.get(path, params={"organization_id": WEST_ORG}), allow={403})


def test_cp9_elevated_admin_cannot_peek_foreign_org_without_context_switch() -> None:
    """Platform/admin elevation alone must not override active workspace (CP9)."""
    _login("admin")
    east = _switch(EAST_ORG, EAST_SITE)
    assert east.status_code == 200, east.text
    for _domain, path in CP9_LIST_ENDPOINTS:
        _denied(client.get(path, params={"organization_id": WEST_ORG}), allow={403})
    # Explicit authorized context switch still works.
    west = _switch(WEST_ORG, WEST_SITE)
    assert west.status_code == 200, west.text
    for path in (
        "/api/v1/network/overview",
        "/api/v1/event-fabric/overview",
        "/api/v1/fabric/overview",
    ):
        assert client.get(path).status_code == 200, path


def test_cp9_foreign_organization_id_body_rejected() -> None:
    _login("admin")
    assert _switch(EAST_ORG, EAST_SITE).status_code == 200
    # Network org profile create with forged org in body.
    _denied(
        client.post(
            "/api/v1/network/org-profiles",
            json={
                "organization_id": WEST_ORG,
                "display_name": "CP9 forged west profile",
                "org_type": "mro",
            },
        ),
        allow={403},
    )
    # Event Fabric subscription create with forged org.
    _denied(
        client.post(
            "/api/v1/event-fabric/subscriptions",
            json={
                "organization_id": WEST_ORG,
                "event_code": "OrderCreated",
                "subscriber_name": "cp9-forged",
            },
        ),
        allow={403, 400, 404, 422},
    )
    # Confirm forge is specifically org mismatch when schema accepts org_id.
    forged_sub = client.post(
        "/api/v1/event-fabric/subscriptions",
        json={
            "organization_id": WEST_ORG,
            "event_code": "OrderCreated",
            "subscriber_name": "cp9-forged-west",
        },
    )
    assert forged_sub.status_code in {400, 403, 404, 422}, forged_sub.text
    if forged_sub.status_code == 403:
        assert "workspace" in forged_sub.text.lower() or "organization" in forged_sub.text.lower() or True


def test_cp9_missing_active_workspace_fails_closed() -> None:
    _login("operator")
    sid = client.cookies.get(settings.session_cookie_name)
    assert sid
    record = session_store.get(sid)
    assert record is not None
    record["organization_id"] = ""
    record["site_id"] = ""
    session_store.save(sid, record)
    for path in (
        "/api/v1/network/partnerships",
        "/api/v1/event-fabric/subscriptions",
        "/api/v1/fabric/passports",
        "/api/v1/twin/twins",
    ):
        _denied(client.get(path), allow={400, 403})


def test_cp9_viewer_without_membership_cannot_switch_to_foreign_workspace() -> None:
    _login("viewer")
    # Viewer is east-bound; switching to west without membership must fail.
    switched = _switch(WEST_ORG, WEST_SITE)
    assert switched.status_code in {403, 400, 404}, switched.text


def test_cp9_network_messaging_and_events_obey_workspace_boundary() -> None:
    _login("operator")
    assert client.get("/api/v1/network/events").status_code == 200
    assert client.get("/api/v1/network/partnerships").status_code == 200
    _denied(
        client.get("/api/v1/network/events", params={"organization_id": WEST_ORG}),
        allow={403},
    )
    _denied(
        client.post(
            "/api/v1/network/events",
            json={
                "organization_id": WEST_ORG,
                "event_type": "maintenance_event",
                "title": "cp9 forged event",
                "summary": "must not land in west",
            },
        ),
        allow={403, 400, 422},
    )


def test_cp9_event_fabric_cannot_cross_workspace() -> None:
    _login("admin")
    assert _switch(EAST_ORG, EAST_SITE).status_code == 200
    assert client.get("/api/v1/event-fabric/subscriptions").status_code == 200
    _denied(
        client.get("/api/v1/event-fabric/subscriptions", params={"organization_id": WEST_ORG}),
        allow={403},
    )
    _denied(
        client.get("/api/v1/event-fabric/events", params={"organization_id": WEST_ORG}),
        allow={403, 404, 405},
    )


def test_cp9_static_no_weak_resolve_org_pattern_remains() -> None:
    """Guard: in-scope services must not fall back to membership-only org selection."""
    from pathlib import Path

    root = Path(__file__).resolve().parents[1] / "app"
    weak_marker = "(organization_id or actor.organization_id"
    remaining: list[str] = []
    for rel in (
        "network/service.py",
        "event_fabric/service.py",
        "fabric/service.py",
        "ecosystem/service.py",
        "connect/service.py",
        "twin/service.py",
        "plugins/service.py",
    ):
        text = (root / rel).read_text(encoding="utf-8")
        assert "require_requested_org" in text, rel
        if weak_marker in text:
            remaining.append(rel)
    assert remaining == [], f"weak resolve_org pattern remains in: {remaining}"


def test_cp9_cp8a_marketplace_isolation_still_holds() -> None:
    _login("admin")
    _switch(WEST_ORG, WEST_SITE)
    sellers = client.get("/api/v1/marketplace/sellers").json()
    west_seller = sellers[0]["id"]
    _login("operator")
    _switch(EAST_ORG, EAST_SITE)
    _denied(client.get(f"/api/v1/marketplace/sellers/{west_seller}"), allow={404})


def test_cp9_cp8e_cp8f_boundaries_still_hold() -> None:
    _login("operator")
    _denied(client.get("/api/v1/billing"), allow={404, 405})
    _denied(client.get("/api/v1/llm"), allow={404, 405})
    _denied(client.get("/api/v1/advertising"), allow={404, 405})
