"""AVIOPEC permission catalog.

Session roles remain Administrator / Operator / Reviewer / Viewer.
Job titles are not authorization. Domain services must call require_permission.
Permissions remain authoritative; role defaults are customizable later.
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
FINDING_READ = "finding.read"
FINDING_ASSIGN = "finding.assign"
FINDING_EDIT = "finding.edit"
FINDING_CLOSE = "finding.close"
FINDING_REOPEN = "finding.reopen"
WORK_CREATE = "work.create"
WORK_EDIT = "work.edit"
WORK_PERFORM = "work.perform"
WORK_COMPLETE = "work.complete"
WORK_SIGN = "work.sign"
REFERENCE_ADD = "reference.add"
ATTACHMENT_ADD = "attachment.add"
INSPECTION_VIEW = "inspection.view"
INSPECTION_READ = "inspection.read"
INSPECTION_ACCEPT = "inspection.accept"
INSPECTION_REJECT = "inspection.reject"
TECHNICAL_RECORD_VIEW = "technical_record.view"
TECHNICAL_RECORD_AMEND = "technical_record.amend"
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
        FINDING_READ,
        FINDING_ASSIGN,
        FINDING_EDIT,
        FINDING_CLOSE,
        FINDING_REOPEN,
        WORK_CREATE,
        WORK_EDIT,
        WORK_PERFORM,
        WORK_COMPLETE,
        WORK_SIGN,
        REFERENCE_ADD,
        ATTACHMENT_ADD,
        INSPECTION_VIEW,
        INSPECTION_READ,
        INSPECTION_ACCEPT,
        INSPECTION_REJECT,
        TECHNICAL_RECORD_VIEW,
        TECHNICAL_RECORD_AMEND,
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
        FINDING_READ,
        FINDING_ASSIGN,
        FINDING_EDIT,
        WORK_CREATE,
        WORK_EDIT,
        WORK_PERFORM,
        WORK_COMPLETE,
        WORK_SIGN,
        REFERENCE_ADD,
        ATTACHMENT_ADD,
        INSPECTION_VIEW,
        INSPECTION_READ,
        TECHNICAL_RECORD_VIEW,
        TIMELINE_VIEW,
    }
)

REVIEWER_GRANTS: frozenset[str] = frozenset(
    {
        AIRCRAFT_VIEW,
        FINDING_VIEW,
        FINDING_READ,
        FINDING_CLOSE,
        INSPECTION_VIEW,
        INSPECTION_READ,
        INSPECTION_ACCEPT,
        INSPECTION_REJECT,
        TECHNICAL_RECORD_VIEW,
        TIMELINE_VIEW,
        AUDIT_VIEW,
    }
)

VIEWER_GRANTS: frozenset[str] = frozenset(
    {
        AIRCRAFT_VIEW,
        FINDING_VIEW,
        FINDING_READ,
        INSPECTION_VIEW,
        INSPECTION_READ,
        TECHNICAL_RECORD_VIEW,
        TIMELINE_VIEW,
    }
)

GRANTS_BY_ROLE: dict[str, frozenset[str]] = {
    "Operator": OPERATOR_GRANTS,
    "Reviewer": REVIEWER_GRANTS,
    "Viewer": VIEWER_GRANTS,
}
