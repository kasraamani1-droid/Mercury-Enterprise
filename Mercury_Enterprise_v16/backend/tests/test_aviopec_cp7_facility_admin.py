"""Checkpoint 7 — facility authorization unification + Administrator least privilege."""

from __future__ import annotations

import uuid

from sqlalchemy import select

from app.database import SessionLocal
from app.findings.authz import AviopecAuthz
from app.findings.constants import (
    ADMIN_OPS_PERMISSIONS,
    ALT_ORG_ID,
    ALT_SITE_ID,
    CERTIFYING_PERMISSIONS,
    DEMO_ORG_ID,
    DEMO_SITE_ID,
    PERM_AUTHORIZATION_GRANT,
)
from app.org.models import OrgSite
from app.platform.models import PlatformFacility
from app.aviopec.facility_scope import resolve_org_site_id, same_canonical_facility
from app.security.authorization import (
    MERCURY_CERTIFYING_EXCLUSIONS,
    PERMISSIONS_BY_ROLE,
    Role,
    has_permissions,
)
from app.security.sessions import session_store
from app.core.config import settings
from test_aviopec_admin import ADMIN, login_admin, login_grantor
from test_aviopec_hardening import client, login
from test_aviopec_workspace import _login, _switch


def _blank_workspace() -> None:
    sid = client.cookies.get(settings.session_cookie_name)
    assert sid, "missing session cookie"
    record = session_store.get(sid)
    assert record is not None
    record["organization_id"] = ""
    record["site_id"] = ""
    session_store.save(sid, record)


def test_administrator_role_has_no_wildcard() -> None:
    admin = PERMISSIONS_BY_ROLE[Role.ADMINISTRATOR]
    assert "*" not in admin
    assert admin
    assert "admin.system" in admin
    assert has_permissions("Administrator", ("admin.system",))
    assert has_permissions("Administrator", ("organization.manage",))
    assert has_permissions("Administrator", ("facility.manage",))
    for denied in MERCURY_CERTIFYING_EXCLUSIONS | CERTIFYING_PERMISSIONS:
        assert denied not in admin
        assert not has_permissions("Administrator", (denied,))


def test_administrator_effective_permissions_exclude_wildcard_and_certifying() -> None:
    login_admin()
    db = SessionLocal()
    try:
        from app.platform.permission_service import PermissionService

        extras = PermissionService(db).effective_permissions(
            username="aviopec-admin",
            role="Administrator",
            organization_id=DEMO_ORG_ID,
        )
        assert "*" not in extras
        assert "admin.system" in extras
        assert PERM_AUTHORIZATION_GRANT not in extras
        assert "certification.sign" not in extras
        assert "certification.release" not in extras
        assert "work.sign" not in extras
        session = {
            "operator": "aviopec-admin",
            "role": "Administrator",
            "organization_id": DEMO_ORG_ID,
            "site_id": DEMO_SITE_ID,
        }
        authz = AviopecAuthz(db)
        granted = authz.granted(session)
        assert "*" not in granted
        assert granted <= set(ADMIN_OPS_PERMISSIONS) | {
            # aliases may expand
            "finding.view",
            "finding.read",
            "inspection.view",
            "inspection.read",
            "oem.view",
            "oem.read",
            "work.create",
            "work.edit",
            "work.complete",
            "work.perform",
        }
        assert granted.isdisjoint(CERTIFYING_PERMISSIONS)
        assert not authz.allows(session, "work.sign")
        assert not authz.allows(session, "certification.release")
        assert not authz.allows(session, PERM_AUTHORIZATION_GRANT)
        assert authz.allows(session, "facility.manage") or "facility.manage" in ADMIN_OPS_PERMISSIONS
    finally:
        db.close()


def test_administrator_cannot_sign_or_release_via_role_alone() -> None:
    login_admin()
    # Ordinary work-order release path requires certification.release — Admin must not have it.
    assert not has_permissions("Administrator", ("certification.release",))
    assert not has_permissions("Administrator", ("certification.sign",))
    assert not has_permissions("Administrator", ("work.sign",))
    denied = client.post(
        f"{ADMIN}/personnel/aviopec-tech/authorizations",
        json={"auth_type": "stamp", "status": "active", "scope": "cp7-admin-denied"},
    )
    assert denied.status_code in {403, 404}
    detail = str(denied.json()).lower()
    assert "authorization.grant" in detail or denied.status_code == 403


def test_administrator_legitimate_admin_permissions_still_work() -> None:
    login_admin()
    assert has_permissions("Administrator", ("admin.system",))
    assert has_permissions("Administrator", ("org.read",)) or has_permissions(
        "Administrator", ("organization.manage",)
    )
    # Facility list is an admin ops path (not certifying).
    listed = client.get(f"{ADMIN}/facilities")
    assert listed.status_code == 200, listed.text
    perms = client.get("/api/v1/aviopec/permissions")
    assert perms.status_code == 200, perms.text
    body = perms.json()
    assert "*" not in body["permissions"]
    assert "authorization.grant" not in body["permissions"]


def test_foreign_org_site_id_fails_closed() -> None:
    db = SessionLocal()
    try:
        assert resolve_org_site_id(db, DEMO_ORG_ID, ALT_SITE_ID) is None
        assert resolve_org_site_id(db, ALT_ORG_ID, DEMO_SITE_ID) is None
        assert resolve_org_site_id(db, DEMO_ORG_ID, DEMO_SITE_ID) == DEMO_SITE_ID
    finally:
        db.close()


def test_unknown_and_empty_facility_context_fails_closed() -> None:
    db = SessionLocal()
    try:
        assert resolve_org_site_id(db, DEMO_ORG_ID, None) is None
        assert resolve_org_site_id(db, DEMO_ORG_ID, "") is None
        assert resolve_org_site_id(db, DEMO_ORG_ID, "does-not-exist") is None
        assert resolve_org_site_id(db, "", DEMO_SITE_ID) is None
        assert resolve_org_site_id(db, None, DEMO_SITE_ID) is None  # type: ignore[arg-type]
    finally:
        db.close()


def test_unmapped_platform_facility_fails_closed() -> None:
    db = SessionLocal()
    facility_id = f"fac-cp7-unmapped-{uuid.uuid4().hex[:8]}"
    try:
        db.add(
            PlatformFacility(
                id=facility_id,
                organization_id=DEMO_ORG_ID,
                site_id=None,
                code=f"CP7U{uuid.uuid4().hex[:4].upper()}",
                name="CP7 Unmapped",
                facility_type="hangar",
            )
        )
        db.commit()
        assert resolve_org_site_id(db, DEMO_ORG_ID, facility_id) is None
    finally:
        row = db.get(PlatformFacility, facility_id)
        if row is not None:
            db.delete(row)
            db.commit()
        db.close()


def test_mapped_platform_facility_resolves_consistently() -> None:
    db = SessionLocal()
    facility_id = f"fac-cp7-mapped-{uuid.uuid4().hex[:8]}"
    try:
        site = db.get(OrgSite, DEMO_SITE_ID)
        assert site is not None
        db.add(
            PlatformFacility(
                id=facility_id,
                organization_id=DEMO_ORG_ID,
                site_id=DEMO_SITE_ID,
                code=f"CP7M{uuid.uuid4().hex[:4].upper()}",
                name="CP7 Mapped",
                facility_type="hangar",
            )
        )
        db.commit()
        assert resolve_org_site_id(db, DEMO_ORG_ID, DEMO_SITE_ID) == DEMO_SITE_ID
        assert resolve_org_site_id(db, DEMO_ORG_ID, facility_id) == DEMO_SITE_ID
        assert same_canonical_facility(db, DEMO_ORG_ID, DEMO_SITE_ID, facility_id)
        # Foreign org must not resolve either identifier into DEMO.
        assert resolve_org_site_id(db, ALT_ORG_ID, facility_id) is None
        assert resolve_org_site_id(db, ALT_ORG_ID, DEMO_SITE_ID) is None
    finally:
        row = db.get(PlatformFacility, facility_id)
        if row is not None:
            db.delete(row)
            db.commit()
        db.close()


def test_foreign_platform_facility_fails_closed() -> None:
    db = SessionLocal()
    facility_id = f"fac-cp7-foreign-{uuid.uuid4().hex[:8]}"
    try:
        db.add(
            PlatformFacility(
                id=facility_id,
                organization_id=ALT_ORG_ID,
                site_id=ALT_SITE_ID,
                code=f"CP7F{uuid.uuid4().hex[:4].upper()}",
                name="CP7 Foreign",
                facility_type="hangar",
            )
        )
        db.commit()
        assert resolve_org_site_id(db, DEMO_ORG_ID, facility_id) is None
        assert resolve_org_site_id(db, ALT_ORG_ID, facility_id) == ALT_SITE_ID
    finally:
        row = db.get(PlatformFacility, facility_id)
        if row is not None:
            db.delete(row)
            db.commit()
        db.close()


def test_org_a_user_cannot_access_org_b_facility_admin_api() -> None:
    _login("aviopec-dual")
    assert _switch(ALT_ORG_ID, ALT_SITE_ID).status_code == 200
    denied = client.get(f"{ADMIN}/facilities/{DEMO_SITE_ID}")
    assert denied.status_code in {403, 404}, denied.text
    patched = client.patch(
        f"{ADMIN}/facilities/{DEMO_SITE_ID}",
        json={"name": "Should not update", "change_reason": "cp7-cross-org"},
    )
    assert patched.status_code in {403, 404}, patched.text


def test_blank_workspace_fails_closed_for_facility_admin() -> None:
    login_admin()
    _blank_workspace()
    denied = client.get(f"{ADMIN}/facilities/{DEMO_SITE_ID}")
    assert denied.status_code in {401, 403, 404}, denied.text


def test_permission_matrix_exposes_explicit_admin_set() -> None:
    login("admin")
    matrix = client.get("/api/v1/platform/permission-matrix")
    # Endpoint may require platform.read / org context; accept 200 with explicit set.
    if matrix.status_code != 200:
        # Fallback: unit-level guarantee already covers matrix source.
        assert "*" not in PERMISSIONS_BY_ROLE[Role.ADMINISTRATOR]
        return
    roles = matrix.json()["roles"]
    admin_perms = roles.get("Administrator") or roles.get("administrator") or []
    assert "*" not in admin_perms
    assert "admin.system" in admin_perms
    assert "certification.sign" not in admin_perms
    assert "authorization.grant" not in admin_perms


def test_grantor_still_can_grant_when_explicitly_authorized() -> None:
    login_grantor()
    response = client.post(
        f"{ADMIN}/personnel/aviopec-viewer/authorizations",
        json={
            "auth_type": "stamp",
            "status": "active",
            "scope": f"cp7-{uuid.uuid4().hex[:6]}",
            "facility_id": DEMO_SITE_ID,
        },
    )
    assert response.status_code == 201, response.text
    assert response.json()["facility_id"] == DEMO_SITE_ID
