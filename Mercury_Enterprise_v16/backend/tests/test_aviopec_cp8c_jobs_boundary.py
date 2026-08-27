"""Checkpoint 8C — Jobs/Recruitment security boundary on existing surfaces only.

There is no dedicated Jobs/Recruitment product module. Live recruitment-adjacent
surfaces are marketplace careers listings and jobs-category products
(offer_mode=job). Network careers_json is write-only metadata on org profiles and
shares NetworkService.resolve_org with partnerships/messaging/events; CP8C does
NOT modify that shared Network gate (scoped out after pre-commit verification).
"""

from __future__ import annotations

import uuid

from app.core.config import settings
from app.security.authorization import PERMISSIONS_BY_ROLE, Role, has_permissions
from app.security.sessions import session_store
from conftest import TEST_AUTH_PASSWORD
from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.main import app
from app.marketplace.models import MarketplaceProduct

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


def _east_seller_id() -> str:
    _login("operator")
    sellers = client.get("/api/v1/marketplace/sellers").json()
    assert sellers
    return sellers[0]["id"]


def _create_west_careers_listing() -> dict:
    _login("admin")
    switched = _switch(WEST_ORG, WEST_SITE)
    assert switched.status_code == 200, switched.text
    code = f"CP8C-W-{uuid.uuid4().hex[:8].upper()}"
    created = client.post(
        "/api/v1/marketplace/listings",
        json={
            "listing_type": "careers",
            "code": code,
            "title": f"West careers {code}",
            "organization_id": WEST_ORG,
            "summary": "CP8C west careers listing",
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["organization_id"] == WEST_ORG
    assert body["listing_type"] == "careers"
    return body


def _create_west_jobs_product() -> dict:
    _login("admin")
    switched = _switch(WEST_ORG, WEST_SITE)
    assert switched.status_code == 200, switched.text
    sellers = client.get("/api/v1/marketplace/sellers").json()
    assert sellers, "west workspace must have sellers after seed/switch"
    seller_id = sellers[0]["id"]
    sku = f"CP8C-JOB-{uuid.uuid4().hex[:8].upper()}"
    created = client.post(
        "/api/v1/marketplace/products",
        json={
            "seller_id": seller_id,
            "category": "jobs",
            "sku": sku,
            "title": f"West AME opening {sku}",
            "offer_mode": "job",
            "organization_id": WEST_ORG,
            "status": "published",
            "availability": "open",
            "documents_json": '[{"kind":"resume","uri":"https://example.invalid/cv.pdf"}]',
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["organization_id"] == WEST_ORG
    assert body["category"] == "jobs"
    return body


def test_cp8c_no_dedicated_jobs_product_router() -> None:
    _login("operator")
    for path in (
        "/api/v1/jobs",
        "/api/v1/jobs/postings",
        "/api/v1/recruitment",
        "/api/v1/applications",
        "/api/v1/candidates",
    ):
        _denied(client.get(path), allow={404, 405})


def test_cp8c_org_a_can_list_own_careers_and_jobs() -> None:
    _login("operator")
    listings = client.get("/api/v1/marketplace/listings", params={"listing_type": "careers"})
    assert listings.status_code == 200, listings.text
    assert any(row["listing_type"] == "careers" for row in listings.json()) or listings.json() == []
    # Seeded careers listing exists for east.
    assert any(row.get("code") == "JOB-TECH-1" for row in listings.json())

    products = client.get("/api/v1/marketplace/products", params={"category": "jobs"})
    assert products.status_code == 200, products.text
    assert any(row["category"] == "jobs" for row in products.json())


def test_cp8c_org_a_cannot_list_org_b_careers_via_query_org() -> None:
    _login("operator")
    _denied(
        client.get(
            "/api/v1/marketplace/listings",
            params={"listing_type": "careers", "organization_id": WEST_ORG},
        ),
        allow={403},
    )
    _denied(
        client.get(
            "/api/v1/marketplace/products",
            params={"category": "jobs", "organization_id": WEST_ORG},
        ),
        allow={403},
    )
    _denied(
        client.get("/api/v1/marketplace/search", params={"q": "AME", "category": "jobs", "organization_id": WEST_ORG}),
        allow={403},
    )


def test_cp8c_org_a_cannot_get_org_b_jobs_product() -> None:
    west = _create_west_jobs_product()
    _login("operator")
    east = _switch(EAST_ORG, EAST_SITE)
    assert east.status_code == 200, east.text
    _denied(client.get(f"/api/v1/marketplace/products/{west['id']}"), allow={404})
    _denied(
        client.get(
            f"/api/v1/marketplace/products/{west['id']}",
            params={"organization_id": WEST_ORG},
        ),
        allow={403},
    )


def test_cp8c_body_organization_substitution_fails_for_careers_create() -> None:
    _login("operator")
    denied = client.post(
        "/api/v1/marketplace/listings",
        json={
            "listing_type": "careers",
            "code": f"CP8C-X-{uuid.uuid4().hex[:8].upper()}",
            "title": "Should not land in west",
            "organization_id": WEST_ORG,
        },
    )
    _denied(denied, allow={403})


def test_cp8c_body_organization_substitution_fails_for_jobs_product() -> None:
    seller_id = _east_seller_id()
    denied = client.post(
        "/api/v1/marketplace/products",
        json={
            "seller_id": seller_id,
            "category": "jobs",
            "sku": f"CP8C-BAD-{uuid.uuid4().hex[:8].upper()}",
            "title": "Cross tenant job",
            "offer_mode": "job",
            "organization_id": WEST_ORG,
        },
    )
    _denied(denied, allow={403})


def test_cp8c_admin_cannot_bypass_marketplace_jobs_tenant_by_role_name_alone() -> None:
    west = _create_west_jobs_product()
    _login("admin")
    # Admin stays in east after login helpers; force east workspace.
    switched = _switch(EAST_ORG, EAST_SITE)
    assert switched.status_code == 200, switched.text
    _denied(client.get(f"/api/v1/marketplace/products/{west['id']}"), allow={404})
    _denied(
        client.get("/api/v1/marketplace/products", params={"category": "jobs", "organization_id": WEST_ORG}),
        allow={403},
    )


def test_cp8c_unrelated_network_behavior_unchanged() -> None:
    """CP8C must not alter shared Network resolve_org semantics.

    Operator foreign-org denial remains membership-based (pre-CP8C).
    Partnerships / events / messaging remain usable in the active workspace.
    """
    _login("operator")
    # Pre-existing Network tenant check for non-members (unchanged by CP8C).
    assert (
        client.get("/api/v1/network/partnerships", params={"organization_id": WEST_ORG}).status_code
        == 403
    )
    assert (
        client.get("/api/v1/network/events", params={"organization_id": WEST_ORG}).status_code == 403
    )
    assert (
        client.get("/api/v1/network/org-profiles", params={"organization_id": WEST_ORG}).status_code
        == 403
    )

    # Same-org Network surfaces continue to function.
    overview = client.get("/api/v1/network/overview")
    assert overview.status_code == 200, overview.text
    partnerships = client.get("/api/v1/network/partnerships")
    assert partnerships.status_code == 200, partnerships.text
    assert any(p.get("status") == "active" for p in partnerships.json())
    events = client.get("/api/v1/network/events")
    assert events.status_code == 200, events.text
    assert len(events.json()) >= 1

    # Cross-org collaboration via partner_organization_id (not org spoof) still works.
    collab = client.post(
        "/api/v1/network/collaborations",
        json={
            "partner_organization_id": WEST_ORG,
            "collaboration_type": "repair_quotation",
            "title": f"CP8C network regression {uuid.uuid4().hex[:6]}",
            "summary": "Unrelated Network path must remain intact",
        },
    )
    assert collab.status_code == 201, collab.text

    thread = client.post(
        "/api/v1/network/threads",
        json={
            "partner_organization_id": WEST_ORG,
            "scope": "org_to_org",
            "subject": f"CP8C msg regression {uuid.uuid4().hex[:6]}",
        },
    )
    assert thread.status_code == 201, thread.text
    tid = thread.json()["id"]
    msg = client.post(
        "/api/v1/network/messages",
        json={"thread_id": tid, "body": "CP8C unrelated Network messaging intact"},
    )
    assert msg.status_code == 201, msg.text


def test_cp8c_operator_cannot_bypass_tenant_ownership() -> None:
    assert not has_permissions("Operator", ("admin.system",))
    west_listing = _create_west_careers_listing()
    _login("operator")
    _switch(EAST_ORG, EAST_SITE)
    east_listings = client.get("/api/v1/marketplace/listings", params={"listing_type": "careers"}).json()
    assert all(row["id"] != west_listing["id"] for row in east_listings)
    _denied(
        client.get("/api/v1/marketplace/listings", params={"organization_id": WEST_ORG, "listing_type": "careers"}),
        allow={403},
    )


def test_cp8c_no_anonymous_jobs_access() -> None:
    client.cookies.clear()
    _denied(client.get("/api/v1/marketplace/products", params={"category": "jobs"}), allow={401, 403})
    _denied(client.get("/api/v1/marketplace/listings", params={"listing_type": "careers"}), allow={401, 403})
    _denied(client.get("/api/v1/jobs"), allow={401, 403, 404})


def test_cp8c_published_jobs_visibility_does_not_grant_mutation_authority() -> None:
    _login("viewer")
    products = client.get("/api/v1/marketplace/products", params={"category": "jobs"})
    assert products.status_code == 200, products.text
    assert products.json()
    # Viewer cannot create careers listing or jobs product.
    _denied(
        client.post(
            "/api/v1/marketplace/listings",
            json={
                "listing_type": "careers",
                "code": f"CP8C-V-{uuid.uuid4().hex[:8].upper()}",
                "title": "viewer blocked",
            },
        ),
        allow={403},
    )


def test_cp8c_no_application_candidate_enumeration_endpoints() -> None:
    _login("operator")
    for path in (
        "/api/v1/jobs/applications",
        "/api/v1/marketplace/applications",
        "/api/v1/recruitment/candidates",
        f"/api/v1/applications/{uuid.uuid4().hex}",
        f"/api/v1/candidates/{uuid.uuid4().hex}",
    ):
        _denied(client.get(path), allow={404, 405})


def test_cp8c_jobs_product_document_bag_sanitized() -> None:
    seller_id = _east_seller_id()
    sku = f"CP8C-DOC-{uuid.uuid4().hex[:8].upper()}"
    created = client.post(
        "/api/v1/marketplace/products",
        json={
            "seller_id": seller_id,
            "category": "jobs",
            "sku": sku,
            "title": "Doc bag cleared",
            "offer_mode": "job",
            "status": "published",
            "documents_json": '[{"kind":"cv","uri":"s3://secret/resume.pdf"}]',
        },
    )
    assert created.status_code == 201, created.text
    product_id = created.json()["id"]
    # ProductOut does not expose documents_json; verify DB row was sanitized.
    db = SessionLocal()
    try:
        row = db.get(MarketplaceProduct, product_id)
        assert row is not None
        assert row.documents_json == "[]"
        assert row.organization_id == EAST_ORG
    finally:
        db.close()


def test_cp8c_mass_assignment_ownership_fields_server_controlled() -> None:
    seller_id = _east_seller_id()
    sku = f"CP8C-MASS-{uuid.uuid4().hex[:8].upper()}"
    created = client.post(
        "/api/v1/marketplace/products",
        json={
            "seller_id": seller_id,
            "category": "jobs",
            "sku": sku,
            "title": "Mass assign probe",
            "offer_mode": "job",
            "organization_id": EAST_ORG,
            "created_by": "attacker",
            "owner_id": "owner-forged",
            "approved_by": "approver-forged",
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["organization_id"] == EAST_ORG
    assert "created_by" not in body
    assert "owner_id" not in body
    assert "approved_by" not in body


def test_cp8c_same_org_careers_workflow_remains_functional() -> None:
    _login("operator")
    code = f"CP8C-OK-{uuid.uuid4().hex[:8].upper()}"
    created = client.post(
        "/api/v1/marketplace/listings",
        json={
            "listing_type": "careers",
            "code": code,
            "title": f"Same-org careers {code}",
            "summary": "legitimate workflow",
        },
    )
    assert created.status_code == 201, created.text
    assert created.json()["organization_id"] == EAST_ORG
    assert created.json()["status"] == "draft"
    listed = client.get("/api/v1/marketplace/listings", params={"listing_type": "careers"})
    assert listed.status_code == 200
    assert any(row["code"] == code for row in listed.json())


def test_cp8c_administrator_least_privilege_no_wildcard() -> None:
    admin_perms = PERMISSIONS_BY_ROLE[Role.ADMINISTRATOR]
    assert "*" not in admin_perms
    assert "marketplace.manage" in admin_perms or has_permissions("Administrator", ("marketplace.manage", "platform.manage"))


def test_cp8c_blank_workspace_fails_closed_for_jobs() -> None:
    _login("operator")
    sid = client.cookies.get(settings.session_cookie_name)
    assert sid
    record = session_store.get(sid)
    assert record is not None
    record["organization_id"] = ""
    record["site_id"] = ""
    session_store.save(sid, record)
    _denied(
        client.get("/api/v1/marketplace/products", params={"category": "jobs"}),
        allow={400, 403},
    )
    _denied(
        client.post(
            "/api/v1/marketplace/listings",
            json={"listing_type": "careers", "code": "NO-WS", "title": "no workspace"},
        ),
        allow={400, 403},
    )


def test_cp8c_cp8a_marketplace_isolation_still_holds() -> None:
    """Regression anchor: generic marketplace seller IDOR remains closed."""
    _login("admin")
    _switch(WEST_ORG, WEST_SITE)
    sellers = client.get("/api/v1/marketplace/sellers").json()
    west_seller = sellers[0]["id"]
    _login("operator")
    _switch(EAST_ORG, EAST_SITE)
    _denied(client.get(f"/api/v1/marketplace/sellers/{west_seller}"), allow={404})


def test_cp8c_cp8b_publication_isolation_still_holds() -> None:
    _login("operator")
    _denied(
        client.get("/api/v1/publications", params={"organization_id": WEST_ORG}),
        allow={403},
    )
    licensed = client.get("/api/v1/publications/pub-amm-a320-71")
    assert licensed.status_code == 200
    assert licensed.json()["access_classification"] == "licensed"
    revs = client.get("/api/v1/publications/pub-amm-a320-71/revisions")
    assert revs.status_code == 200
    assert all(r.get("storage_uri") == "" for r in revs.json())
