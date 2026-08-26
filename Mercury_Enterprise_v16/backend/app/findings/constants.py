"""AVIOPEC finding workflow constants — statuses, transitions, permissions, events."""

from __future__ import annotations

FINDING_STATUSES = frozenset(
    {
        "OPEN",
        "ASSIGNED",
        "IN_WORK",
        "AWAITING_INSPECTION",
        "REJECTED",
        "REWORK",
        "CLOSED",
        "CANCELLED",
        "REOPENED",
    }
)

# Canonical finding transitions (must match aviopec.workflow.ALLOWED_TRANSITIONS).
# CLOSED from AWAITING_INSPECTION additionally requires inspection_accepted=True.
FINDING_TRANSITIONS: dict[str, frozenset[str]] = {
    "OPEN": frozenset({"ASSIGNED", "CANCELLED"}),
    "ASSIGNED": frozenset({"IN_WORK", "OPEN", "CANCELLED"}),
    "IN_WORK": frozenset({"AWAITING_INSPECTION", "CANCELLED"}),
    "AWAITING_INSPECTION": frozenset({"REJECTED", "CLOSED"}),
    "REJECTED": frozenset({"REWORK", "CANCELLED"}),
    "REWORK": frozenset({"AWAITING_INSPECTION", "CANCELLED"}),
    "CLOSED": frozenset({"REOPENED"}),
    "REOPENED": frozenset({"ASSIGNED", "IN_WORK", "CANCELLED"}),
    "CANCELLED": frozenset(),
}

WORK_ITEM_STATUSES = frozenset(
    {
        "OPEN",
        "ASSIGNED",
        "IN_PROGRESS",
        "BLOCKED",
        "COMPLETED",
        "AWAITING_INSPECTION",
        "REJECTED",
        "CLOSED",
    }
)

WORK_ITEM_TRANSITIONS: dict[str, frozenset[str]] = {
    "OPEN": frozenset({"ASSIGNED", "IN_PROGRESS"}),
    "ASSIGNED": frozenset({"IN_PROGRESS", "OPEN"}),
    "IN_PROGRESS": frozenset({"BLOCKED", "COMPLETED"}),
    "BLOCKED": frozenset({"IN_PROGRESS"}),
    "COMPLETED": frozenset(),  # sign-off only
    "AWAITING_INSPECTION": frozenset(),  # inspect only
    "REJECTED": frozenset({"IN_PROGRESS"}),
    "CLOSED": frozenset(),
}

INSPECTION_STATUSES = frozenset({"SUBMITTED", "ACCEPTED", "REJECTED", "CANCELLED"})

PRIORITIES = frozenset({"LOW", "NORMAL", "HIGH", "CRITICAL", "AOG"})
SEVERITIES = frozenset({"MINOR", "MAJOR", "CRITICAL"})
IMPACTS = frozenset({"NONE", "DEFERRED", "AOG", "GROUNDING", "OPERATIONAL_LIMIT"})
FINDING_SOURCES = frozenset(
    {"LINE", "HANGAR", "PILOT_REPORT", "INSPECTION", "ENGINEERING", "CUSTOMER", "OTHER"}
)

REFERENCE_TYPES = frozenset(
    {
        "AMM",
        "FIM",
        "WDM",
        "IPC",
        "SRM",
        "SB",
        "AD",
        "ENGINEERING_ORDER",
        "WORK_INSTRUCTION",
        "FTP",
        "INTERNAL_PROCEDURE",
        "CUSTOMER_DOCUMENT",
        "OTHER",
    }
)

ORGANIZATION_TYPES = (
    "OEM",
    "MRO",
    "AMO",
    "Airline",
    "Business Aviation Operator",
    "Charter Operator",
    "Maintenance Provider",
    "Other",
)

AVIOPEC_ROLES = frozenset(
    {
        "administrator",
        "manager",
        "supervisor",
        "technician",
        "inspector",
        "engineer",
        "planner",
        "readonly",
    }
)

# Granular permissions (enforced server-side). finding.view/read and
# inspection.view/read are aliases — both names are granted together.
PERM_FINDING_CREATE = "finding.create"
PERM_FINDING_EDIT = "finding.edit"
PERM_FINDING_ASSIGN = "finding.assign"
PERM_FINDING_PRIORITY = "finding.change_priority"
PERM_FINDING_CLOSE = "finding.close"
PERM_FINDING_REOPEN = "finding.reopen"
PERM_FINDING_READ = "finding.read"
PERM_FINDING_VIEW = "finding.view"
PERM_WORK_CREATE = "work.create"
PERM_WORK_PERFORM = "work.perform"
PERM_WORK_COMPLETE = "work.complete"
PERM_WORK_EDIT = "work.edit"
PERM_WORK_SIGN = "work.sign"
PERM_REFERENCE_ADD = "reference.add"
PERM_ATTACHMENT_ADD = "attachment.add"
PERM_INSPECTION_SUBMIT = "inspection.submit"
PERM_INSPECTION_ACCEPT = "inspection.accept"
PERM_INSPECTION_REJECT = "inspection.reject"
PERM_INSPECTION_READ = "inspection.read"
PERM_INSPECTION_VIEW = "inspection.view"
PERM_RECORD_VIEW = "technical_record.view"
PERM_RECORD_EXPORT = "technical_record.export"
PERM_RECORD_AMEND = "technical_record.amend"
PERM_TIMELINE_VIEW = "timeline.view"
PERM_AUDIT_VIEW = "audit.view"
PERM_OEM_VIEW = "oem.view"
PERM_OEM_READ = "oem.read"
PERM_OEM_MANAGE = "oem.manage"
PERM_TECH_REF_VIEW = "technical_reference.view"
PERM_TECH_REF_LINK = "technical_reference.link"
PERM_AUTHORIZATION_GRANT = "authorization.grant"

PERMISSION_ALIASES: dict[str, tuple[str, ...]] = {
    PERM_FINDING_VIEW: (PERM_FINDING_VIEW, PERM_FINDING_READ),
    PERM_FINDING_READ: (PERM_FINDING_VIEW, PERM_FINDING_READ),
    PERM_OEM_VIEW: (PERM_OEM_VIEW, PERM_OEM_READ),
    PERM_OEM_READ: (PERM_OEM_VIEW, PERM_OEM_READ),
    PERM_INSPECTION_VIEW: (PERM_INSPECTION_VIEW, PERM_INSPECTION_READ),
    PERM_INSPECTION_READ: (PERM_INSPECTION_VIEW, PERM_INSPECTION_READ),
    PERM_WORK_CREATE: (PERM_WORK_CREATE, PERM_WORK_EDIT),
    PERM_WORK_EDIT: (PERM_WORK_EDIT, PERM_WORK_CREATE),
    PERM_WORK_COMPLETE: (PERM_WORK_COMPLETE, PERM_WORK_PERFORM),
}

ALL_OPS_PERMISSIONS = frozenset(
    {
        PERM_FINDING_CREATE,
        PERM_FINDING_EDIT,
        PERM_FINDING_ASSIGN,
        PERM_FINDING_PRIORITY,
        PERM_FINDING_CLOSE,
        PERM_FINDING_REOPEN,
        PERM_FINDING_READ,
        PERM_FINDING_VIEW,
        PERM_WORK_CREATE,
        PERM_WORK_PERFORM,
        PERM_WORK_COMPLETE,
        PERM_WORK_EDIT,
        PERM_WORK_SIGN,
        PERM_REFERENCE_ADD,
        PERM_ATTACHMENT_ADD,
        PERM_INSPECTION_SUBMIT,
        PERM_INSPECTION_ACCEPT,
        PERM_INSPECTION_REJECT,
        PERM_INSPECTION_READ,
        PERM_INSPECTION_VIEW,
        PERM_RECORD_VIEW,
        PERM_RECORD_EXPORT,
        PERM_RECORD_AMEND,
        PERM_TIMELINE_VIEW,
        PERM_AUDIT_VIEW,
        "organization.manage",
        "facility.manage",
        "user.create",
        "user.manage",
        "aircraft.create",
        "aircraft.view",
        "aircraft.edit",
        PERM_OEM_VIEW,
        PERM_OEM_READ,
        PERM_OEM_MANAGE,
        PERM_TECH_REF_VIEW,
        PERM_TECH_REF_LINK,
        PERM_AUTHORIZATION_GRANT,
    }
)

# Aviation certifying / controlled-record permissions are never implied by Administrator.
# authorization.grant issues certifying stamps; it is not implied by user.manage or Administrator.
# Checkpoint 7 removes Mercury Administrator "*" — ADMIN_OPS_PERMISSIONS is the Admin AVIOPEC set.
CERTIFYING_PERMISSIONS = frozenset(
    {
        PERM_WORK_SIGN,
        PERM_INSPECTION_ACCEPT,
        PERM_INSPECTION_REJECT,
        PERM_RECORD_AMEND,
        PERM_AUTHORIZATION_GRANT,
    }
)
ADMIN_OPS_PERMISSIONS = ALL_OPS_PERMISSIONS - CERTIFYING_PERMISSIONS

# Line technicians may raise defects when finding.create is granted. Gate by permission, not role name.
TECHNICIAN_PERMS = frozenset(
    {
        PERM_FINDING_READ,
        PERM_FINDING_VIEW,
        PERM_FINDING_CREATE,
        PERM_FINDING_EDIT,
        PERM_WORK_CREATE,
        PERM_WORK_PERFORM,
        PERM_WORK_COMPLETE,
        PERM_WORK_EDIT,
        PERM_WORK_SIGN,
        PERM_REFERENCE_ADD,
        PERM_ATTACHMENT_ADD,
        PERM_INSPECTION_SUBMIT,
        PERM_RECORD_VIEW,
        PERM_TIMELINE_VIEW,
        "aircraft.view",
        "aircraft.edit",
        PERM_OEM_VIEW,
        PERM_OEM_READ,
        PERM_TECH_REF_VIEW,
    }
)

SUPERVISOR_PERMS = TECHNICIAN_PERMS | frozenset(
    {
        PERM_FINDING_ASSIGN,
        PERM_FINDING_PRIORITY,
        PERM_FINDING_CLOSE,
        PERM_FINDING_REOPEN,
        PERM_INSPECTION_READ,
        PERM_INSPECTION_VIEW,
        PERM_AUDIT_VIEW,
        "facility.manage",
        "user.manage",
        "aircraft.create",
        PERM_OEM_MANAGE,
        PERM_TECH_REF_LINK,
        PERM_RECORD_AMEND,
        PERM_AUTHORIZATION_GRANT,
    }
)

INSPECTOR_PERMS = frozenset(
    {
        PERM_FINDING_READ,
        PERM_FINDING_VIEW,
        PERM_INSPECTION_READ,
        PERM_INSPECTION_VIEW,
        PERM_INSPECTION_ACCEPT,
        PERM_INSPECTION_REJECT,
        PERM_RECORD_VIEW,
        PERM_TIMELINE_VIEW,
        PERM_AUDIT_VIEW,
        "aircraft.view",
        PERM_OEM_VIEW,
        PERM_OEM_READ,
        PERM_TECH_REF_VIEW,
    }
)

MANAGER_PERMS = SUPERVISOR_PERMS | frozenset({PERM_RECORD_EXPORT, PERM_RECORD_AMEND, "organization.manage", "user.create"})

ENGINEER_PERMS = frozenset(
    {
        PERM_FINDING_READ,
        PERM_FINDING_VIEW,
        PERM_FINDING_CREATE,
        PERM_FINDING_EDIT,
        PERM_REFERENCE_ADD,
        PERM_RECORD_VIEW,
        PERM_TIMELINE_VIEW,
        "aircraft.view",
        "aircraft.edit",
        PERM_OEM_VIEW,
        PERM_OEM_READ,
        PERM_TECH_REF_VIEW,
    }
)

PLANNER_PERMS = frozenset(
    {
        PERM_FINDING_READ,
        PERM_FINDING_VIEW,
        PERM_FINDING_ASSIGN,
        PERM_WORK_CREATE,
        PERM_RECORD_VIEW,
        PERM_TIMELINE_VIEW,
        "aircraft.view",
        PERM_OEM_VIEW,
        PERM_OEM_READ,
        PERM_TECH_REF_VIEW,
    }
)

READONLY_PERMS = frozenset(
    {
        PERM_FINDING_READ,
        PERM_FINDING_VIEW,
        PERM_INSPECTION_READ,
        PERM_INSPECTION_VIEW,
        PERM_RECORD_VIEW,
        PERM_TIMELINE_VIEW,
        "aircraft.view",
        PERM_OEM_VIEW,
        PERM_OEM_READ,
        PERM_TECH_REF_VIEW,
    }
)

ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "administrator": ADMIN_OPS_PERMISSIONS,
    "manager": MANAGER_PERMS,
    "supervisor": SUPERVISOR_PERMS,
    "technician": TECHNICIAN_PERMS,
    "inspector": INSPECTOR_PERMS,
    "engineer": ENGINEER_PERMS,
    "planner": PLANNER_PERMS,
    "readonly": READONLY_PERMS,
}

# Session-role defaults when no AVIOPEC profile exists (Mercury Operator/Reviewer/Viewer).
SESSION_ROLE_OPS_PERMS: dict[str, frozenset[str]] = {
    "Administrator": ADMIN_OPS_PERMISSIONS,
    "Operator": SUPERVISOR_PERMS,  # existing operators behave as supervisors
    "Reviewer": INSPECTOR_PERMS,
    "Viewer": READONLY_PERMS,
}

_PERMISSION_CATEGORY_BY_PREFIX: dict[str, str] = {
    "aircraft": "Aircraft",
    "finding": "Findings",
    "work": "Work",
    "reference": "Work",
    "attachment": "Work",
    "inspection": "Inspection",
    "technical_record": "Technical Records",
    "organization": "Administration",
    "facility": "Administration",
    "user": "Administration",
    "authorization": "Administration",
    "audit": "Audit",
    "timeline": "Audit",
    "oem": "OEM",
    "technical_reference": "Technical References",
}


def permission_category(permission: str) -> str:
    """Domain/category for a canonical AVIOPEC permission identifier."""
    prefix = str(permission or "").split(".", 1)[0]
    return _PERMISSION_CATEGORY_BY_PREFIX.get(prefix, "Other")


def catalog_permissions_from_granted(granted: set[str] | frozenset[str]) -> list[str]:
    """Intersect an AviopecAuthz grant set with the canonical catalog."""
    names = set(granted or ())
    return sorted(perm for perm in ALL_OPS_PERMISSIONS if perm in names)

EVENT_ORGANIZATION_CREATED = "ORGANIZATION_CREATED"
EVENT_ORGANIZATION_UPDATED = "ORGANIZATION_UPDATED"
EVENT_FACILITY_CREATED = "FACILITY_CREATED"
EVENT_FACILITY_UPDATED = "FACILITY_UPDATED"
EVENT_AIRCRAFT_CREATED = "AIRCRAFT_CREATED"
EVENT_AIRCRAFT_UPDATED = "AIRCRAFT_UPDATED"
EVENT_FINDING_CREATED = "FINDING_CREATED"
EVENT_FINDING_ASSIGNED = "FINDING_ASSIGNED"
EVENT_FINDING_REASSIGNED = "FINDING_REASSIGNED"
EVENT_FINDING_STATUS_CHANGED = "FINDING_STATUS_CHANGED"
EVENT_FINDING_UPDATED = "FINDING_UPDATED"
EVENT_WORK_ITEM_CREATED = "WORK_ITEM_CREATED"
EVENT_WORK_STARTED = "WORK_STARTED"
EVENT_WORK_COMPLETED = "WORK_COMPLETED"
EVENT_WORK_ITEM_COMPLETED = "WORK_ITEM_COMPLETED"
EVENT_WORK_BLOCKED = "WORK_BLOCKED"
EVENT_MAINTENANCE_ACTION_ADDED = "MAINTENANCE_ACTION_ADDED"
EVENT_REFERENCE_ADDED = "REFERENCE_ADDED"
EVENT_ATTACHMENT_ADDED = "ATTACHMENT_ADDED"
EVENT_TECHNICIAN_SIGNED = "TECHNICIAN_SIGNED"
EVENT_INSPECTION_SUBMITTED = "INSPECTION_SUBMITTED"
EVENT_INSPECTION_ACCEPTED = "INSPECTION_ACCEPTED"
EVENT_INSPECTION_REJECTED = "INSPECTION_REJECTED"
EVENT_REWORK_STARTED = "REWORK_STARTED"
EVENT_REWORK_COMPLETED = "REWORK_COMPLETED"
EVENT_CORRECTIVE_ACTION_ADDED = "CORRECTIVE_ACTION_ADDED"
EVENT_FINDING_CLOSED = "FINDING_CLOSED"
EVENT_FINDING_CANCELLED = "FINDING_CANCELLED"
EVENT_FINDING_REOPENED = "FINDING_REOPENED"
EVENT_FINDING_RECLOSED = "FINDING_RECLOSED"
EVENT_RECORD_AMENDED = "RECORD_AMENDED"
EVENT_TECHNICAL_RECORD_REVISION_CREATED = "TECHNICAL_RECORD_REVISION_CREATED"
EVENT_INSPECTION_POLICY_CHANGED = "INSPECTION_POLICY_CHANGED"
EVENT_NUMBERING_RULE_CHANGED = "NUMBERING_RULE_CHANGED"
EVENT_AUTHORIZATION_GRANTED = "AUTHORIZATION_GRANTED"
EVENT_AUTHORIZATION_UPDATED = "AUTHORIZATION_UPDATED"
EVENT_AIRCRAFT_STATUS_CHANGED = "AIRCRAFT_STATUS_CHANGED"
EVENT_TECHNICAL_RECORD_CREATED = "TECHNICAL_RECORD_CREATED"
EVENT_USER_PERMISSION_CHANGED = "USER_PERMISSION_CHANGED"

# WORK_COMPLETED is the stored name for work-item completion (kept for Alpha
# history). WORK_ITEM_COMPLETED is the documented alias — filters match both.
EVENT_TYPE_ALIASES: dict[str, tuple[str, ...]] = {
    EVENT_WORK_ITEM_COMPLETED: (EVENT_WORK_ITEM_COMPLETED, EVENT_WORK_COMPLETED),
    EVENT_WORK_COMPLETED: (EVENT_WORK_ITEM_COMPLETED, EVENT_WORK_COMPLETED),
}

TIMELINE_CATEGORIES = {
    EVENT_ORGANIZATION_CREATED: "personnel",
    EVENT_FACILITY_CREATED: "personnel",
    EVENT_AIRCRAFT_CREATED: "aircraft",
    EVENT_AIRCRAFT_UPDATED: "aircraft",
    EVENT_FINDING_CREATED: "maintenance",
    EVENT_FINDING_ASSIGNED: "personnel",
    EVENT_FINDING_REASSIGNED: "personnel",
    EVENT_FINDING_STATUS_CHANGED: "maintenance",
    EVENT_FINDING_UPDATED: "maintenance",
    EVENT_WORK_ITEM_CREATED: "maintenance",
    EVENT_WORK_STARTED: "maintenance",
    EVENT_WORK_COMPLETED: "maintenance",
    EVENT_WORK_ITEM_COMPLETED: "maintenance",
    EVENT_WORK_BLOCKED: "maintenance",
    EVENT_MAINTENANCE_ACTION_ADDED: "maintenance",
    EVENT_REFERENCE_ADDED: "engineering",
    EVENT_ATTACHMENT_ADDED: "maintenance",
    EVENT_TECHNICIAN_SIGNED: "maintenance",
    EVENT_INSPECTION_SUBMITTED: "quality",
    EVENT_INSPECTION_ACCEPTED: "quality",
    EVENT_INSPECTION_REJECTED: "quality",
    EVENT_REWORK_STARTED: "quality",
    EVENT_REWORK_COMPLETED: "quality",
    EVENT_CORRECTIVE_ACTION_ADDED: "maintenance",
    EVENT_FINDING_CLOSED: "quality",
    EVENT_FINDING_CANCELLED: "quality",
    EVENT_FINDING_REOPENED: "quality",
    EVENT_FINDING_RECLOSED: "quality",
    EVENT_RECORD_AMENDED: "quality",
    EVENT_TECHNICAL_RECORD_REVISION_CREATED: "quality",
    EVENT_AIRCRAFT_STATUS_CHANGED: "aircraft",
    EVENT_TECHNICAL_RECORD_CREATED: "quality",
    EVENT_USER_PERMISSION_CHANGED: "personnel",
    EVENT_INSPECTION_POLICY_CHANGED: "personnel",
    EVENT_NUMBERING_RULE_CHANGED: "personnel",
    EVENT_AUTHORIZATION_GRANTED: "personnel",
    EVENT_AUTHORIZATION_UPDATED: "personnel",
    EVENT_ORGANIZATION_UPDATED: "personnel",
    EVENT_FACILITY_UPDATED: "personnel",
}

EVENT_LABELS = {
    EVENT_ORGANIZATION_CREATED: "Organization created",
    EVENT_ORGANIZATION_UPDATED: "Organization settings updated",
    EVENT_FACILITY_CREATED: "Facility created",
    EVENT_FACILITY_UPDATED: "Facility updated",
    EVENT_AIRCRAFT_CREATED: "Aircraft created",
    EVENT_AIRCRAFT_UPDATED: "Aircraft updated",
    EVENT_FINDING_CREATED: "Finding created",
    EVENT_FINDING_ASSIGNED: "Finding assigned",
    EVENT_FINDING_REASSIGNED: "Finding reassigned",
    EVENT_FINDING_STATUS_CHANGED: "Finding status changed",
    EVENT_FINDING_UPDATED: "Finding updated",
    EVENT_WORK_ITEM_CREATED: "Work item created",
    EVENT_WORK_STARTED: "Work started",
    EVENT_WORK_COMPLETED: "Work item completed",
    EVENT_WORK_ITEM_COMPLETED: "Work item completed",
    EVENT_WORK_BLOCKED: "Work blocked",
    EVENT_MAINTENANCE_ACTION_ADDED: "Maintenance action recorded",
    EVENT_REFERENCE_ADDED: "Reference added",
    EVENT_ATTACHMENT_ADDED: "Evidence attached",
    EVENT_TECHNICIAN_SIGNED: "Technician signed",
    EVENT_INSPECTION_SUBMITTED: "Submitted for inspection",
    EVENT_INSPECTION_ACCEPTED: "Inspection accepted",
    EVENT_INSPECTION_REJECTED: "Inspection rejected",
    EVENT_REWORK_STARTED: "Rework started",
    EVENT_REWORK_COMPLETED: "Rework completed",
    EVENT_CORRECTIVE_ACTION_ADDED: "Corrective action recorded",
    EVENT_FINDING_CLOSED: "Finding closed",
    EVENT_FINDING_CANCELLED: "Finding cancelled",
    EVENT_FINDING_REOPENED: "Finding reopened",
    EVENT_FINDING_RECLOSED: "Finding closed after reopen",
    EVENT_RECORD_AMENDED: "Technical record amended",
    EVENT_TECHNICAL_RECORD_REVISION_CREATED: "Technical record revision created",
    EVENT_AIRCRAFT_STATUS_CHANGED: "Aircraft status changed",
    EVENT_TECHNICAL_RECORD_CREATED: "Technical record created",
    EVENT_USER_PERMISSION_CHANGED: "User permission changed",
    EVENT_INSPECTION_POLICY_CHANGED: "Inspection policy changed",
    EVENT_NUMBERING_RULE_CHANGED: "Numbering rule changed",
    EVENT_AUTHORIZATION_GRANTED: "Authorization granted",
    EVENT_AUTHORIZATION_UPDATED: "Authorization updated",
}

SIGN_STATEMENT = (
    "I certify that the work described has been performed in accordance with "
    "applicable approved data and organizational procedures. This electronic "
    "sign-off is my controlled statement of work performed."
)

INSPECT_ACCEPT_STATEMENT = (
    "I have inspected the work described and accept it. This electronic "
    "inspection sign-off does not constitute an airworthiness release by software."
)

AI_DISCLAIMER = (
    "AVIOPEC AI is an assistant only. It does not approve maintenance, certify "
    "work, determine airworthiness, or replace licensed personnel. Suggestions "
    "are not approved technical data. Cited references are limited to records "
    "already stored in this tenant."
)

DEMO_ORG_ID = "org-aviopec-demo"
DEMO_SITE_ID = "site-aviopec-yul"
DEMO_AIRCRAFT_ID = "ac-c-gavp"
DEMO_REGISTRATION = "C-GAVP"
ALT_ORG_ID = "org-aviopec-alt"
ALT_SITE_ID = "site-aviopec-yyz"
ALT_AIRCRAFT_ID = "ac-c-galt"
ALT_REGISTRATION = "C-GALT"
DUAL_USERNAME = "aviopec-dual"
