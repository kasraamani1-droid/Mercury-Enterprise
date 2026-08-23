"""AVIOPEC Alpha foundation: tenant isolation, facilities, aircraft, permissions, events."""

from __future__ import annotations

import uuid

from conftest import TEST_AUTH_PASSWORD
from fastapi.testclient import TestClient

from app.aviopec.workflow import (
    ASSIGNED,
    AWAITING_INSPECTION,
    CANCELLED,
    CLOSED,
    IN_WORK,
    OPEN,
    REJECTED,
    REWORK,
    IllegalFindingTransition,
    transition_finding_status,
)
from app.main import app

client = TestClient(app)


def login_as(operator: str):
    response = client.post("/api/v1/auth/login", json={"operator": operator, "password": TEST_AUTH_PASSWORD})
    assert response.status_code == 200, response.text
    return response.json()


def test_organization_isolation_operator_cannot_see_west():
    login_as("operator")
    listed = client.get("/api/v1/aviopec/organizations")
    assert listed.status_code == 200, listed.text
    ids = {item["organization_id"] for item in listed.json()}
    assert "org-aviation-east" in ids
    assert "org-aviation-west" not in ids

    hidden = client.get("/api/v1/aviopec/organizations/org-aviation-west")
    assert hidden.status_code == 404


def test_facility_belongs_to_organization():
    login_as("operator")
    east = client.get("/api/v1/aviopec/facilities/site-cyul")
    assert east.status_code == 200, east.text
    body = east.json()
    assert body["organization_id"] == "org-aviation-east"
    assert body["facility_id"] == "site-cyul"
    assert body["airport_code"]

    listed = client.get("/api/v1/aviopec/facilities")
    assert listed.status_code == 200
    org_ids = {item["organization_id"] for item in listed.json()}
    assert org_ids == {"org-aviation-east"}

    west = client.get("/api/v1/aviopec/facilities/site-cyvr")
    assert west.status_code == 404

    denied = client.get("/api/v1/aviopec/facilities", params={"organization_id": "org-aviation-west"})
    assert denied.status_code == 403


def test_aircraft_belongs_to_organization_cross_tenant_denied():
    login_as("operator")
    east_list = client.get("/api/v1/aviopec/aircraft")
    assert east_list.status_code == 200, east_list.text
    assert east_list.json()
    east_ac = east_list.json()[0]
    assert east_ac["organization_id"] == "org-aviation-east"
    visible = client.get(f"/api/v1/aviopec/aircraft/{east_ac['id']}")
    assert visible.status_code == 200

    login_as("admin")
    switched = client.post(
        "/api/v1/auth/context",
        json={"organization_id": "org-aviation-west", "site_id": "site-cyvr"},
    )
    assert switched.status_code == 200, switched.text
    model_id = client.get("/api/v1/fleet/models").json()[0]["id"]
    suffix = uuid.uuid4().hex[:6].upper()
    created = client.post(
        "/api/v1/aviopec/aircraft",
        json={
            "model_id": model_id,
            "serial_number": f"WEST-{suffix}",
            "registration_mark": f"C-GW{suffix[:3]}",
            "facility_id": "site-cyvr",
            "current_location": "YVR Bay 1",
            "total_time": 12.5,
            "total_cycles": 8,
        },
    )
    assert created.status_code == 201, created.text
    west_id = created.json()["id"]
    assert created.json()["organization_id"] == "org-aviation-west"
    assert created.json()["facility_id"] == "site-cyvr"

    login_as("operator")
    cross = client.get(f"/api/v1/aviopec/aircraft/{west_id}")
    assert cross.status_code == 404
    listed = client.get("/api/v1/aviopec/aircraft")
    assert listed.status_code == 200
    assert west_id not in {row["id"] for row in listed.json()}
    query = client.get("/api/v1/aviopec/aircraft", params={"organization_id": "org-aviation-west"})
    assert query.status_code == 403


def test_permission_checks_enforced():
    login_as("viewer")
    perms = client.get("/api/v1/aviopec/permissions")
    assert perms.status_code == 200
    granted = set(perms.json()["permissions"])
    assert "aircraft.view" in granted
    assert "finding.view" in granted
    assert "aircraft.create" not in granted
    assert "facility.manage" not in granted
    assert "organization.manage" not in granted
    assert "user.manage" not in granted

    model_id = client.get("/api/v1/fleet/models").json()[0]["id"]
    denied_ac = client.post(
        "/api/v1/aviopec/aircraft",
        json={"model_id": model_id, "serial_number": "NOPE-1"},
    )
    assert denied_ac.status_code == 403
    denied_fac = client.post(
        "/api/v1/aviopec/facilities",
        json={"name": "Blocked Hangar", "code": "BLK1", "airport_code": "CYUL"},
    )
    assert denied_fac.status_code == 403
    denied_org = client.post(
        "/api/v1/aviopec/organizations",
        json={"name": "Blocked Org", "code": "BLKORG"},
    )
    assert denied_org.status_code == 403
    denied_user = client.post(
        "/api/v1/aviopec/users",
        json={
            "username": "blockeduser1",
            "password": "enterprise-user-password",
            "first_name": "No",
            "last_name": "Access",
        },
    )
    assert denied_user.status_code == 403

    login_as("operator")
    op_perms = set(client.get("/api/v1/aviopec/permissions").json()["permissions"])
    assert "aircraft.create" in op_perms
    assert "facility.manage" in op_perms
    assert "organization.manage" not in op_perms
    assert "user.manage" not in op_perms
    assert client.post(
        "/api/v1/aviopec/users",
        json={
            "username": "opcannot1",
            "password": "enterprise-user-password",
            "first_name": "Op",
            "last_name": "Cannot",
        },
    ).status_code == 403

    login_as("reviewer")
    rev = set(client.get("/api/v1/aviopec/permissions").json()["permissions"])
    assert "inspection.accept" in rev
    assert "inspection.reject" in rev
    assert "finding.close" in rev
    assert "audit.view" in rev
    assert "aircraft.create" not in rev


def test_admin_creates_org_facility_user_and_events_are_append_only():
    login_as("admin")
    token = uuid.uuid4().hex[:6].upper()
    org = client.post(
        "/api/v1/aviopec/organizations",
        json={
            "name": f"AVIOPEC Isolation {token}",
            "code": f"AI{token[:4]}",
            "organization_id": f"org-avp-{token.lower()}",
            "organization_type": "mro",
            "country": "CA",
            "legal_name": f"AVIOPEC Isolation {token} Inc.",
        },
    )
    assert org.status_code == 201, org.text
    org_id = org.json()["organization_id"]
    assert org.json()["organization_type"] == "mro"

    switched = client.post(
        "/api/v1/auth/context",
        json={"organization_id": org_id, "site_id": "site-cyul"},
    )
    # New org has no sites yet; context switch to a foreign site should fail.
    assert switched.status_code in {400, 403, 404, 409, 500}

    fac = client.post(
        "/api/v1/aviopec/facilities",
        json={
            "organization_id": org_id,
            "name": "YUL Maintenance Centre",
            "code": "YULMC",
            "facility_id": f"fac-{token.lower()}",
            "airport_code": "CYUL",
            "city": "Montréal",
            "country": "CA",
            "timezone": "America/Toronto",
        },
    )
    assert fac.status_code == 201, fac.text
    assert fac.json()["organization_id"] == org_id
    facility_id = fac.json()["facility_id"]

    ctx = client.post(
        "/api/v1/auth/context",
        json={"organization_id": org_id, "site_id": facility_id},
    )
    assert ctx.status_code == 200, ctx.text

    user = client.post(
        "/api/v1/aviopec/users",
        json={
            "username": f"tech{token.lower()}",
            "password": "enterprise-user-password",
            "first_name": "Taylor",
            "last_name": "Technician",
            "employee_number": f"E-{token}",
            "job_title": "AME",
            "primary_facility_id": facility_id,
            "membership_role": "Operator",
        },
    )
    assert user.status_code == 201, user.text
    assert user.json()["organization_id"] == org_id
    user_id = user.json()["id"]

    events = client.get("/api/v1/aviopec/events", params={"organization_id": org_id, "limit": 50})
    assert events.status_code == 200, events.text
    types = {item["event_type"] for item in events.json()}
    assert "ORGANIZATION_CREATED" in types
    assert "FACILITY_CREATED" in types
    assert "USER_CREATED" in types
    for item in events.json():
        assert item["organization_id"] == org_id

    assert client.delete("/api/v1/aviopec/events").status_code in {404, 405, 422}
    assert client.patch("/api/v1/aviopec/events", json={"event_type": "TAMPER"}).status_code in {404, 405, 422}

    login_as("operator")
    assert client.get(f"/api/v1/aviopec/organizations/{org_id}").status_code == 404
    assert client.get(f"/api/v1/aviopec/facilities/{facility_id}").status_code == 404
    assert client.get(f"/api/v1/aviopec/users/{user_id}").status_code == 404
    assert client.get("/api/v1/aviopec/events", params={"organization_id": org_id}).status_code == 403


def test_finding_state_machine_enforces_official_transitions():
    assigned = transition_finding_status(OPEN, ASSIGNED)
    assert assigned.to_status == ASSIGNED
    assert assigned.event_type == "FINDING_ASSIGNED"

    in_work = transition_finding_status(ASSIGNED, IN_WORK)
    assert in_work.to_status == IN_WORK

    waiting = transition_finding_status(IN_WORK, AWAITING_INSPECTION)
    assert waiting.to_status == AWAITING_INSPECTION

    rejected = transition_finding_status(AWAITING_INSPECTION, REJECTED)
    assert rejected.to_status == REJECTED

    rework = transition_finding_status(REJECTED, REWORK)
    assert rework.to_status == REWORK
    assert rework.event_type == "REWORK_STARTED"

    waiting2 = transition_finding_status(REWORK, AWAITING_INSPECTION)
    assert waiting2.to_status == AWAITING_INSPECTION
    assert waiting2.event_type == "REWORK_COMPLETED"

    try:
        transition_finding_status(AWAITING_INSPECTION, CLOSED, inspection_accepted=False)
        raise AssertionError("CLOSED without inspection acceptance must fail")
    except IllegalFindingTransition:
        pass

    closed = transition_finding_status(AWAITING_INSPECTION, CLOSED, inspection_accepted=True)
    assert closed.to_status == CLOSED
    assert closed.event_type == "FINDING_CLOSED"

    try:
        transition_finding_status(OPEN, CLOSED)
        raise AssertionError("OPEN → CLOSED must fail")
    except IllegalFindingTransition:
        pass

    try:
        transition_finding_status(CLOSED, OPEN)
        raise AssertionError("CLOSED is terminal")
    except IllegalFindingTransition:
        pass

    cancelled = transition_finding_status(OPEN, CANCELLED)
    assert cancelled.to_status == CANCELLED
