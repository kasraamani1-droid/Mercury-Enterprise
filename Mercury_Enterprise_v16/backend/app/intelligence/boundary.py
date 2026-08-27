"""CP8F — AVIOPEC Intelligence / AI data-access security boundary.

Core invariant: **AI is not an authorization root.**

Authorization must occur before any protected data is supplied to an
intelligence/model/assistant component. The intelligence layer may operate only
on data already authorized for the authenticated principal and active
tenant/workspace. It must never broaden access.

LLM providers, RAG/vector stores, AHMU ingestion, World Model / Future Engine,
and autonomous agents are NOT implemented (design-only in ``docs/aviopec``).

Critical naming collisions — these are NOT AVIOPEC LLM/RAG products:

- ``app.ai.ThreatRiskEngine`` — Mercury C-UAS threat scoring (local heuristics).
- ``POST /api/v1/ops/ai/assist`` — rule-based findings advisory; tenant-scoped,
  no external model calls.
- ``/api/v1/maintenance/ai/*`` — AI-ready index/cross-ref **stubs** only
  (``AiEmbeddingStub`` dimensions=0, status=not_computed).
- Digital Twin / Command ``copilot.js`` — simulated UI text, not a model backend.

This module encodes the fail-closed product boundary and scope helpers for future
intelligence. It does not register HTTP routes, does not add providers/API keys,
and does not alter findings, maintenance, twin, billing, or marketplace modules.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from fastapi import HTTPException, status

from ..org.workspace import require_active_workspace, require_requested_org

# Explicit product-boundary flags — AVIOPEC LLM/RAG intelligence absent by design.
AVIOPEC_LLM_INTELLIGENCE_IMPLEMENTED = False
AVIOPEC_RAG_IMPLEMENTED = False
AVIOPEC_EXTERNAL_MODEL_PROVIDERS_IMPLEMENTED = False

# Existing non-LLM surfaces (must never be treated as provider/RAG products).
OPS_AI_ASSIST_API = "/api/v1/ops/ai/assist"
MAINTENANCE_AI_STUB_API_PREFIX = "/api/v1/maintenance/ai"
MERCURY_THREAT_ENGINE_MODULE = "app.ai"

# Separable data domains — no future AI feature auto-gains all of these.
INTELLIGENCE_DATA_DOMAINS: tuple[str, ...] = (
    "customer_organization",
    "platform_intelligence",
    "approved_maintenance_publication",
    "aircraft_ahmu",
    "billing_financial",
    "personnel_private",
)

# Probe paths that must remain unavailable until a future authorized product.
AVIOPEC_INTELLIGENCE_PROBE_PREFIXES: tuple[str, ...] = (
    "/api/v1/intelligence",
    "/api/v1/llm",
    "/api/v1/rag",
    "/api/v1/embeddings",
    "/api/v1/openai",
    "/api/v1/anthropic",
    "/api/v1/gemini",
    "/api/v1/ahmu",
    "/api/v1/world-model",
    "/api/v1/future-engine",
    "/api/v1/agents",
    "/api/v1/copilot",
)

# Keys that must never be injected into model/prompt context.
FORBIDDEN_PROMPT_CONTEXT_KEYS: frozenset[str] = frozenset(
    {
        "password",
        "passwd",
        "secret",
        "api_key",
        "apikey",
        "access_token",
        "refresh_token",
        "authorization",
        "bearer",
        "private_key",
        "credit_card",
        "card_number",
        "cvv",
        "ssn",
        "totp_secret",
        "stamp_pin",
    }
)


def assert_aviopec_llm_unavailable(*, detail: str | None = None) -> None:
    """Fail closed for any code path that attempts AVIOPEC LLM/provider use."""
    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=detail or "AVIOPEC LLM intelligence is not available",
    )


def assert_rag_unavailable(*, detail: str | None = None) -> None:
    """Fail closed for RAG / vector retrieval product paths."""
    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=detail or "AVIOPEC RAG is not available",
    )


def resolve_intelligence_tenant_scope(
    *,
    principal: str | None,
    session_org_id: str | None,
    requested_org_id: str | None = None,
    session_workspace_id: str | None = None,
    requested_workspace_id: str | None = None,
) -> str:
    """Resolve tenant scope for intelligence AFTER identity is established.

    Reuses CP1 ``require_requested_org`` / ``require_active_workspace``.
    Client-supplied organization/workspace ids are never authority by themselves.
    """
    if not str(principal or "").strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Intelligence requires an authenticated principal",
        )
    org_id = require_requested_org(
        session_org_id=str(session_org_id or ""),
        requested_org_id=requested_org_id,
    )
    # Workspace/site binding: when a client supplies a workspace id, it must match
    # the authorized session workspace (fail closed on forge / mismatch).
    session_ws = str(session_workspace_id or "").strip()
    requested_ws = str(requested_workspace_id or "").strip()
    if requested_ws and (not session_ws or requested_ws != session_ws):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Active workspace does not match requested workspace",
        )
    # Ensure blank session org cannot slip through via ContextVar alone.
    require_active_workspace(session_org_id=org_id)
    return org_id


def assert_background_intelligence_scope(*, organization_id: str | None, principal: str | None = None) -> str:
    """Background / service intelligence must carry explicit tenant scope."""
    org = str(organization_id or "").strip()
    if not org:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Background intelligence requires explicit organization scope",
        )
    if principal is not None and not str(principal).strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Background intelligence requires an authenticated principal",
        )
    return org


def assert_domains_explicitly_granted(
    *,
    requested_domains: Iterable[str],
    granted_domains: Iterable[str],
) -> None:
    """Fail closed when intelligence requests a data domain not explicitly granted."""
    granted = {str(d).strip() for d in granted_domains if str(d).strip()}
    for domain in requested_domains:
        name = str(domain).strip()
        if not name:
            continue
        if name not in granted:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Intelligence data domain not granted: {name}",
            )


def assert_prompt_context_safe(context: Mapping[str, Any] | None) -> None:
    """Reject prompt/context bags that appear to carry secrets or credentials."""
    if not context:
        return
    for key in context.keys():
        normalized = str(key).strip().lower().replace("-", "_")
        if normalized in FORBIDDEN_PROMPT_CONTEXT_KEYS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Protected credentials must not enter intelligence prompt context",
            )
        if any(part in normalized for part in ("secret", "password", "api_key", "token", "private_key")):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Protected credentials must not enter intelligence prompt context",
            )


def is_ops_ai_assist_api(path: str) -> bool:
    """True when path is the rule-based ops advisory assist (not an LLM provider)."""
    normalized = (path or "").split("?", 1)[0].rstrip("/") or "/"
    return normalized == OPS_AI_ASSIST_API


def is_maintenance_ai_stub_api(path: str) -> bool:
    """True when path is maintenance AI stub surface (not RAG/embeddings product)."""
    normalized = (path or "").split("?", 1)[0].rstrip("/") or "/"
    prefix = MAINTENANCE_AI_STUB_API_PREFIX.rstrip("/")
    return normalized == prefix or normalized.startswith(prefix + "/")
