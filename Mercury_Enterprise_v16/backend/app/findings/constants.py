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
    }
)

# Controlled finding transitions. Inspection-driven edges are empty here
# and applied only by inspection accept/reject services.
FINDING_TRANSITIONS: dict[str, frozenset[str]] = {
    "OPEN": frozenset({"ASSIGNED", "CANCELLED"}),
    "ASSIGNED": frozenset({"IN_WORK", "OPEN", "CANCELLED"}),
    "IN_WORK": frozenset({"AWAITING_INSPECTION", "ASSIGNED"}),
    "AWAITING_INSPECTION": frozenset(),
    "REJECTED": frozenset({"REWORK"}),
    "REWORK": frozenset({"AWAITING_INSPECTION"}),
    "CLOSED": frozenset(),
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

INSPECTION_STATUSES = frozenset({"SUBMITTED", "ACCEPTED", "REJECTED"})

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

# Granular permissions (enforced server-side).
PERM_FINDING_CREATE = "finding.create"
PERM_FINDING_EDIT = "finding.edit"
PERM_FINDING_ASSIGN = "finding.assign"
PERM_FINDING_PRIORITY = "finding.change_priority"
PERM_FINDING_CLOSE = "finding.close"
PERM_FINDING_READ = "finding.read"
PERM_WORK_PERFORM = "work.perform"
PERM_WORK_EDIT = "work.edit"
PERM_WORK_SIGN = "work.sign"
PERM_INSPECTION_SUBMIT = "inspection.submit"
PERM_INSPECTION_ACCEPT = "inspection.accept"
PERM_INSPECTION_REJECT = "inspection.reject"
PERM_INSPECTION_READ = "inspection.read"
PERM_RECORD_VIEW = "technical_record.view"
PERM_RECORD_EXPORT = "technical_record.export"
PERM_TIMELINE_VIEW = "timeline.view"
PERM_AUDIT_VIEW = "audit.view"

ALL_OPS_PERMISSIONS = frozenset(
    {
        PERM_FINDING_CREATE,
        PERM_FINDING_EDIT,
        PERM_FINDING_ASSIGN,
        PERM_FINDING_PRIORITY,
        PERM_FINDING_CLOSE,
        PERM_FINDING_READ,
        PERM_WORK_PERFORM,
        PERM_WORK_EDIT,
        PERM_WORK_SIGN,
        PERM_INSPECTION_SUBMIT,
        PERM_INSPECTION_ACCEPT,
        PERM_INSPECTION_REJECT,
        PERM_INSPECTION_READ,
        PERM_RECORD_VIEW,
        PERM_RECORD_EXPORT,
        PERM_TIMELINE_VIEW,
        PERM_AUDIT_VIEW,
        "organization.manage",
        "facility.manage",
        "user.create",
        "user.manage",
        "aircraft.create",
        "aircraft.edit",
    }
)

TECHNICIAN_PERMS = frozenset(
    {
        PERM_FINDING_READ,
        PERM_FINDING_CREATE,
        PERM_FINDING_EDIT,
        PERM_WORK_PERFORM,
        PERM_WORK_EDIT,
        PERM_WORK_SIGN,
        PERM_INSPECTION_SUBMIT,
        PERM_RECORD_VIEW,
        PERM_TIMELINE_VIEW,
        "aircraft.edit",
    }
)

SUPERVISOR_PERMS = TECHNICIAN_PERMS | frozenset(
    {
        PERM_FINDING_ASSIGN,
        PERM_FINDING_PRIORITY,
        PERM_FINDING_CLOSE,
        PERM_INSPECTION_READ,
        PERM_AUDIT_VIEW,
        "facility.manage",
        "user.manage",
        "aircraft.create",
    }
)

INSPECTOR_PERMS = frozenset(
    {
        PERM_FINDING_READ,
        PERM_INSPECTION_READ,
        PERM_INSPECTION_ACCEPT,
        PERM_INSPECTION_REJECT,
        PERM_RECORD_VIEW,
        PERM_TIMELINE_VIEW,
        PERM_AUDIT_VIEW,
    }
)

MANAGER_PERMS = SUPERVISOR_PERMS | frozenset({PERM_RECORD_EXPORT, "organization.manage", "user.create"})

ENGINEER_PERMS = frozenset(
    {
        PERM_FINDING_READ,
        PERM_FINDING_CREATE,
        PERM_FINDING_EDIT,
        PERM_RECORD_VIEW,
        PERM_TIMELINE_VIEW,
        "aircraft.edit",
    }
)

PLANNER_PERMS = frozenset(
    {
        PERM_FINDING_READ,
        PERM_FINDING_ASSIGN,
        PERM_RECORD_VIEW,
        PERM_TIMELINE_VIEW,
    }
)

READONLY_PERMS = frozenset({PERM_FINDING_READ, PERM_RECORD_VIEW, PERM_TIMELINE_VIEW})

ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "administrator": ALL_OPS_PERMISSIONS,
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
    "Administrator": ALL_OPS_PERMISSIONS,
    "Operator": SUPERVISOR_PERMS,  # existing operators behave as supervisors
    "Reviewer": INSPECTOR_PERMS,
    "Viewer": READONLY_PERMS,
}

EVENT_FINDING_CREATED = "FINDING_CREATED"
EVENT_FINDING_ASSIGNED = "FINDING_ASSIGNED"
EVENT_FINDING_STATUS_CHANGED = "FINDING_STATUS_CHANGED"
EVENT_FINDING_UPDATED = "FINDING_UPDATED"
EVENT_WORK_STARTED = "WORK_STARTED"
EVENT_WORK_COMPLETED = "WORK_COMPLETED"
EVENT_WORK_BLOCKED = "WORK_BLOCKED"
EVENT_MAINTENANCE_ACTION_ADDED = "MAINTENANCE_ACTION_ADDED"
EVENT_REFERENCE_ADDED = "REFERENCE_ADDED"
EVENT_ATTACHMENT_ADDED = "ATTACHMENT_ADDED"
EVENT_TECHNICIAN_SIGNED = "TECHNICIAN_SIGNED"
EVENT_INSPECTION_SUBMITTED = "INSPECTION_SUBMITTED"
EVENT_INSPECTION_ACCEPTED = "INSPECTION_ACCEPTED"
EVENT_INSPECTION_REJECTED = "INSPECTION_REJECTED"
EVENT_CORRECTIVE_ACTION_ADDED = "CORRECTIVE_ACTION_ADDED"
EVENT_FINDING_CLOSED = "FINDING_CLOSED"
EVENT_FINDING_CANCELLED = "FINDING_CANCELLED"
EVENT_AIRCRAFT_STATUS_CHANGED = "AIRCRAFT_STATUS_CHANGED"
EVENT_TECHNICAL_RECORD_CREATED = "TECHNICAL_RECORD_CREATED"
EVENT_USER_PERMISSION_CHANGED = "USER_PERMISSION_CHANGED"

TIMELINE_CATEGORIES = {
    EVENT_FINDING_CREATED: "maintenance",
    EVENT_FINDING_ASSIGNED: "personnel",
    EVENT_FINDING_STATUS_CHANGED: "maintenance",
    EVENT_FINDING_UPDATED: "maintenance",
    EVENT_WORK_STARTED: "maintenance",
    EVENT_WORK_COMPLETED: "maintenance",
    EVENT_WORK_BLOCKED: "maintenance",
    EVENT_MAINTENANCE_ACTION_ADDED: "maintenance",
    EVENT_REFERENCE_ADDED: "engineering",
    EVENT_ATTACHMENT_ADDED: "maintenance",
    EVENT_TECHNICIAN_SIGNED: "maintenance",
    EVENT_INSPECTION_SUBMITTED: "quality",
    EVENT_INSPECTION_ACCEPTED: "quality",
    EVENT_INSPECTION_REJECTED: "quality",
    EVENT_CORRECTIVE_ACTION_ADDED: "maintenance",
    EVENT_FINDING_CLOSED: "quality",
    EVENT_FINDING_CANCELLED: "quality",
    EVENT_AIRCRAFT_STATUS_CHANGED: "aircraft",
    EVENT_TECHNICAL_RECORD_CREATED: "quality",
    EVENT_USER_PERMISSION_CHANGED: "personnel",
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
