"""Checkpoint 8D — Advertising / Sponsored Content security boundary.

Commercial advertising is not implemented. ``/api/v1/planning/ads`` is
Airworthiness Directives (planning), not an advertising product. CP8D establishes
fail-closed boundaries without inventing campaigns, placements, or billing.
"""

from __future__ import annotations

import uuid

from app.advertising.boundary import (
    AIRWORTHINESS_DIRECTIVE_API_PREFIX,
    COMMERCIAL_ADVERTISING_IMPLEMENTED,
    COMMERCIAL_ADVERTISING_PROBE_PREFIXES,
    assert_commercial_advertising_unavailable,
    is_airworthiness_directive_api,
)
from app.core.config import settings
from app.security.authorization import PERMISSIONS_BY_ROLE, Role, has_permissions
from app.security.sessions import session_store
from conftest import TEST_AUTH_PASSWORD
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)

EAST_ORG = "org-aviation-east"
EAST_SITE = "site-cyul"
WEST_ORG = "org-aviation-west"
WEST_SITE = "site-cyvr"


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


def test_cp8d_commercial_advertising_not_implemented_flag() -> None:
    assert COMMERCIAL_ADVERTISING_IMPLEMENTED is False
    try:
        assert_commercial_advertising_unavailable()
        raise AssertionError("expected fail-closed HTTPException")
    except HTTPException as exc:
        assert exc.status_code == 404
        assert "not available" in str(exc.detail).lower()


def test_cp8d_planning_ads_is_airworthiness_not_commercial_advertising() -> None:
    assert is_airworthiness_directive_api(AIRWORTHINESS_DIRECTIVE_API_PREFIX)
    assert is_airworthiness_directive_api("/api/v1/planning/ads/ad-123")
    assert not is_airworthiness_directive_api("/api/v1/advertising")
    assert not is_airworthiness_directive_api("/api/v1/sponsored")


def test_cp8d_commercial_advertising_probe_paths_unavailable() -> None:
    _login("operator")
    for path in COMMERCIAL_ADVERTISING_PROBE_PREFIXES:
        _denied(client.get(path), allow={404, 405})
        _denied(
            client.post(path, json={"organization_id": WEST_ORG, "title": "sponsored"}),
            allow={404, 405},
        )


def test_cp8d_no_anonymous_commercial_advertising() -> None:
    client.cookies.clear()
    for path in COMMERCIAL_ADVERTISING_PROBE_PREFIXES:
        _denied(client.get(path), allow={401, 403, 404})


def test_cp8d_airworthiness_ad_same_tenant_access_still_works() -> None:
    """Planning ADs remain a legitimate same-tenant planning surface."""
    _login("operator")
    listed = client.get("/api/v1/planning/ads")
    assert listed.status_code == 200, listed.text
    assert isinstance(listed.json(), list)
    suffix = uuid.uuid4().hex[:8].upper()
    created = client.post(
        "/api/v1/planning/ads",
        json={
            "ad_number": f"AD-CP8D-{suffix}",
            "authority": "faa",
            "title": f"CP8D AD boundary {suffix}",
            "applicability": "A320",
            "mandatory": True,
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["organization_id"] == EAST_ORG
    assert body["ad_number"] == f"AD-CP8D-{suffix}"
    fetched = client.get(f"/api/v1/planning/ads/{body['id']}")
    assert fetched.status_code == 200, fetched.text
    assert fetched.json()["id"] == body["id"]


def test_cp8d_airworthiness_ad_foreign_org_query_fails_closed() -> None:
    _login("operator")
    _denied(
        client.get("/api/v1/planning/ads", params={"organization_id": WEST_ORG}),
        allow={403},
    )
    _denied(
        client.post(
            "/api/v1/planning/ads",
            json={
                "organization_id": WEST_ORG,
                "ad_number": f"AD-X-{uuid.uuid4().hex[:6].upper()}",
                "authority": "faa",
                "title": "should not land in west",
            },
        ),
        allow={403},
    )


def test_cp8d_airworthiness_ad_cross_tenant_get_fails_closed() -> None:
    _login("admin")
    switched = _switch(WEST_ORG, WEST_SITE)
    assert switched.status_code == 200, switched.text
    suffix = uuid.uuid4().hex[:8].upper()
    created = client.post(
        "/api/v1/planning/ads",
        json={
            "ad_number": f"AD-W-{suffix}",
            "authority": "faa",
            "title": f"West AD {suffix}",
            "organization_id": WEST_ORG,
        },
    )
    assert created.status_code == 201, created.text
    west_id = created.json()["id"]

    _login("operator")
    east = _switch(EAST_ORG, EAST_SITE)
    assert east.status_code == 200, east.text
    _denied(client.get(f"/api/v1/planning/ads/{west_id}"), allow={404})


def test_cp8d_admin_cannot_bypass_ad_tenant_by_role_name_alone() -> None:
    _login("admin")
    switched = _switch(WEST_ORG, WEST_SITE)
    assert switched.status_code == 200, switched.text
    suffix = uuid.uuid4().hex[:8].upper()
    created = client.post(
        "/api/v1/planning/ads",
        json={
            "ad_number": f"AD-ADMIN-{suffix}",
            "authority": "easa",
            "title": f"West AD admin {suffix}",
        },
    )
    assert created.status_code == 201, created.text
    west_id = created.json()["id"]

    east = _switch(EAST_ORG, EAST_SITE)
    assert east.status_code == 200, east.text
    _denied(client.get(f"/api/v1/planning/ads/{west_id}"), allow={404})
    _denied(
        client.get("/api/v1/planning/ads", params={"organization_id": WEST_ORG}),
        allow={403},
    )


def test_cp8d_viewer_cannot_create_airworthiness_ad() -> None:
    _login("viewer")
    assert client.get("/api/v1/planning/ads").status_code == 200
    _denied(
        client.post(
            "/api/v1/planning/ads",
            json={
                "ad_number": f"AD-V-{uuid.uuid4().hex[:6].upper()}",
                "authority": "faa",
                "title": "viewer blocked",
            },
        ),
        allow={403},
    )


def test_cp8d_blank_workspace_fails_closed_for_planning_ads() -> None:
    _login("operator")
    sid = client.cookies.get(settings.session_cookie_name)
    assert sid
    record = session_store.get(sid)
    assert record is not None
    record["organization_id"] = ""
    record["site_id"] = ""
    session_store.save(sid, record)
    _denied(client.get("/api/v1/planning/ads"), allow={400, 403})


def test_cp8d_no_advertising_wildcard_permissions() -> None:
    for role in (Role.ADMINISTRATOR, Role.OPERATOR, Role.VIEWER):
        perms = PERMISSIONS_BY_ROLE.get(role, set())
        assert "*" not in perms
        assert not any(str(p).startswith("advertising.") for p in perms)
        assert not any(str(p).startswith("sponsor.") for p in perms)
    assert not has_permissions("Operator", ("advertising.manage", "advertising.admin"))
    assert not has_permissions("Administrator", ("advertising.manage",))


def test_cp8d_marketplace_has_no_sponsored_category() -> None:
    _login("operator")
    cats = client.get("/api/v1/marketplace/categories")
    assert cats.status_code == 200, cats.text
    codes = {c["code"] for c in cats.json()}
    assert "advertising" not in codes
    assert "sponsored" not in codes
    assert "ads" not in codes


def test_cp8d_cp8a_marketplace_isolation_still_holds() -> None:
    _login("admin")
    _switch(WEST_ORG, WEST_SITE)
    sellers = client.get("/api/v1/marketplace/sellers").json()
    west_seller = sellers[0]["id"]
    _login("operator")
    _switch(EAST_ORG, EAST_SITE)
    _denied(client.get(f"/api/v1/marketplace/sellers/{west_seller}"), allow={404})


def test_cp8d_cp8b_publication_isolation_still_holds() -> None:
    _login("operator")
    _denied(client.get("/api/v1/publications", params={"organization_id": WEST_ORG}), allow={403})
    licensed = client.get("/api/v1/publications/pub-amm-a320-71")
    assert licensed.status_code == 200
    revs = client.get("/api/v1/publications/pub-amm-a320-71/revisions")
    assert revs.status_code == 200
    assert all(r.get("storage_uri") == "" for r in revs.json())


def test_cp8d_cp8c_jobs_boundary_still_holds() -> None:
    _login("operator")
    _denied(
        client.get("/api/v1/marketplace/products", params={"category": "jobs", "organization_id": WEST_ORG}),
        allow={403},
    )
    _denied(client.get("/api/v1/jobs"), allow={404, 405})
