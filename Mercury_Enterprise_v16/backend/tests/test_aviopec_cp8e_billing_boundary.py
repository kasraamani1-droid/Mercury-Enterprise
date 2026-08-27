"""Checkpoint 8E — Billing / Payments / Financial Data security boundary.

Commercial billing, PSP checkout, plan subscriptions, customer invoices, and tax
ledgers are not implemented. Naming collisions (logistics vendor invoices, Event
Fabric subscriptions, marketplace payment stubs) must not be treated as a billing
product. CP8E establishes fail-closed boundaries without inventing billing APIs.
"""

from __future__ import annotations

import uuid

from app.billing.boundary import (
    COMMERCIAL_BILLING_IMPLEMENTED,
    COMMERCIAL_BILLING_PROBE_PREFIXES,
    EVENT_FABRIC_SUBSCRIPTION_API_PREFIX,
    LOGISTICS_VENDOR_INVOICE_API_MARKER,
    MARKETPLACE_PAYMENT_STATUS_STUB,
    assert_commercial_billing_unavailable,
    assert_payment_processing_unavailable,
    is_event_fabric_subscription_api,
    is_logistics_vendor_invoice_api,
    is_marketplace_payment_stub,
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


def test_cp8e_commercial_billing_not_implemented_flag() -> None:
    assert COMMERCIAL_BILLING_IMPLEMENTED is False
    assert MARKETPLACE_PAYMENT_STATUS_STUB == "not_configured"
    try:
        assert_commercial_billing_unavailable()
        raise AssertionError("expected fail-closed HTTPException")
    except HTTPException as exc:
        assert exc.status_code == 404
        assert "not available" in str(exc.detail).lower()
    try:
        assert_payment_processing_unavailable()
        raise AssertionError("expected fail-closed HTTPException")
    except HTTPException as exc:
        assert exc.status_code == 404
        assert "not available" in str(exc.detail).lower()


def test_cp8e_naming_collisions_are_not_commercial_billing() -> None:
    assert is_logistics_vendor_invoice_api(
        f"{LOGISTICS_VENDOR_INVOICE_API_MARKER}/po-1/invoices"
    )
    assert is_logistics_vendor_invoice_api(
        "/api/v1/logistics/purchase-orders/po-abc/invoices"
    )
    assert not is_logistics_vendor_invoice_api("/api/v1/invoices")
    assert not is_logistics_vendor_invoice_api("/api/v1/billing")
    assert not is_logistics_vendor_invoice_api("/api/v1/logistics/purchase-orders")

    assert is_event_fabric_subscription_api(EVENT_FABRIC_SUBSCRIPTION_API_PREFIX)
    assert is_event_fabric_subscription_api("/api/v1/event-fabric/subscriptions/sub-1")
    assert not is_event_fabric_subscription_api("/api/v1/subscriptions")
    assert not is_event_fabric_subscription_api("/api/v1/billing/subscriptions")

    assert is_marketplace_payment_stub("not_configured")
    assert is_marketplace_payment_stub("NOT_CONFIGURED")
    assert not is_marketplace_payment_stub("paid")
    assert not is_marketplace_payment_stub("pending")


def test_cp8e_commercial_billing_probe_paths_unavailable() -> None:
    _login("operator")
    for path in COMMERCIAL_BILLING_PROBE_PREFIXES:
        _denied(client.get(path), allow={404, 405})
        _denied(
            client.post(
                path,
                json={"organization_id": WEST_ORG, "amount": 100, "currency": "USD"},
            ),
            allow={404, 405},
        )


def test_cp8e_no_anonymous_commercial_billing() -> None:
    client.cookies.clear()
    for path in COMMERCIAL_BILLING_PROBE_PREFIXES:
        _denied(client.get(path), allow={401, 403, 404})


def test_cp8e_forged_organization_id_on_commercial_probes_fails_closed() -> None:
    _login("operator")
    for path in ("/api/v1/billing", "/api/v1/invoices", "/api/v1/payments", "/api/v1/subscriptions"):
        _denied(
            client.get(path, params={"organization_id": WEST_ORG}),
            allow={404, 405},
        )
        _denied(
            client.post(
                path,
                json={"organization_id": WEST_ORG, "workspace_id": WEST_SITE},
            ),
            allow={404, 405},
        )


def test_cp8e_forged_workspace_id_on_commercial_probes_fails_closed() -> None:
    _login("operator")
    _denied(
        client.get("/api/v1/billing", params={"workspace_id": WEST_SITE, "site_id": WEST_SITE}),
        allow={404, 405},
    )
    _denied(
        client.post(
            "/api/v1/checkout",
            json={"workspace_id": WEST_SITE, "organization_id": EAST_ORG},
        ),
        allow={404, 405},
    )


def test_cp8e_get_by_id_cannot_open_commercial_billing() -> None:
    _login("operator")
    forged = f"inv-{uuid.uuid4().hex}"
    for path in (
        f"/api/v1/invoices/{forged}",
        f"/api/v1/billing/accounts/{forged}",
        f"/api/v1/payments/{forged}",
        f"/api/v1/transactions/{forged}",
        f"/api/v1/subscriptions/{forged}",
    ):
        _denied(client.get(path), allow={404, 405})


def test_cp8e_admin_does_not_gain_commercial_billing_by_role() -> None:
    _login("admin")
    _switch(EAST_ORG, EAST_SITE)
    _denied(client.get("/api/v1/billing"), allow={404, 405})
    _denied(
        client.get("/api/v1/invoices", params={"organization_id": WEST_ORG}),
        allow={404, 405},
    )
    _denied(
        client.post(
            "/api/v1/payments",
            json={"organization_id": WEST_ORG, "amount": 1},
        ),
        allow={404, 405},
    )


def test_cp8e_marketplace_orders_remain_payment_stub_same_org() -> None:
    """Same-org marketplace order access succeeds; payment stays architectural stub."""
    _login("operator")
    products = client.get("/api/v1/marketplace/products")
    assert products.status_code == 200, products.text
    published = [p for p in products.json() if p.get("status") == "published"]
    assert published, "expected seeded marketplace products"
    product_id = published[0]["id"]
    created = client.post(
        "/api/v1/marketplace/orders",
        json={"product_id": product_id, "qty": 1, "notes": "cp8e stub check"},
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["organization_id"] == EAST_ORG
    assert body["payment_status"] == MARKETPLACE_PAYMENT_STATUS_STUB
    assert is_marketplace_payment_stub(body["payment_status"])
    assert body.get("invoice_ref", "") in ("", None)
    fetched = client.get(f"/api/v1/marketplace/orders/{body['id']}")
    assert fetched.status_code == 200, fetched.text
    assert fetched.json()["payment_status"] == MARKETPLACE_PAYMENT_STATUS_STUB


def test_cp8e_marketplace_order_cross_org_fails_closed() -> None:
    _login("admin")
    switched = _switch(WEST_ORG, WEST_SITE)
    assert switched.status_code == 200, switched.text
    products = client.get("/api/v1/marketplace/products")
    assert products.status_code == 200, products.text
    published = [p for p in products.json() if p.get("status") == "published"]
    assert published
    created = client.post(
        "/api/v1/marketplace/orders",
        json={
            "product_id": published[0]["id"],
            "qty": 1,
            "organization_id": WEST_ORG,
            "notes": "cp8e west order",
        },
    )
    assert created.status_code == 201, created.text
    west_order_id = created.json()["id"]
    assert created.json()["payment_status"] == MARKETPLACE_PAYMENT_STATUS_STUB

    _login("operator")
    east = _switch(EAST_ORG, EAST_SITE)
    assert east.status_code == 200, east.text
    _denied(client.get(f"/api/v1/marketplace/orders/{west_order_id}"), allow={404})
    _denied(
        client.get("/api/v1/marketplace/orders", params={"organization_id": WEST_ORG}),
        allow={403},
    )


def test_cp8e_logistics_vendor_invoices_remain_tenant_scoped() -> None:
    """Logistics PO vendor invoices are not commercial billing; stay org-bound."""
    _login("operator")
    east_pos = client.get("/api/v1/logistics/purchase-orders")
    assert east_pos.status_code == 200, east_pos.text
    east_rows = east_pos.json()
    assert east_rows, "expected east purchase orders"
    east_po_id = east_rows[0]["id"]
    listed = client.get(f"/api/v1/logistics/purchase-orders/{east_po_id}/invoices")
    assert listed.status_code == 200, listed.text
    assert isinstance(listed.json(), list)
    # Client-supplied foreign org on logistics list fails closed (require_requested_org).
    _denied(
        client.get("/api/v1/logistics/purchase-orders", params={"organization_id": WEST_ORG}),
        allow={403},
    )
    # Unknown / foreign PO id cannot be read from another tenant session.
    _denied(
        client.get(f"/api/v1/logistics/purchase-orders/{uuid.uuid4()}"),
        allow={404},
    )
    # Unknown PO invoice list must not leak foreign tenant rows.
    unknown_inv = client.get(f"/api/v1/logistics/purchase-orders/{uuid.uuid4()}/invoices")
    assert unknown_inv.status_code in {200, 404}, unknown_inv.text
    if unknown_inv.status_code == 200:
        assert unknown_inv.json() == []
    # Commercial top-level invoices remain unavailable.
    _denied(client.get("/api/v1/invoices"), allow={404, 405})


def test_cp8e_event_fabric_subscriptions_are_not_billing() -> None:
    _login("operator")
    subs = client.get("/api/v1/event-fabric/subscriptions")
    assert subs.status_code == 200, subs.text
    assert isinstance(subs.json(), list)
    _denied(
        client.get("/api/v1/event-fabric/subscriptions", params={"organization_id": WEST_ORG}),
        allow={403},
    )
    # Commercial /subscriptions (plan billing) remains unavailable.
    _denied(client.get("/api/v1/subscriptions"), allow={404, 405})


def test_cp8e_blank_workspace_fails_closed_for_adjacent_surfaces() -> None:
    _login("operator")
    sid = client.cookies.get(settings.session_cookie_name)
    assert sid
    record = session_store.get(sid)
    assert record is not None
    record["organization_id"] = ""
    record["site_id"] = ""
    session_store.save(sid, record)
    _denied(client.get("/api/v1/marketplace/orders"), allow={400, 403})
    _denied(client.get("/api/v1/event-fabric/subscriptions"), allow={400, 403})


def test_cp8e_no_billing_wildcard_permissions() -> None:
    for role in (Role.ADMINISTRATOR, Role.OPERATOR, Role.VIEWER):
        perms = PERMISSIONS_BY_ROLE.get(role, set())
        assert "*" not in perms
        assert not any(str(p).startswith("billing.") for p in perms)
        assert not any(str(p).startswith("payment.") for p in perms)
        assert not any(str(p).startswith("invoice.") for p in perms)
        assert not any(str(p).startswith("finance.") for p in perms)
    assert not has_permissions("Operator", ("billing.manage", "billing.admin"))
    assert not has_permissions("Administrator", ("billing.manage", "payment.charge"))


def test_cp8e_cp8a_marketplace_isolation_still_holds() -> None:
    _login("admin")
    _switch(WEST_ORG, WEST_SITE)
    sellers = client.get("/api/v1/marketplace/sellers").json()
    west_seller = sellers[0]["id"]
    _login("operator")
    _switch(EAST_ORG, EAST_SITE)
    _denied(client.get(f"/api/v1/marketplace/sellers/{west_seller}"), allow={404})


def test_cp8e_cp8b_publication_isolation_still_holds() -> None:
    _login("operator")
    _denied(client.get("/api/v1/publications", params={"organization_id": WEST_ORG}), allow={403})


def test_cp8e_cp8c_jobs_boundary_still_holds() -> None:
    _login("operator")
    _denied(client.get("/api/v1/jobs"), allow={404, 405})
    _denied(
        client.get("/api/v1/marketplace/products", params={"category": "jobs", "organization_id": WEST_ORG}),
        allow={403},
    )


def test_cp8e_cp8d_advertising_boundary_still_holds() -> None:
    from app.advertising.boundary import (
        COMMERCIAL_ADVERTISING_IMPLEMENTED,
        assert_commercial_advertising_unavailable,
    )

    assert COMMERCIAL_ADVERTISING_IMPLEMENTED is False
    try:
        assert_commercial_advertising_unavailable()
        raise AssertionError("expected fail-closed HTTPException")
    except HTTPException as exc:
        assert exc.status_code == 404
    _login("operator")
    _denied(client.get("/api/v1/advertising"), allow={404, 405})
    _denied(client.get("/api/v1/sponsored"), allow={404, 405})
