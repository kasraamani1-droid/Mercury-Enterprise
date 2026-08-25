"""Active-workspace binding for tenant-owned operational data.

Membership in an organization is not enough to read or mutate another
organization's records. Request handling binds the session's active
organization; resource visibility then 404s when the row belongs to a
different workspace.

Do not use this helper for the organization directory / workspace switcher.
Those flows must keep using membership checks (assert_org_access).
"""

from __future__ import annotations

from contextvars import ContextVar, Token

from fastapi import HTTPException, status

_active_org: ContextVar[str] = ContextVar("mercury_active_workspace_org", default="")


def bind_active_workspace(organization_id: str | None) -> Token:
    return _active_org.set(str(organization_id or "").strip())


def reset_active_workspace(token: Token | None) -> None:
    if token is None:
        return
    _active_org.reset(token)


def active_workspace_org() -> str:
    return _active_org.get() or ""


def require_requested_org(*, session_org_id: str, requested_org_id: str | None) -> str:
    """Resolve a list/create org id to the active workspace only."""
    session_org = require_active_workspace(session_org_id=session_org_id)
    requested = (requested_org_id or session_org).strip()
    if requested != session_org:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Active workspace does not match requested organization",
        )
    return session_org


def require_active_workspace(*, session_org_id: str | None = None) -> str:
    """Return the authenticated workspace id, or deny when none is bound.

    An explicit ``session_org_id`` (including empty string) is authoritative and
    does not fall back to ContextVar. ContextVar is only used when the argument
    is omitted, for async middleware-bound HTTP. FastAPI may reuse threadpool
    workers, so a leftover ContextVar must never resurrect a workspace after
    the session has none.
    """
    if session_org_id is None:
        active = active_workspace_org()
    else:
        active = str(session_org_id).strip()
    if not active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Active workspace required")
    return active


def deny_foreign_workspace(
    organization_id: str | None,
    *,
    session_org_id: str | None = None,
    not_found: str = "Not found",
) -> None:
    """404 when a resource org does not match the bound active workspace.

    Empty active workspace is denied (fail closed). Do not treat missing
    session_org_id plus empty ContextVar as allow.
    """
    active = require_active_workspace(session_org_id=session_org_id)
    org_id = str(organization_id or "").strip()
    if not org_id or org_id != active:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=not_found)
