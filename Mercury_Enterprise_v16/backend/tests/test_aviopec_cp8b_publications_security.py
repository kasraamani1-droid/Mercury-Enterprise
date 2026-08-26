"""Checkpoint 8B — Publications ownership, classification, visibility, lifecycle hardening."""

from __future__ import annotations

import uuid

from app.core.config import settings
from app.security.authorization import PERMISSIONS_BY_ROLE, Role, has_permissions
from app.security.sessions import session_store
from conftest import TEST_AUTH_PASSWORD
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)

EAST_ORG = "org-aviation-east"
EAST_SITE = "site-cyul"
WEST_ORG = "org-aviation-west"
WEST_SITE = "site-cyvr"
SEEDED_LICENSED = "pub-amm-a320-71"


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


def _create_west_publication(*, access_classification: str = "internal") -> dict:
    """Create a west-org publication while authenticated in the west workspace (admin)."""
    _login("admin")
    switched = _switch(WEST_ORG, WEST_SITE)
    assert switched.status_code == 200, switched.text
    suffix = uuid.uuid4().hex[:8].upper()
    created = client.post(
        "/api/v1/publications",
        json={
            "publication_type_code": "SB",
            "title": f"CP8B West {suffix}",
            "publication_number": f"CP8B-W-{suffix}",
            "organization_id": WEST_ORG,
            "revision_number": "Rev 01",
            "activate_revision": True,
            "access_classification": access_classification,
            "storage": {
                "kind": "external_url",
                "uri": f"https://example.invalid/west/{suffix}",
            },
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["organization_id"] == WEST_ORG
    return body


def test_cp8b_org_a_cannot_read_org_b_private_publication() -> None:
    west = _create_west_publication(access_classification="internal")
    _login("operator")
    east = _switch(EAST_ORG, EAST_SITE)
    assert east.status_code == 200, east.text
    _denied(client.get(f"/api/v1/publications/{west['id']}"), allow={404})
    _denied(
        client.get(f"/api/v1/publications/{west['id']}", params={"organization_id": WEST_ORG}),
        allow={403, 404},
    )


def test_cp8b_org_a_cannot_update_org_b_publication() -> None:
    west = _create_west_publication()
    _login("operator")
    _switch(EAST_ORG, EAST_SITE)
    _denied(
        client.patch(f"/api/v1/publications/{west['id']}", json={"description": "cross-tenant"}),
        allow={404},
    )


def test_cp8b_org_a_cannot_archive_org_b_publication() -> None:
    west = _create_west_publication()
    _login("admin")
    _switch(EAST_ORG, EAST_SITE)
    _denied(client.post(f"/api/v1/publications/{west['id']}/archive"), allow={404})


def test_cp8b_org_a_cannot_activate_or_classify_org_b_publication() -> None:
    west = _create_west_publication()
    _login("admin")
    _switch(EAST_ORG, EAST_SITE)
    revs = client.get(f"/api/v1/publications/{west['id']}/revisions")
    _denied(revs, allow={404})
    _denied(
        client.post(
            f"/api/v1/publications/{west['id']}/access-classification",
            json={"access_classification": "public"},
        ),
        allow={404},
    )
    # Guess a revision id pattern — still must fail closed on parent.
    _denied(
        client.post(f"/api/v1/publications/{west['id']}/revisions/rev-guess/activate"),
        allow={404},
    )


def test_cp8b_manipulated_organization_id_create_fails_closed() -> None:
    _login("operator")
    denied = client.post(
        "/api/v1/publications",
        json={
            "publication_type_code": "SB",
            "title": "Should Not Land In West",
            "publication_number": f"CP8B-X-{uuid.uuid4().hex[:8].upper()}",
            "organization_id": WEST_ORG,
            "access_classification": "internal",
        },
    )
    _denied(denied, allow={403})


def test_cp8b_public_publication_readable_same_org() -> None:
    _login("admin")
    _switch(EAST_ORG, EAST_SITE)
    suffix = uuid.uuid4().hex[:8].upper()
    created = client.post(
        "/api/v1/publications",
        json={
            "publication_type_code": "SB",
            "title": f"CP8B Public {suffix}",
            "publication_number": f"CP8B-P-{suffix}",
            "access_classification": "public",
            "revision_number": "1",
            "activate_revision": True,
            "storage": {"kind": "none"},
        },
    )
    assert created.status_code == 201, created.text
    pub_id = created.json()["id"]
    assert created.json()["access_classification"] == "public"

    _login("viewer")
    fetched = client.get(f"/api/v1/publications/{pub_id}")
    assert fetched.status_code == 200, fetched.text
    assert fetched.json()["access_classification"] == "public"


def test_cp8b_public_read_does_not_grant_mutation() -> None:
    _login("admin")
    _switch(EAST_ORG, EAST_SITE)
    suffix = uuid.uuid4().hex[:8].upper()
    created = client.post(
        "/api/v1/publications",
        json={
            "publication_type_code": "SB",
            "title": f"CP8B Public Mut {suffix}",
            "publication_number": f"CP8B-PM-{suffix}",
            "access_classification": "public",
            "revision_number": "1",
            "activate_revision": True,
            "storage": {"kind": "none"},
        },
    )
    assert created.status_code == 201, created.text
    pub_id = created.json()["id"]

    _login("viewer")
    _denied(client.patch(f"/api/v1/publications/{pub_id}", json={"title": "hijack"}), allow={403})
    _denied(client.post(f"/api/v1/publications/{pub_id}/archive"), allow={403})
    _denied(
        client.post(
            f"/api/v1/publications/{pub_id}/access-classification",
            json={"access_classification": "internal"},
        ),
        allow={403},
    )


def test_cp8b_licensed_is_restriction_not_authorization() -> None:
    """Seeded licensed rows remain listable, but locators are redacted for Operator."""
    _login("operator")
    pub = client.get(f"/api/v1/publications/{SEEDED_LICENSED}")
    assert pub.status_code == 200, pub.text
    assert pub.json()["access_classification"] == "licensed"

    revs = client.get(f"/api/v1/publications/{SEEDED_LICENSED}/revisions")
    assert revs.status_code == 200, revs.text
    assert revs.json()
    for rev in revs.json():
        assert rev["storage_uri"] == ""
        assert rev["storage_object_key"] == ""

    # Operator still cannot archive / reclassify merely because the row is licensed.
    _denied(client.post(f"/api/v1/publications/{SEEDED_LICENSED}/archive"), allow={403})
    _denied(
        client.post(
            f"/api/v1/publications/{SEEDED_LICENSED}/access-classification",
            json={"access_classification": "public"},
        ),
        allow={403},
    )


def test_cp8b_admin_can_see_licensed_locators() -> None:
    _login("admin")
    _switch(EAST_ORG, EAST_SITE)
    revs = client.get(f"/api/v1/publications/{SEEDED_LICENSED}/revisions")
    assert revs.status_code == 200, revs.text
    assert any(r.get("storage_uri") for r in revs.json())


def test_cp8b_operator_cannot_activate_on_create_or_set_protected_class() -> None:
    _login("operator")
    suffix = uuid.uuid4().hex[:8].upper()
    denied_activate = client.post(
        "/api/v1/publications",
        json={
            "publication_type_code": "SB",
            "title": f"CP8B Act {suffix}",
            "publication_number": f"CP8B-A-{suffix}",
            "revision_number": "Rev 01",
            "activate_revision": True,
            "access_classification": "internal",
            "storage": {"kind": "none"},
        },
    )
    _denied(denied_activate, allow={403})

    denied_class = client.post(
        "/api/v1/publications",
        json={
            "publication_type_code": "SB",
            "title": f"CP8B Lic {suffix}",
            "publication_number": f"CP8B-L-{suffix}",
            "access_classification": "licensed",
            "storage": {"kind": "none"},
        },
    )
    _denied(denied_class, allow={403})

    denied_restricted = client.post(
        "/api/v1/publications",
        json={
            "publication_type_code": "SB",
            "title": f"CP8B Res {suffix}",
            "publication_number": f"CP8B-R-{suffix}",
            "access_classification": "restricted",
            "storage": {"kind": "none"},
        },
    )
    _denied(denied_restricted, allow={403})


def test_cp8b_generic_operator_not_publication_superuser() -> None:
    assert not has_permissions("Operator", ("publication.admin",))
    assert has_permissions("Operator", ("publication.manage",))
    _login("operator")
    suffix = uuid.uuid4().hex[:8].upper()
    created = client.post(
        "/api/v1/publications",
        json={
            "publication_type_code": "SB",
            "title": f"CP8B Draft {suffix}",
            "publication_number": f"CP8B-D-{suffix}",
            "revision_number": "Rev 01",
            "activate_revision": False,
            "access_classification": "internal",
            "storage": {"kind": "external_url", "uri": "https://example.invalid/op-draft"},
        },
    )
    assert created.status_code == 201, created.text
    pub_id = created.json()["id"]
    assert created.json()["current_revision_id"] is None
    revs = client.get(f"/api/v1/publications/{pub_id}/revisions").json()
    assert revs[0]["status"] == "draft"
    # Internal classification: locator visible to manage (not protected class).
    assert revs[0]["storage_uri"] == "https://example.invalid/op-draft"
    _denied(client.post(f"/api/v1/publications/{pub_id}/revisions/{revs[0]['id']}/activate"), allow={403})


def test_cp8b_administrator_least_privilege_no_wildcard() -> None:
    admin_perms = PERMISSIONS_BY_ROLE[Role.ADMINISTRATOR]
    assert "*" not in admin_perms
    assert "publication.admin" in admin_perms
    # Explicit grant — not an unbounded publication superuser via wildcard.
    assert has_permissions("Administrator", ("publication.admin",))


def test_cp8b_protected_revision_locators_cross_tenant() -> None:
    west = _create_west_publication(access_classification="licensed")
    _login("operator")
    _switch(EAST_ORG, EAST_SITE)
    _denied(client.get(f"/api/v1/publications/{west['id']}/revisions"), allow={404})


def test_cp8b_mass_assignment_lifecycle_fields_ignored() -> None:
    _login("operator")
    suffix = uuid.uuid4().hex[:8].upper()
    created = client.post(
        "/api/v1/publications",
        json={
            "publication_type_code": "SB",
            "title": f"CP8B Mass {suffix}",
            "publication_number": f"CP8B-M-{suffix}",
            "access_classification": "internal",
            "status": "archived",
            "current_revision_id": "rev-forged",
            "storage": {"kind": "none"},
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["status"] == "active"
    assert body["current_revision_id"] is None

    patched = client.patch(
        f"/api/v1/publications/{body['id']}",
        json={
            "description": "ok metadata",
            "status": "archived",
            "access_classification": "licensed",
            "organization_id": WEST_ORG,
        },
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["status"] == "active"
    assert patched.json()["access_classification"] == "internal"
    assert patched.json()["organization_id"] == EAST_ORG
    assert patched.json()["description"] == "ok metadata"


def test_cp8b_same_org_legitimate_workflow() -> None:
    _login("operator")
    suffix = uuid.uuid4().hex[:8].upper()
    created = client.post(
        "/api/v1/publications",
        json={
            "publication_type_code": "SB",
            "title": f"CP8B OK {suffix}",
            "publication_number": f"CP8B-OK-{suffix}",
            "revision_number": "Rev 01",
            "activate_revision": False,
            "access_classification": "internal",
            "storage": {"kind": "none"},
        },
    )
    assert created.status_code == 201, created.text
    pub_id = created.json()["id"]
    draft = client.get(f"/api/v1/publications/{pub_id}/revisions").json()[0]

    _login("admin")
    _switch(EAST_ORG, EAST_SITE)
    activated = client.post(f"/api/v1/publications/{pub_id}/revisions/{draft['id']}/activate")
    assert activated.status_code == 200, activated.text
    assert activated.json()["status"] == "current"
    classified = client.post(
        f"/api/v1/publications/{pub_id}/access-classification",
        json={"access_classification": "public"},
    )
    assert classified.status_code == 200, classified.text
    assert classified.json()["access_classification"] == "public"

    _login("operator")
    assert client.get(f"/api/v1/publications/{pub_id}").json()["current_revision_number"] == "Rev 01"


def test_cp8b_blank_workspace_fails_closed() -> None:
    _login("operator")
    sid = client.cookies.get(settings.session_cookie_name)
    assert sid
    record = session_store.get(sid)
    assert record is not None
    record["organization_id"] = ""
    record["site_id"] = ""
    session_store.save(sid, record)
    _denied(
        client.post(
            "/api/v1/publications",
            json={
                "publication_type_code": "SB",
                "title": "no workspace",
                "publication_number": f"CP8B-NW-{uuid.uuid4().hex[:8].upper()}",
            },
        ),
        allow={400, 403},
    )
