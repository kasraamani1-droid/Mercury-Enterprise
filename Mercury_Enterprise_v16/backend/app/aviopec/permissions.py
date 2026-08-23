"""AVIOPEC permission catalog.

Session roles remain Administrator / Operator / Reviewer / Viewer.
Job titles are not authorization. Domain services must call require_permission.
"""

from __future__ import annotations

ORGANIZATION_MANAGE = "organization.manage"
FACILITY_MANAGE = "facility.manage"
USER_MANAGE = "user.manage"
AIRCRAFT_CREATE = "aircraft.create"
AIRCRAFT_VIEW = "aircraft.view"
AIRCRAFT_EDIT = "aircraft.edit"
FINDING_CREATE = "finding.create"
FINDING_VIEW = "finding.view"
FINDING_ASSIGN = "finding.assign"
FINDING_EDIT = "finding.edit"
FINDING_CLOSE = "finding.close"
WORK_PERFORM = "work.perform"
WORK_SIGN = "work.sign"
INSPECTION_VIEW = "inspection.view"
INSPECTION_ACCEPT = "inspection.accept"
INSPECTION_REJECT = "inspection.reject"
TIMELINE_VIEW = "timeline.view"
AUDIT_VIEW = "audit.view"

ALL: frozenset[str] = frozenset(
    {
        ORGANIZATION_MANAGE,
        FACILITY_MANAGE,
        USER_MANAGE,
        AIRCRAFT_CREATE,
        AIRCRAFT_VIEW,
        AIRCRAFT_EDIT,
        FINDING_CREATE,
        FINDING_VIEW,
        FINDING_ASSIGN,
        FINDING_EDIT,
        FINDING_CLOSE,
        WORK_PERFORM,
        WORK_SIGN,
        INSPECTION_VIEW,
        INSPECTION_ACCEPT,
        INSPECTION_REJECT,
        TIMELINE_VIEW,
        AUDIT_VIEW,
    }
)

# Additive grants for non-admin session roles. Administrator already has "*".
OPERATOR_GRANTS: frozenset[str] = frozenset(
    {
        FACILITY_MANAGE,
        AIRCRAFT_CREATE,
        AIRCRAFT_VIEW,
        AIRCRAFT_EDIT,
        FINDING_CREATE,
        FINDING_VIEW,
        FINDING_ASSIGN,
        FINDING_EDIT,
        WORK_PERFORM,
        WORK_SIGN,
        INSPECTION_VIEW,
        TIMELINE_VIEW,
    }
)

REVIEWER_GRANTS: frozenset[str] = frozenset(
    {
        AIRCRAFT_VIEW,
        FINDING_VIEW,
        FINDING_CLOSE,
        INSPECTION_VIEW,
        INSPECTION_ACCEPT,
        INSPECTION_REJECT,
        TIMELINE_VIEW,
        AUDIT_VIEW,
    }
)

VIEWER_GRANTS: frozenset[str] = frozenset(
    {
        AIRCRAFT_VIEW,
        FINDING_VIEW,
        INSPECTION_VIEW,
        TIMELINE_VIEW,
    }
)

GRANTS_BY_ROLE: dict[str, frozenset[str]] = {
    "Operator": OPERATOR_GRANTS,
    "Reviewer": REVIEWER_GRANTS,
    "Viewer": VIEWER_GRANTS,
}
