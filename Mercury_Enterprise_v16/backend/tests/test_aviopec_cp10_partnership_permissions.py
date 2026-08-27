"""Checkpoint 10 — Fail-closed Network partnership permission grants.

CP10 rejects client-controlled wildcard "*" and unknown/malformed capability
grants. Only explicit allowlisted partnership permissions may authorize
cross-org collaboration capabilities.
"""

from __future__ import annotations

import json
import uuid

from conftest import TEST_AUTH_PASSWORD
from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.main import app
from app.network.models import NetworkPartnership

client = TestClient(app)

EAST_ORG = "org-aviation-east"
EAST_SITE = "site-cyul"
WEST_ORG = "org-aviation-west"
WEST_SITE = "site-cyvr"


def _login(operator: str) -> None:
    response = client.post(
        "/api/v1/auth/login", json={"operator": operator, "password": TEST_AUTH_PASSWORD}
    )
    assert response.status_code == 200, response.text


def _switch(organization_id: str, site_id: str):
    return client.post(
        "/api/v1/auth/context",
        json={"organization_id": organization_id, "site_id": site_id},
    )


def _denied(response, *, allow: set[int] | None = None) -> None:
    allowed = allow or {400, 403, 404}
    assert response.status_code in allowed, response.text


def _unique_partner() -> str:
    return f"org-cp10-{uuid.uuid4().hex[:12]}"


def _create_partnership_payload(
    *,
    partner: str,
    permissions_json: str | None = None,
    organization_id: str | None = None,
) -> dict:
    body: dict = {
        "partner_organization_id": partner,
        "partnership_type": "partner",
        "notes": "cp10 adversarial",
    }
    if permissions_json is not None:
        body["permissions_json"] = permissions_json
    if organization_id is not None:
        body["organization_id"] = organization_id
    return body


def test_cp10_wildcard_star_rejected_on_create() -> None:
    _login("operator")
    resp = client.post(
        "/api/v1/network/partnerships",
        json=_create_partnership_payload(
            partner=_unique_partner(),
            permissions_json=json.dumps(["*"]),
        ),
    )
    _denied(resp, allow={400})
    assert "wildcard" in resp.text.lower() or "*" in resp.text


def test_cp10_unknown_capability_rejected() -> None:
    _login("operator")
    resp = client.post(
        "/api/v1/network/partnerships",
        json=_create_partnership_payload(
            partner=_unique_partner(),
            permissions_json=json.dumps(["messaging", "superuser_all"]),
        ),
    )
    _denied(resp, allow={400})
    assert "unknown" in resp.text.lower() or "superuser_all" in resp.text


def test_cp10_empty_capability_set_rejected() -> None:
    _login("operator")
    resp = client.post(
        "/api/v1/network/partnerships",
        json=_create_partnership_payload(
            partner=_unique_partner(),
            permissions_json="[]",
        ),
    )
    _denied(resp, allow={400})


def test_cp10_malformed_permissions_rejected() -> None:
    _login("operator")
    for bad in ("not-json", '{"messaging":true}', '"messaging"', "[1,2]", '["", "messaging"]'):
        resp = client.post(
            "/api/v1/network/partnerships",
            json=_create_partnership_payload(
                partner=_unique_partner(),
                permissions_json=bad,
            ),
        )
        _denied(resp, allow={400, 422})


def test_cp10_cross_tenant_create_rejected() -> None:
    _login("operator")
    _denied(
        client.post(
            "/api/v1/network/partnerships",
            json=_create_partnership_payload(
                partner=_unique_partner(),
                organization_id=WEST_ORG,
                permissions_json=json.dumps(["messaging"]),
            ),
        ),
        allow={403},
    )


def test_cp10_legitimate_explicit_capability_create_and_activate() -> None:
    _login("admin")
    assert _switch(EAST_ORG, EAST_SITE).status_code == 200
    partner = _unique_partner()
    created = client.post(
        "/api/v1/network/partnerships",
        json=_create_partnership_payload(
            partner=partner,
            permissions_json=json.dumps(["messaging", "document_share", "collaboration"]),
        ),
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["status"] == "proposed"
    stored = json.loads(body["permissions_json"])
    assert stored == ["messaging", "document_share", "collaboration"]
    assert "*" not in stored

    approved = client.post(f"/api/v1/network/partnerships/{body['id']}/approve", json={})
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "active"

    collab = client.post(
        "/api/v1/network/collaborations",
        json={
            "partner_organization_id": partner,
            "collaboration_type": "technical_assistance",
            "title": "cp10 allowed collab",
        },
    )
    assert collab.status_code == 201, collab.text


def test_cp10_messaging_only_does_not_unlock_collaboration() -> None:
    _login("admin")
    assert _switch(EAST_ORG, EAST_SITE).status_code == 200
    partner = _unique_partner()
    created = client.post(
        "/api/v1/network/partnerships",
        json=_create_partnership_payload(
            partner=partner,
            permissions_json=json.dumps(["messaging"]),
        ),
    )
    assert created.status_code == 201, created.text
    pid = created.json()["id"]
    assert client.post(f"/api/v1/network/partnerships/{pid}/approve", json={}).status_code == 200

    _denied(
        client.post(
            "/api/v1/network/collaborations",
            json={
                "partner_organization_id": partner,
                "collaboration_type": "technical_assistance",
                "title": "cp10 should fail",
            },
        ),
        allow={403},
    )
    _denied(
        client.post(
            "/api/v1/network/document-shares",
            json={
                "partner_organization_id": partner,
                "document_ref": "pub://cp10-denied",
                "title": "denied",
            },
        ),
        allow={403},
    )
    thread = client.post(
        "/api/v1/network/threads",
        json={
            "partner_organization_id": partner,
            "scope": "org_to_org",
            "subject": "cp10 messaging ok",
        },
    )
    assert thread.status_code == 201, thread.text


def test_cp10_omitted_permissions_use_explicit_default_not_wildcard() -> None:
    _login("operator")
    created = client.post(
        "/api/v1/network/partnerships",
        json={
            "partner_organization_id": _unique_partner(),
            "partnership_type": "partner",
        },
    )
    assert created.status_code == 201, created.text
    perms = json.loads(created.json()["permissions_json"])
    assert "*" not in perms
    assert set(perms) == {"messaging", "document_share", "collaboration"}


def test_cp10_activation_rejects_stored_wildcard_grants() -> None:
    """Legacy/injected '*' grants must not become active via approve."""
    _login("admin")
    assert _switch(EAST_ORG, EAST_SITE).status_code == 200
    partner = _unique_partner()
    db = SessionLocal()
    try:
        row = NetworkPartnership(
            organization_id=EAST_ORG,
            partner_organization_id=partner,
            partnership_type="partner",
            status="proposed",
            permissions_json=json.dumps(["*"]),
            contracts_json="[]",
            notes="cp10 injected wildcard",
            created_by="admin",
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        pid = row.id
    finally:
        db.close()

    _denied(
        client.post(f"/api/v1/network/partnerships/{pid}/approve", json={}),
        allow={400},
    )


def test_cp10_active_wildcard_row_does_not_grant_capabilities() -> None:
    """Defense-in-depth: even an active '*' row must not unlock capabilities."""
    _login("admin")
    assert _switch(EAST_ORG, EAST_SITE).status_code == 200
    partner = _unique_partner()
    db = SessionLocal()
    try:
        row = NetworkPartnership(
            organization_id=EAST_ORG,
            partner_organization_id=partner,
            partnership_type="partner",
            status="active",
            permissions_json=json.dumps(["*"]),
            contracts_json="[]",
            notes="cp10 active wildcard",
            created_by="admin",
            approved_by="admin",
        )
        db.add(row)
        db.commit()
    finally:
        db.close()

    _denied(
        client.post(
            "/api/v1/network/collaborations",
            json={
                "partner_organization_id": partner,
                "collaboration_type": "technical_assistance",
                "title": "cp10 star must not grant",
            },
        ),
        allow={403},
    )
    _denied(
        client.post(
            "/api/v1/network/threads",
            json={
                "partner_organization_id": partner,
                "scope": "org_to_org",
                "subject": "cp10 star must not grant messaging",
            },
        ),
        allow={403},
    )


def test_cp10_unauthorized_approve_foreign_workspace() -> None:
    _login("admin")
    assert _switch(EAST_ORG, EAST_SITE).status_code == 200
    partner = _unique_partner()
    created = client.post(
        "/api/v1/network/partnerships",
        json=_create_partnership_payload(
            partner=partner,
            permissions_json=json.dumps(["messaging"]),
        ),
    )
    assert created.status_code == 201, created.text
    pid = created.json()["id"]

    # Switch to west — cannot approve east partnership (wrong workspace).
    assert _switch(WEST_ORG, WEST_SITE).status_code == 200
    _denied(
        client.post(f"/api/v1/network/partnerships/{pid}/approve", json={}),
        allow={404, 403},
    )
    # Forged org on approve body must also fail.
    _denied(
        client.post(
            f"/api/v1/network/partnerships/{pid}/approve",
            json={"organization_id": EAST_ORG},
        ),
        allow={403, 404},
    )


def test_cp10_approve_does_not_accept_permission_mutation() -> None:
    """Approve schema must not be a vector to inject wildcard grants."""
    _login("admin")
    assert _switch(EAST_ORG, EAST_SITE).status_code == 200
    partner = _unique_partner()
    created = client.post(
        "/api/v1/network/partnerships",
        json=_create_partnership_payload(
            partner=partner,
            permissions_json=json.dumps(["messaging"]),
        ),
    )
    assert created.status_code == 201, created.text
    pid = created.json()["id"]
    # Extra fields are ignored by Pydantic by default; approve must succeed
    # without elevating permissions.
    approved = client.post(
        f"/api/v1/network/partnerships/{pid}/approve",
        json={"permissions_json": json.dumps(["*"])},
    )
    assert approved.status_code == 200, approved.text
    assert json.loads(approved.json()["permissions_json"]) == ["messaging"]
    assert "*" not in json.loads(approved.json()["permissions_json"])
