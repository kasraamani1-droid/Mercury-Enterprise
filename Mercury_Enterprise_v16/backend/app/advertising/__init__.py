"""Commercial advertising boundary (CP8D) — no product routes registered."""

from .boundary import (
    AIRWORTHINESS_DIRECTIVE_API_PREFIX,
    COMMERCIAL_ADVERTISING_IMPLEMENTED,
    COMMERCIAL_ADVERTISING_PROBE_PREFIXES,
    assert_commercial_advertising_unavailable,
    is_airworthiness_directive_api,
)

__all__ = [
    "AIRWORTHINESS_DIRECTIVE_API_PREFIX",
    "COMMERCIAL_ADVERTISING_IMPLEMENTED",
    "COMMERCIAL_ADVERTISING_PROBE_PREFIXES",
    "assert_commercial_advertising_unavailable",
    "is_airworthiness_directive_api",
]
