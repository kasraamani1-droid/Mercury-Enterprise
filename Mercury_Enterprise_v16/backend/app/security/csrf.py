"""CSRF origin check for cookie-authenticated state-changing requests.

CORS and CSRF are separate controls. The CSRF allow-list defaults to the same
exact origin catalog as MERCURY_CORS_ORIGINS (set MERCURY_CSRF_ORIGINS to
override). Matching is normalized scheme + host + effective port only — never
substring matching.

Missing Origin/Referer:
  - Cookie session present AND environment is not development/test: reject (browsers send Origin
    on POST/PUT/PATCH/DELETE). HTTPS-only development monkeypatches do not flip this.
  - No ambient session cookie: allow (machine clients, TestClient, curl).
    Bearer / X-API-Key without a session cookie is this path.
  - Development/test with a session cookie: allow missing Origin so existing
    TestClient workflows keep working; a present Origin is still validated.
"""

from __future__ import annotations

from urllib.parse import urlparse

from starlette.requests import Request

from ..core.config import environment_is_development, normalize_public_domain, settings
from .api_key import api_key_matches, extract_api_key

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS", "TRACE"})


def normalize_origin(origin: str | None) -> str:
    """Return scheme://host[:port] with default ports omitted, or empty if unusable."""
    raw = (origin or "").strip()
    if not raw or raw.lower() == "null":
        return ""
    parsed = urlparse(raw)
    if parsed.scheme not in {"http", "https"}:
        return ""
    if parsed.username or parsed.password:
        return ""
    host = (parsed.hostname or "").strip().lower()
    if not host:
        return ""
    try:
        port = parsed.port
    except ValueError:
        return ""
    if port is None:
        port = 443 if parsed.scheme == "https" else 80
    if (parsed.scheme == "https" and port == 443) or (parsed.scheme == "http" and port == 80):
        return f"{parsed.scheme}://{host}"
    return f"{parsed.scheme}://{host}:{port}"


def _origin_from_referer(referer: str) -> str:
    parsed = urlparse((referer or "").strip())
    if not parsed.scheme or not parsed.netloc:
        return ""
    return normalize_origin(f"{parsed.scheme}://{parsed.netloc}")


def request_origin(request: Request) -> str:
    origin = normalize_origin((request.headers.get("origin") or "").strip())
    if origin:
        return origin
    referer = (request.headers.get("referer") or "").strip()
    if referer:
        return _origin_from_referer(referer)
    return ""


def csrf_origin_catalog(
    *,
    cors_origins: list[str] | None,
    csrf_origins: list[str] | None = None,
    domain: str = "",
) -> set[str]:
    """Exact allowed origins. csrf_origins overrides; otherwise cors_origins is the catalog."""
    source = csrf_origins if csrf_origins is not None else cors_origins
    allowed: set[str] = set()
    for item in source or ():
        normalized = normalize_origin(item)
        if normalized:
            allowed.add(normalized)
    host = normalize_public_domain(domain)
    if host:
        https_origin = normalize_origin(f"https://{host}")
        if https_origin:
            allowed.add(https_origin)
    return allowed


def origin_is_allowed(
    origin: str,
    *,
    cors_origins: list[str],
    domain: str = "",
    csrf_origins: list[str] | None = None,
) -> bool:
    normalized = normalize_origin(origin)
    if not normalized:
        return False
    return normalized in csrf_origin_catalog(
        cors_origins=cors_origins,
        csrf_origins=csrf_origins,
        domain=domain,
    )


def _has_session_cookie(request: Request, cookie_name: str | None) -> bool:
    name = (cookie_name or getattr(settings, "session_cookie_name", "") or "mercury_session").strip()
    if not name:
        return False
    return bool((request.cookies.get(name) or "").strip())


def _is_cookieless_bearer(request: Request, *, has_cookie: bool) -> bool:
    """Ambient cookies are the CSRF target. Cookie-less API key/Bearer is exempt."""
    if has_cookie:
        return False
    provided = extract_api_key(request)
    return bool(provided) and api_key_matches(provided)


def csrf_blocked(
    request: Request,
    *,
    cors_origins: list[str],
    domain: str = "",
    cookie_name: str | None = None,
    csrf_origins: list[str] | None = None,
    require_origin_when_cookie: bool | None = None,
) -> bool:
    if request.method.upper() in SAFE_METHODS:
        return False
    has_cookie = _has_session_cookie(request, cookie_name)
    if _is_cookieless_bearer(request, has_cookie=has_cookie):
        return False

    origin = request_origin(request)
    allowed = csrf_origin_catalog(cors_origins=cors_origins, csrf_origins=csrf_origins, domain=domain)
    if origin:
        return origin not in allowed

    must_require = require_origin_when_cookie
    if must_require is None:
        must_require = not environment_is_development(str(getattr(settings, "environment", "") or ""))
    if has_cookie and must_require:
        return True
    return False
