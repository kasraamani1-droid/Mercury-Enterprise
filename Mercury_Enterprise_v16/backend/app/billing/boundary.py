"""CP8E — Commercial Billing / Payments / Financial Data security boundary.

Provider-independent billing accounts, subscriptions (plan/SKU), customer invoices,
payment methods, PSP charges, tax ledgers, and billing admin surfaces are NOT
implemented in this codebase (design-only in ``docs/aviopec``).

Critical naming collisions — these are NOT commercial billing products:

- ``/api/v1/logistics/purchase-orders/{id}/invoices`` — logistics **vendor** invoices
  on purchase orders (supply chain). Tenant-scoped via logistics ``resolve_org_id``.
- ``/api/v1/event-fabric/subscriptions`` — Event Fabric delivery subscriptions,
  not plan/SKU billing subscriptions.
- Marketplace ``payment_status="not_configured"`` / empty ``invoice_ref`` —
  architectural stubs only; no live PSP or checkout.

This module makes the commercial billing product boundary explicit and provides a
single fail-closed helper if future code paths attempt commercial billing before it
exists. It does not register HTTP routes and does not alter logistics, marketplace,
event-fabric, publications, or network authorization.
"""

from __future__ import annotations

from fastapi import HTTPException, status

# Explicit product-boundary flag — commercial billing/payments are absent by design.
COMMERCIAL_BILLING_IMPLEMENTED = False

# Marketplace order stub — never treat as a live payment state machine.
MARKETPLACE_PAYMENT_STATUS_STUB = "not_configured"

# Non-billing surfaces that must never be confused with commercial billing.
LOGISTICS_VENDOR_INVOICE_API_MARKER = "/api/v1/logistics/purchase-orders"
EVENT_FABRIC_SUBSCRIPTION_API_PREFIX = "/api/v1/event-fabric/subscriptions"

# Probe paths that must remain unavailable until a future authorized billing product.
COMMERCIAL_BILLING_PROBE_PREFIXES: tuple[str, ...] = (
    "/api/v1/billing",
    "/api/v1/payments",
    "/api/v1/invoices",
    "/api/v1/subscriptions",
    "/api/v1/transactions",
    "/api/v1/payment-methods",
    "/api/v1/checkout",
    "/api/v1/stripe",
    "/api/v1/tax",
    "/api/v1/financial",
)


def assert_commercial_billing_unavailable(*, detail: str | None = None) -> None:
    """Fail closed for any code path that attempts commercial billing/payments use."""
    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=detail or "Commercial billing is not available",
    )


def assert_payment_processing_unavailable(*, detail: str | None = None) -> None:
    """Fail closed for live PSP / checkout / charge attempts before billing exists."""
    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=detail or "Payment processing is not available",
    )


def is_logistics_vendor_invoice_api(path: str) -> bool:
    """True when path is logistics PO vendor-invoice surface (not commercial billing)."""
    normalized = (path or "").split("?", 1)[0].rstrip("/") or "/"
    marker = LOGISTICS_VENDOR_INVOICE_API_MARKER.rstrip("/")
    if not (normalized == marker or normalized.startswith(marker + "/")):
        return False
    return "/invoices" in normalized


def is_event_fabric_subscription_api(path: str) -> bool:
    """True when path is Event Fabric subscriptions (not plan/SKU billing)."""
    normalized = (path or "").split("?", 1)[0].rstrip("/") or "/"
    prefix = EVENT_FABRIC_SUBSCRIPTION_API_PREFIX.rstrip("/")
    return normalized == prefix or normalized.startswith(prefix + "/")


def is_marketplace_payment_stub(payment_status: str | None) -> bool:
    """True when marketplace payment_status is the non-live architectural stub."""
    return (payment_status or "").strip().lower() == MARKETPLACE_PAYMENT_STATUS_STUB
