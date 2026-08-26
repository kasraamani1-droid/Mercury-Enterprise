"""Checkpoint 8A — Marketplace active-workspace tenant isolation + IDOR closure."""

from __future__ import annotations

import uuid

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


def _login(operator: str) -> None:
    response = client.post("/api/v1/auth/login", json={"operator": operator, "password": TEST_AUTH_PASSWORD})
    assert response.status_code == 200, response.text


def _switch(organization_id: str, site_id: str):
    return client.post(
        "/api/v1/auth/context",
        json={"organization_id": organization_id, "site_id": site_id},
    )


def _blank_workspace() -> None:
    sid = client.cookies.get(settings.session_cookie_name)
    assert sid, "missing session cookie"
    record = session_store.get(sid)
    assert record is not None
    record["organization_id"] = ""
    record["site_id"] = ""
    session_store.save(sid, record)


def _denied(response, *, allow: set[int] | None = None) -> None:
    allowed = allow or {400, 403, 404}
    assert response.status_code in allowed, response.text


def _create_west_seller() -> str:
    """Create a west-org seller while authenticated in the west workspace."""
    _login("admin")
    switched = _switch(WEST_ORG, WEST_SITE)
    assert switched.status_code == 200, switched.text
    code = f"CP8A-{uuid.uuid4().hex[:8].upper()}"
    created = client.post(
        "/api/v1/marketplace/sellers",
        json={
            "seller_type": "consultant",
            "legal_name": f"CP8A West Seller {code}",
            "display_name": "CP8A West",
            "organization_id": WEST_ORG,
        },
    )
    assert created.status_code == 201, created.text
    assert created.json()["organization_id"] == WEST_ORG
    return created.json()["id"]


def test_cp8a_foreign_organization_id_list_fails_closed() -> None:
    _login("operator")
    _denied(client.get("/api/v1/marketplace/sellers", params={"organization_id": WEST_ORG}), allow={403})
    _denied(client.get("/api/v1/marketplace/products", params={"organization_id": WEST_ORG}), allow={403})
    _denied(client.get("/api/v1/marketplace/overview", params={"organization_id": WEST_ORG}), allow={403})
    _denied(client.get("/api/v1/marketplace/search", params={"q": "a", "organization_id": WEST_ORG}), allow={403})


def test_cp8a_org_a_cannot_get_org_b_seller_by_id() -> None:
    west_seller_id = _create_west_seller()
    # Back to east workspace as Operator (east-only membership).
    _login("operator")
    east = _switch(EAST_ORG, EAST_SITE)
    assert east.status_code == 200, east.text
    _denied(client.get(f"/api/v1/marketplace/sellers/{west_seller_id}"), allow={404})
    _denied(
        client.get(
            f"/api/v1/marketplace/sellers/{west_seller_id}",
            params={"organization_id": WEST_ORG},
        ),
        allow={403},
    )


def test_cp8a_cannot_post_under_foreign_organization_id() -> None:
    _login("operator")
    denied = client.post(
        "/api/v1/marketplace/sellers",
        json={
            "seller_type": "consultant",
            "legal_name": "Should Not Land In West",
            "organization_id": WEST_ORG,
        },
    )
    _denied(denied, allow={403})


def test_cp8a_admin_without_workspace_switch_cannot_use_foreign_org() -> None:
    """Platform Administrator alone is not a marketplace cross-tenant bypass (CP7/CP8A)."""
    west_seller_id = _create_west_seller()
    _login("admin")
    # Default login workspace is east — do not switch.
    east = _switch(EAST_ORG, EAST_SITE)
    assert east.status_code == 200, east.text
    _denied(client.get("/api/v1/marketplace/sellers", params={"organization_id": WEST_ORG}), allow={403})
    _denied(client.get(f"/api/v1/marketplace/sellers/{west_seller_id}"), allow={404})
    _denied(
        client.post(
            "/api/v1/marketplace/sellers",
            json={
                "seller_type": "oem",
                "legal_name": "Admin Cross Org Bypass",
                "organization_id": WEST_ORG,
            },
        ),
        allow={403},
    )


def test_cp8a_admin_after_explicit_switch_can_operate_in_west() -> None:
    _login("admin")
    assert _switch(WEST_ORG, WEST_SITE).status_code == 200
    listed = client.get("/api/v1/marketplace/sellers", params={"organization_id": WEST_ORG})
    assert listed.status_code == 200, listed.text
    created = client.post(
        "/api/v1/marketplace/sellers",
        json={
            "seller_type": "consultant",
            "legal_name": f"CP8A Switched Admin {uuid.uuid4().hex[:6]}",
            "organization_id": WEST_ORG,
        },
    )
    assert created.status_code == 201, created.text
    assert created.json()["organization_id"] == WEST_ORG
    detail = client.get(f"/api/v1/marketplace/sellers/{created.json()['id']}")
    assert detail.status_code == 200, detail.text


def test_cp8a_same_org_operations_continue() -> None:
    _login("operator")
    overview = client.get("/api/v1/marketplace/overview")
    assert overview.status_code == 200, overview.text
    sellers = client.get("/api/v1/marketplace/sellers")
    assert sellers.status_code == 200, sellers.text
    assert len(sellers.json()) >= 1
    seller_id = sellers.json()[0]["id"]
    assert client.get(f"/api/v1/marketplace/sellers/{seller_id}").status_code == 200
    products = client.get("/api/v1/marketplace/products")
    assert products.status_code == 200, products.text
    product_id = products.json()[0]["id"]
    cart = client.post("/api/v1/marketplace/cart", json={"product_id": product_id, "qty": 1})
    assert cart.status_code == 201, cart.text


def test_cp8a_blank_workspace_fails_closed() -> None:
    _login("operator")
    _blank_workspace()
    _denied(client.get("/api/v1/marketplace/sellers"), allow={400, 403})
    _denied(
        client.post(
            "/api/v1/marketplace/sellers",
            json={"seller_type": "consultant", "legal_name": "No Workspace"},
        ),
        allow={400, 403},
    )


def test_cp8a_foreign_product_and_order_paths_fail_closed() -> None:
    _login("admin")
    assert _switch(WEST_ORG, WEST_SITE).status_code == 200
    # Ensure west has a seller+product for IDOR targets.
    sellers = client.get("/api/v1/marketplace/sellers").json()
    if not sellers:
        created = client.post(
            "/api/v1/marketplace/sellers",
            json={"seller_type": "parts_distributor", "legal_name": "CP8A West Parts"},
        )
        assert created.status_code == 201, created.text
        seller_id = created.json()["id"]
    else:
        seller_id = sellers[0]["id"]
    sku = f"CP8A-{uuid.uuid4().hex[:8].upper()}"
    product = client.post(
        "/api/v1/marketplace/products",
        json={
            "seller_id": seller_id,
            "sku": sku,
            "title": "CP8A West Widget",
            "category": "aircraft_parts",
            "offer_mode": "sale",
            "unit_price": "10.00",
            "organization_id": WEST_ORG,
        },
    )
    assert product.status_code == 201, product.text
    west_product_id = product.json()["id"]

    _login("operator")
    assert _switch(EAST_ORG, EAST_SITE).status_code == 200
    _denied(client.get(f"/api/v1/marketplace/products/{west_product_id}"), allow={404})
    _denied(
        client.post(
            "/api/v1/marketplace/cart",
            json={"product_id": west_product_id, "qty": 1, "organization_id": WEST_ORG},
        ),
        allow={403},
    )
    _denied(
        client.post(
            "/api/v1/marketplace/orders",
            json={"product_id": west_product_id, "organization_id": WEST_ORG},
        ),
        allow={403},
    )


def test_cp8a_delete_method_not_a_cross_tenant_bypass() -> None:
    """Marketplace has no DELETE API; foreign-object DELETE must not mutate."""
    west_seller_id = _create_west_seller()
    _login("operator")
    assert _switch(EAST_ORG, EAST_SITE).status_code == 200
    deleted = client.delete(f"/api/v1/marketplace/sellers/{west_seller_id}")
    assert deleted.status_code in {404, 405, 403}, deleted.text
    # Object still readable after explicit west switch by admin.
    _login("admin")
    assert _switch(WEST_ORG, WEST_SITE).status_code == 200
    assert client.get(f"/api/v1/marketplace/sellers/{west_seller_id}").status_code == 200


def test_cp8a_patch_method_not_a_cross_tenant_bypass() -> None:
    west_seller_id = _create_west_seller()
    _login("operator")
    assert _switch(EAST_ORG, EAST_SITE).status_code == 200
    patched = client.patch(
        f"/api/v1/marketplace/sellers/{west_seller_id}",
        json={"legal_name": "Hijacked", "organization_id": WEST_ORG},
    )
    assert patched.status_code in {404, 405, 403}, patched.text
