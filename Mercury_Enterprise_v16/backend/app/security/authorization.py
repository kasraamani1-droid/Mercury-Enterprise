from __future__ import annotations

from enum import StrEnum


class Role(StrEnum):
    ADMINISTRATOR = "Administrator"
    OPERATOR = "Operator"
    REVIEWER = "Reviewer"
    VIEWER = "Viewer"


# Aviation personas map onto session roles + fine-grained permissions (see docs/RBAC.md).
AVIATION_PERSONAS = (
    "technician",
    "store",
    "planner",
    "inspector",
    "aca",
    "engineering",
    "reliability",
    "qa",
    "purchasing",
    "finance",
    "supervisor",
    "manager",
    "administrator",
)

# Aviation / controlled-record permissions never implied by Administrator.
# Includes Mercury-legacy names beyond AVIOPEC CERTIFYING_PERMISSIONS.
MERCURY_CERTIFYING_EXCLUSIONS: frozenset[str] = frozenset(
    {
        "certification.sign",
        "certification.release",
        "work.sign",
        "inspection.accept",
        "inspection.reject",
        "technical_record.amend",
        "authorization.grant",
        "signature.create",
        "inspector.approve",
        "maintenance.certify",
    }
)

# Platform-admin extras that were previously only reachable via Administrator "*".
ADMINISTRATOR_EXTRA_PERMISSIONS: frozenset[str] = frozenset(
    {
        "admin.system",
        "organization.manage",
        "user.manage",
        "user.create",
        "facility.manage",
        "publication.admin",
        "approval.review",
        "audit.read",
        "store.manage",
        "finding.close",
        "finding.reopen",
        "aircraft.view",
        "aircraft.create",
        "aircraft.edit",
    }
)

PERMISSIONS_BY_ROLE: dict[Role, set[str]] = {
    # Populated by _apply_administrator_least_privilege() after AVIOPEC grants merge.
    Role.ADMINISTRATOR: set(),
    Role.OPERATOR: {
        "incident.create",
        "incident.update",
        "incident.event",
        "incident.evidence",
        "incident.read",
        "approval.request",
        "alerts.ack",
        "alerts.read",
        "reports.read",
        "connectors.read",
        "connectors.manage",
        "decisions.read",
        "decisions.review",
        "dashboard.read",
        "platform.read",
        "ops.read",
        "ops.coordinate",
        "org.read",
        "fleet.read",
        "fleet.manage",
        "component.read",
        "component.manage",
        "configuration.read",
        "configuration.manage",
        "publication.read",
        "publication.manage",
        "personnel.read",
        "personnel.manage",
        "maintenance.read",
        "maintenance.manage",
        "certification.sign",
        "logbook.read",
        "signature.create",
        "task.read",
        "task.manage",
        "work_order.read",
        "work_order.manage",
        "work_order.execute",
        "store.read",
        "planner.read",
        "planning.read",
        "planning.manage",
        "logistics.read",
        "logistics.manage",
        "logistics.stores",
        "logistics.purchase",
        "logistics.tools",
        "logistics.finance",
        "platform.manage",
        "marketplace.read",
        "marketplace.manage",
        "oem.read",
        "oem.view",
        "oem.manage",
        "technical_reference.view",
        "technical_reference.link",
        "authority.read",
        "fabric.read",
        "fabric.manage",
        "ecosystem.read",
        "ecosystem.manage",
        "connect.read",
        "connect.manage",
        "network.read",
        "network.manage",
        "twin.read",
        "twin.manage",
        "plugins.read",
        "plugins.manage",
        "event_fabric.read",
        "event_fabric.manage",
        "finding.read",
        "finding.create",
        "finding.edit",
        "finding.assign",
        "finding.change_priority",
        "finding.close",
        "work.perform",
        "work.edit",
        "work.sign",
        "inspection.submit",
        "technical_record.view",
        "technical_record.export",
        "timeline.view",
        "organization.manage",
        "facility.manage",
        "user.create",
        "user.manage",
        "aircraft.create",
        "aircraft.edit",
    },
    Role.REVIEWER: {
        "approval.review",
        "alerts.ack",
        "alerts.read",
        "audit.read",
        "reports.read",
        "connectors.read",
        "decisions.read",
        "decisions.review",
        "incident.read",
        "dashboard.read",
        "platform.read",
        "org.read",
        "fleet.read",
        "component.read",
        "configuration.read",
        "publication.read",
        "personnel.read",
        "maintenance.read",
        "certification.sign",
        "certification.release",
        "logbook.read",
        "signature.create",
        "task.read",
        "work_order.read",
        "work_order.execute",
        "inspector.approve",
        "engineering.read",
        "qa.read",
        "planning.read",
        "logistics.read",
        "logistics.tools",
        "marketplace.read",
        "oem.read",
        "oem.view",
        "technical_reference.view",
        "authority.read",
        "fabric.read",
        "ecosystem.read",
        "connect.read",
        "network.read",
        "twin.read",
        "plugins.read",
        "event_fabric.read",
        "finding.read",
        "inspection.submit",
        "inspection.accept",
        "inspection.reject",
        "inspection.read",
        "technical_record.view",
        "timeline.view",
        "audit.view",
    },
    Role.VIEWER: {
        "reports.read",
        "connectors.read",
        "decisions.read",
        "incident.read",
        "alerts.read",
        "dashboard.read",
        "platform.read",
        "org.read",
        "fleet.read",
        "component.read",
        "configuration.read",
        "publication.read",
        "personnel.read",
        "maintenance.read",
        "logbook.read",
        "task.read",
        "work_order.read",
        "store.read",
        "planner.read",
        "planning.read",
        "engineering.read",
        "logistics.read",
        "marketplace.read",
        "oem.read",
        "oem.view",
        "technical_reference.view",
        "authority.read",
        "fabric.read",
        "ecosystem.read",
        "connect.read",
        "network.read",
        "twin.read",
        "plugins.read",
        "event_fabric.read",
        "finding.read",
        "technical_record.view",
        "timeline.view",
    },
}

# Persona → recommended permissions (documentation + future override engine).
PERSONA_PERMISSIONS: dict[str, set[str]] = {
    "technician": {
        "publication.read",
        "component.read",
        "configuration.read",
        "fleet.read",
        "task.read",
        "task.manage",
        "maintenance.read",
        "maintenance.manage",
        "work_order.read",
        "work_order.execute",
        "certification.sign",
        "signature.create",
        "logbook.read",
        "logistics.read",
        "oem.read",
        "oem.view",
        "technical_reference.view",
        "finding.read",
        "finding.create",
        "finding.edit",
        "work.perform",
        "work.edit",
        "work.sign",
        "inspection.submit",
        "technical_record.view",
        "timeline.view",
    },
    "store": {
        "publication.read",
        "component.read",
        "store.read",
        "fleet.read",
        "work_order.read",
        "logistics.read",
        "logistics.stores",
        "logistics.tools",
    },
    "planner": {
        "publication.read",
        "planner.read",
        "planning.read",
        "planning.manage",
        "fleet.read",
        "maintenance.read",
        "task.read",
        "work_order.read",
        "work_order.manage",
        "logistics.read",
    },
    "supervisor": {
        "publication.read",
        "fleet.read",
        "maintenance.read",
        "work_order.read",
        "work_order.manage",
        "logistics.read",
        "logistics.manage",
        "logistics.stores",
        "finding.read",
        "finding.create",
        "finding.assign",
        "finding.change_priority",
        "finding.close",
        "work.perform",
        "timeline.view",
    },
    "manager": {
        "publication.read",
        "fleet.read",
        "planning.read",
        "work_order.read",
        "logistics.read",
        "logistics.manage",
        "logistics.purchase",
        "logistics.finance",
    },
    "purchasing": {
        "publication.read",
        "fleet.read",
        "logistics.read",
        "logistics.purchase",
    },
    "finance": {
        "publication.read",
        "logistics.read",
        "logistics.finance",
        "logistics.purchase",
    },
    "maintenance_control": {
        "planning.read",
        "planning.manage",
        "fleet.read",
        "maintenance.read",
        "work_order.read",
        "work_order.manage",
        "publication.read",
    },
    "inspector": {
        "publication.read",
        "maintenance.read",
        "certification.sign",
        "inspector.approve",
        "signature.create",
        "logbook.read",
        "audit.read",
        "task.read",
        "work_order.read",
        "work_order.execute",
        "finding.read",
        "inspection.read",
        "inspection.accept",
        "inspection.reject",
        "technical_record.view",
        "timeline.view",
        "audit.view",
    },
    "aca": {
        "publication.read",
        "certification.sign",
        "certification.release",
        "signature.create",
        "logbook.read",
        "maintenance.read",
        "task.read",
        "work_order.read",
        "work_order.execute",
    },
    "engineering": {
        "publication.read",
        "engineering.read",
        "configuration.read",
        "component.read",
        "fleet.read",
        "logistics.read",
    },
    "reliability": {"publication.read", "fleet.read", "component.read", "maintenance.read", "qa.read", "logistics.read"},
    "qa": {
        "qa.read",
        "audit.read",
        "publication.read",
        "maintenance.read",
        "logbook.read",
        "certification.sign",
        "logistics.read",
    },
    # Populated with Administrator least-privilege set (never "*").
    "administrator": set(),
}


def parse_role(value: str | None) -> Role:
    if not value:
        return Role.VIEWER
    normalized = value.strip().lower()
    for role in Role:
        if role.value.lower() == normalized:
            return role
    return Role.VIEWER


def has_permissions(role_value: str | None, required: tuple[str, ...]) -> bool:
    role = parse_role(role_value)
    granted = PERMISSIONS_BY_ROLE.get(role, set())
    # CP7: "*" is not a permission and never short-circuits authorization.
    return all(permission in granted for permission in required)


def persona_permissions(persona: str | None) -> set[str]:
    if not persona:
        return set()
    return set(PERSONA_PERMISSIONS.get(persona.strip().lower(), set()))


def _merge_aviopec_grants() -> None:
    """Additive AVIOPEC permission names. Job titles are not authorization."""
    from ..aviopec.permissions import GRANTS_BY_ROLE, ORGANIZATION_MANAGE, USER_MANAGE

    PERMISSIONS_BY_ROLE[Role.OPERATOR].update(GRANTS_BY_ROLE["Operator"])
    PERMISSIONS_BY_ROLE[Role.OPERATOR].difference_update(
        {ORGANIZATION_MANAGE, USER_MANAGE, "user.create", "finding.close"}
    )
    PERMISSIONS_BY_ROLE[Role.REVIEWER].update(GRANTS_BY_ROLE["Reviewer"])
    PERMISSIONS_BY_ROLE[Role.VIEWER].update(GRANTS_BY_ROLE["Viewer"])


def _apply_administrator_least_privilege() -> None:
    """Replace Administrator wildcard with an explicit non-certifying permission set.

    Cross-org platform administration uses admin.system (and related named
    permissions) on explicit privileged paths — never wildcard matching.
    Certifying authority requires personnel authorization + signer eligibility
    (CP2/CP3), not Administrator status.
    """
    from ..findings.constants import ADMIN_OPS_PERMISSIONS, CERTIFYING_PERMISSIONS

    granted: set[str] = set()
    for role in (Role.OPERATOR, Role.REVIEWER, Role.VIEWER):
        granted |= set(PERMISSIONS_BY_ROLE[role])
    granted |= set(ADMIN_OPS_PERMISSIONS)
    granted |= set(ADMINISTRATOR_EXTRA_PERMISSIONS)
    granted -= set(CERTIFYING_PERMISSIONS)
    granted -= set(MERCURY_CERTIFYING_EXCLUSIONS)
    granted.discard("*")
    PERMISSIONS_BY_ROLE[Role.ADMINISTRATOR] = granted
    PERSONA_PERMISSIONS["administrator"] = set(granted)


_merge_aviopec_grants()
_apply_administrator_least_privilege()
