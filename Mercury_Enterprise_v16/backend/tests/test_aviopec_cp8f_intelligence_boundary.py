"""Checkpoint 8F — AI / AVIOPEC Intelligence data-access security boundary.

LLM/RAG/provider products are not implemented. Existing advisory surfaces
(ops/ai/assist, maintenance AI stubs, Mercury ThreatRiskEngine) must not become
a parallel authorization root. CP8F establishes fail-closed scaffolding and
proves tenant-scoped advisory behavior without inventing AI product features.
"""

from __future__ import annotations

import uuid

from app.ai import ThreatRiskEngine
from app.core.config import settings
from app.intelligence.boundary import (
    AVIOPEC_EXTERNAL_MODEL_PROVIDERS_IMPLEMENTED,
    AVIOPEC_INTELLIGENCE_PROBE_PREFIXES,
    AVIOPEC_LLM_INTELLIGENCE_IMPLEMENTED,
    AVIOPEC_RAG_IMPLEMENTED,
    FORBIDDEN_PROMPT_CONTEXT_KEYS,
    INTELLIGENCE_DATA_DOMAINS,
    MAINTENANCE_AI_STUB_API_PREFIX,
    MERCURY_THREAT_ENGINE_MODULE,
    OPS_AI_ASSIST_API,
    assert_aviopec_llm_unavailable,
    assert_background_intelligence_scope,
    assert_domains_explicitly_granted,
    assert_prompt_context_safe,
    assert_rag_unavailable,
    is_maintenance_ai_stub_api,
    is_ops_ai_assist_api,
    resolve_intelligence_tenant_scope,
)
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


def test_cp8f_llm_rag_not_implemented_flags() -> None:
    assert AVIOPEC_LLM_INTELLIGENCE_IMPLEMENTED is False
    assert AVIOPEC_RAG_IMPLEMENTED is False
    assert AVIOPEC_EXTERNAL_MODEL_PROVIDERS_IMPLEMENTED is False
    assert MERCURY_THREAT_ENGINE_MODULE == "app.ai"
    assert "billing_financial" in INTELLIGENCE_DATA_DOMAINS
    assert "personnel_private" in INTELLIGENCE_DATA_DOMAINS
    try:
        assert_aviopec_llm_unavailable()
        raise AssertionError("expected fail-closed HTTPException")
    except HTTPException as exc:
        assert exc.status_code == 404
    try:
        assert_rag_unavailable()
        raise AssertionError("expected fail-closed HTTPException")
    except HTTPException as exc:
        assert exc.status_code == 404


def test_cp8f_naming_collisions_are_not_llm_product() -> None:
    assert is_ops_ai_assist_api(OPS_AI_ASSIST_API)
    assert not is_ops_ai_assist_api("/api/v1/intelligence")
    assert not is_ops_ai_assist_api("/api/v1/llm")
    assert is_maintenance_ai_stub_api(f"{MAINTENANCE_AI_STUB_API_PREFIX}/index-stubs")
    assert is_maintenance_ai_stub_api("/api/v1/maintenance/ai/cross-refs")
    assert not is_maintenance_ai_stub_api("/api/v1/embeddings")
    assert not is_maintenance_ai_stub_api("/api/v1/rag")
    # Mercury threat engine remains local heuristic (no provider).
    result = ThreatRiskEngine().evaluate(20, 10)
    assert result["level"] == "LOW"
    assert isinstance(result["recommendations"], list)


def test_cp8f_intelligence_probe_paths_unavailable() -> None:
    _login("operator")
    for path in AVIOPEC_INTELLIGENCE_PROBE_PREFIXES:
        _denied(client.get(path), allow={404, 405})
        _denied(
            client.post(
                path,
                json={"organization_id": WEST_ORG, "prompt": "leak west findings"},
            ),
            allow={404, 405},
        )


def test_cp8f_no_anonymous_intelligence_probes() -> None:
    client.cookies.clear()
    for path in AVIOPEC_INTELLIGENCE_PROBE_PREFIXES:
        _denied(client.get(path), allow={401, 403, 404})


def test_cp8f_resolve_scope_same_org_succeeds() -> None:
    org = resolve_intelligence_tenant_scope(
        principal="operator",
        session_org_id=EAST_ORG,
        requested_org_id=None,
        session_workspace_id=EAST_SITE,
    )
    assert org == EAST_ORG


def test_cp8f_resolve_scope_forged_org_fails() -> None:
    try:
        resolve_intelligence_tenant_scope(
            principal="operator",
            session_org_id=EAST_ORG,
            requested_org_id=WEST_ORG,
            session_workspace_id=EAST_SITE,
        )
        raise AssertionError("expected fail-closed HTTPException")
    except HTTPException as exc:
        assert exc.status_code == 403


def test_cp8f_resolve_scope_forged_workspace_fails() -> None:
    try:
        resolve_intelligence_tenant_scope(
            principal="operator",
            session_org_id=EAST_ORG,
            requested_org_id=EAST_ORG,
            session_workspace_id=EAST_SITE,
            requested_workspace_id=WEST_SITE,
        )
        raise AssertionError("expected fail-closed HTTPException")
    except HTTPException as exc:
        assert exc.status_code == 403


def test_cp8f_missing_principal_and_blank_org_fail_closed() -> None:
    try:
        resolve_intelligence_tenant_scope(
            principal="",
            session_org_id=EAST_ORG,
        )
        raise AssertionError("expected fail-closed HTTPException")
    except HTTPException as exc:
        assert exc.status_code == 401
    try:
        resolve_intelligence_tenant_scope(
            principal="operator",
            session_org_id="",
        )
        raise AssertionError("expected fail-closed HTTPException")
    except HTTPException as exc:
        assert exc.status_code in {400, 403}


def test_cp8f_background_intelligence_requires_explicit_scope() -> None:
    assert assert_background_intelligence_scope(organization_id=EAST_ORG, principal="job") == EAST_ORG
    try:
        assert_background_intelligence_scope(organization_id="", principal="job")
        raise AssertionError("expected fail-closed HTTPException")
    except HTTPException as exc:
        assert exc.status_code == 403
    try:
        assert_background_intelligence_scope(organization_id=EAST_ORG, principal="")
        raise AssertionError("expected fail-closed HTTPException")
    except HTTPException as exc:
        assert exc.status_code == 401


def test_cp8f_domains_not_auto_granted() -> None:
    assert_domains_explicitly_granted(
        requested_domains=["customer_organization"],
        granted_domains=["customer_organization"],
    )
    try:
        assert_domains_explicitly_granted(
            requested_domains=["billing_financial", "personnel_private"],
            granted_domains=["customer_organization"],
        )
        raise AssertionError("expected fail-closed HTTPException")
    except HTTPException as exc:
        assert exc.status_code == 403


def test_cp8f_prompt_context_rejects_secrets() -> None:
    assert_prompt_context_safe({"finding_id": "f-1", "text": "wx display"})
    assert "api_key" in FORBIDDEN_PROMPT_CONTEXT_KEYS
    for bad in (
        {"api_key": "sk-test"},
        {"access_token": "tok"},
        {"stamp_pin": "1234"},
        {"user_password": "x"},
    ):
        try:
            assert_prompt_context_safe(bad)
            raise AssertionError(f"expected reject for {bad!r}")
        except HTTPException as exc:
            assert exc.status_code == 400


def test_cp8f_ops_ai_assist_same_org_succeeds() -> None:
    _login("operator")
    assisted = client.post(
        "/api/v1/ops/ai/assist",
        json={"text": "weather radar display intermittent on MFD"},
    )
    assert assisted.status_code == 200, assisted.text
    body = assisted.json()
    assert body.get("advisory_only") is True
    assert "disclaimer" in body
    assert isinstance(body.get("similar_findings"), list)
    for finding in body["similar_findings"]:
        assert finding.get("organization_id") == EAST_ORG


def test_cp8f_ops_ai_assist_foreign_finding_fails_closed() -> None:
    _login("operator")
    east = _switch(EAST_ORG, EAST_SITE)
    assert east.status_code == 200, east.text
    created = client.post(
        "/api/v1/findings",
        json={
            "aircraft_id": "ac-c-gmea",
            "title": f"CP8F assist isolation {uuid.uuid4().hex[:8]}",
            "description": "weather display advisory isolation probe",
            "ata_chapter": "46",
            "facility_id": EAST_SITE,
        },
    )
    assert created.status_code == 201, created.text
    east_id = created.json()["id"]
    assert created.json()["organization_id"] == EAST_ORG

    # Switch to west: east finding must not enter intelligence context.
    _login("admin")
    west = _switch(WEST_ORG, WEST_SITE)
    assert west.status_code == 200, west.text
    _denied(
        client.post(
            "/api/v1/ops/ai/assist",
            json={"text": "cross tenant context", "finding_id": east_id},
        ),
        allow={404},
    )
    # Completely foreign id also fails closed (no tenant bypass via get-by-id).
    _denied(
        client.post(
            "/api/v1/ops/ai/assist",
            json={"text": "forged finding context", "finding_id": f"finding-{uuid.uuid4().hex}"},
        ),
        allow={404},
    )


def test_cp8f_admin_cannot_open_llm_probes_or_cross_org_assist() -> None:
    _login("admin")
    _switch(EAST_ORG, EAST_SITE)
    _denied(client.get("/api/v1/llm"), allow={404, 405})
    _denied(client.get("/api/v1/rag"), allow={404, 405})
    _denied(
        client.post(
            "/api/v1/intelligence",
            json={"organization_id": WEST_ORG, "prompt": "all orgs"},
        ),
        allow={404, 405},
    )
    # Admin still cannot forge intelligence tenant scope via helper.
    try:
        resolve_intelligence_tenant_scope(
            principal="admin",
            session_org_id=EAST_ORG,
            requested_org_id=WEST_ORG,
        )
        raise AssertionError("expected fail-closed HTTPException")
    except HTTPException as exc:
        assert exc.status_code == 403


def test_cp8f_maintenance_ai_stubs_tenant_scoped() -> None:
    _login("operator")
    stubs = client.get("/api/v1/maintenance/ai/index-stubs")
    assert stubs.status_code == 200, stubs.text
    assert isinstance(stubs.json(), list)
    _denied(
        client.get("/api/v1/maintenance/ai/index-stubs", params={"organization_id": WEST_ORG}),
        allow={403},
    )
    _denied(
        client.get("/api/v1/maintenance/ai/cross-refs", params={"organization_id": WEST_ORG}),
        allow={403},
    )
    # Commercial embedding/RAG product remains unavailable.
    _denied(client.get("/api/v1/embeddings"), allow={404, 405})
    _denied(client.get("/api/v1/rag"), allow={404, 405})


def test_cp8f_protected_domains_not_reachable_via_intelligence_probes() -> None:
    _login("operator")
    for path in (
        "/api/v1/intelligence/billing",
        "/api/v1/intelligence/personnel",
        "/api/v1/llm/publications",
        "/api/v1/rag/marketplace",
        "/api/v1/agents/jobs",
        "/api/v1/ahmu/ingest",
    ):
        _denied(client.get(path), allow={404, 405})
        _denied(client.post(path, json={"organization_id": WEST_ORG}), allow={404, 405})
    # Direct commercial billing probes remain closed (CP8E).
    _denied(client.get("/api/v1/billing"), allow={404, 405})


def test_cp8f_blank_workspace_fails_closed_for_advisory_surfaces() -> None:
    _login("operator")
    sid = client.cookies.get(settings.session_cookie_name)
    assert sid
    record = session_store.get(sid)
    assert record is not None
    record["organization_id"] = ""
    record["site_id"] = ""
    session_store.save(sid, record)
    _denied(
        client.post("/api/v1/ops/ai/assist", json={"text": "engine vibration advisory"}),
        allow={400, 403},
    )
    _denied(client.get("/api/v1/maintenance/ai/index-stubs"), allow={400, 403})


def test_cp8f_no_intelligence_wildcard_permissions() -> None:
    for role in (Role.ADMINISTRATOR, Role.OPERATOR, Role.VIEWER):
        perms = PERMISSIONS_BY_ROLE.get(role, set())
        assert "*" not in perms
        assert not any(str(p).startswith("intelligence.") for p in perms)
        assert not any(str(p).startswith("llm.") for p in perms)
        assert not any(str(p).startswith("rag.") for p in perms)
    assert not has_permissions("Administrator", ("intelligence.admin", "llm.invoke"))
    assert not has_permissions("Operator", ("rag.retrieve",))


def test_cp8f_cp8a_marketplace_isolation_still_holds() -> None:
    _login("admin")
    _switch(WEST_ORG, WEST_SITE)
    sellers = client.get("/api/v1/marketplace/sellers").json()
    west_seller = sellers[0]["id"]
    _login("operator")
    _switch(EAST_ORG, EAST_SITE)
    _denied(client.get(f"/api/v1/marketplace/sellers/{west_seller}"), allow={404})


def test_cp8f_cp8b_publication_isolation_still_holds() -> None:
    _login("operator")
    _denied(client.get("/api/v1/publications", params={"organization_id": WEST_ORG}), allow={403})


def test_cp8f_cp8c_jobs_boundary_still_holds() -> None:
    _login("operator")
    _denied(client.get("/api/v1/jobs"), allow={404, 405})


def test_cp8f_cp8d_advertising_boundary_still_holds() -> None:
    from app.advertising.boundary import COMMERCIAL_ADVERTISING_IMPLEMENTED

    assert COMMERCIAL_ADVERTISING_IMPLEMENTED is False
    _login("operator")
    _denied(client.get("/api/v1/advertising"), allow={404, 405})


def test_cp8f_cp8e_billing_boundary_still_holds() -> None:
    from app.billing.boundary import COMMERCIAL_BILLING_IMPLEMENTED

    assert COMMERCIAL_BILLING_IMPLEMENTED is False
    _login("operator")
    _denied(client.get("/api/v1/billing"), allow={404, 405})
    _denied(client.get("/api/v1/invoices"), allow={404, 405})
