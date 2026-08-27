"""CP8D — Commercial Advertising / Sponsored Content security boundary.

Commercial advertising inventory, campaigns, sponsored placements, and paid
promotion ranking are NOT implemented in this codebase (design-only in
``docs/aviopec``).

Critical naming collision:

- ``/api/v1/planning/ads`` is **Airworthiness Directives** (planning/maintenance),
  not commercial advertising. Do not treat that API as an ad inventory surface.

This module makes the product boundary explicit and provides a single fail-closed
helper if future code paths attempt to invoke commercial advertising before it
exists. It does not register HTTP routes and does not alter planning, marketplace,
publications, or network authorization.
"""

from __future__ import annotations

from fastapi import HTTPException, status

# Explicit product-boundary flag — commercial ads are absent by design.
COMMERCIAL_ADVERTISING_IMPLEMENTED = False

# Airworthiness AD API (must never be confused with commercial advertising).
AIRWORTHINESS_DIRECTIVE_API_PREFIX = "/api/v1/planning/ads"

# Probe paths that must remain unavailable until a future authorized advertising product.
COMMERCIAL_ADVERTISING_PROBE_PREFIXES: tuple[str, ...] = (
    "/api/v1/advertising",
    "/api/v1/ads/campaigns",
    "/api/v1/sponsored",
    "/api/v1/sponsorships",
    "/api/v1/ad-inventory",
    "/api/v1/promotions",
)


def assert_commercial_advertising_unavailable(*, detail: str | None = None) -> None:
    """Fail closed for any code path that attempts commercial advertising use."""
    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=detail or "Commercial advertising is not available",
    )


def is_airworthiness_directive_api(path: str) -> bool:
    """True when path is the planning AD surface (not commercial advertising)."""
    normalized = (path or "").split("?", 1)[0].rstrip("/") or "/"
    prefix = AIRWORTHINESS_DIRECTIVE_API_PREFIX.rstrip("/")
    return normalized == prefix or normalized.startswith(prefix + "/")
