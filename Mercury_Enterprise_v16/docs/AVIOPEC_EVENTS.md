# AVIOPEC event taxonomy

Canonical operational store: **`ops_events`**. Application code does not update or delete rows.

Overlay table **`aviopec_events`** remains for `GET /api/v1/aviopec/events` (org/facility/user/aircraft overlay). Overlay writes **dual-write** into `ops_events` so the aircraft timeline can include `AIRCRAFT_CREATED` / `AIRCRAFT_UPDATED`.

Mercury **`audit_events`** is a parallel compliance log (`record_audit`). It is not the product timeline.

## Status

| Item | Status |
|------|--------|
| Append-only `ops_events` | **IMPLEMENTED** |
| Overlay `aviopec_events` dual-write into `ops_events` | **IMPLEMENTED** |
| Aircraft timeline projection | **IMPLEMENTED** |
| Event-type aliases for filters | **IMPLEMENTED** |
| Admin UI for event search | **IMPLEMENTED** (`/api/v1/aviopec/admin/audit`) |
| Correlation-id column | **PARTIAL** (carried in `metadata_json`) |

## Required fields

| Field | Notes |
|-------|--------|
| organization_id | Tenant |
| facility_id | Session site / finding facility when known |
| actor_user_id | `org_users.id` when the username resolves |
| actor_username | Login name snapshot |
| event_type | Canonical name below |
| entity_type / entity_id | What changed |
| occurred_at | Server timestamp |
| metadata_json | JSON object (reason, revision, workflow, ids) |
| summary / label | Human-readable timeline text |
| aircraft_id / finding_id | Set when the action is aircraft- or finding-scoped |

## Canonical types

| Event type | When |
|------------|------|
| ORGANIZATION_CREATED | Overlay org create |
| FACILITY_CREATED | Overlay facility create |
| AIRCRAFT_CREATED | Overlay aircraft create |
| AIRCRAFT_UPDATED | Overlay aircraft patch |
| FINDING_CREATED | Finding opened |
| FINDING_ASSIGNED | OPEN → ASSIGNED (or first assignee while already ASSIGNED) |
| FINDING_REASSIGNED | Assignee changed while already ASSIGNED |
| FINDING_STATUS_CHANGED | Other legal finding status edges |
| FINDING_UPDATED | Non-status field edit |
| WORK_ITEM_CREATED | Default or extra work item |
| WORK_STARTED | Work item started / rework restart |
| WORK_COMPLETED | Work item completed (**stored name**) |
| WORK_ITEM_COMPLETED | **Alias** of WORK_COMPLETED (filters match both) |
| WORK_BLOCKED | Work blocked |
| MAINTENANCE_ACTION_ADDED | Technician action row |
| CORRECTIVE_ACTION_ADDED | Action flagged corrective / recorded in REWORK |
| REFERENCE_ADDED | Technical citation |
| ATTACHMENT_ADDED | Evidence metadata |
| TECHNICIAN_SIGNED | Immutable technician signature |
| INSPECTION_SUBMITTED | New inspection cycle |
| INSPECTION_ACCEPTED | Cycle accepted (not overwritten) |
| INSPECTION_REJECTED | Cycle rejected (not overwritten) |
| REWORK_STARTED | REJECTED → REWORK |
| REWORK_COMPLETED | REWORK → AWAITING_INSPECTION |
| FINDING_CLOSED | AWAITING_INSPECTION → CLOSED after acceptance |
| FINDING_CANCELLED | Legal cancel edges |
| FINDING_REOPENED | CLOSED → REOPENED (original closure preserved) |
| FINDING_RECLOSED | Second (or later) close after reopen |
| TECHNICAL_RECORD_CREATED | Snapshot row at first close |
| TECHNICAL_RECORD_REVISION_CREATED | Additional TR revision after reopen |
| RECORD_AMENDED | Controlled historical correction (snapshot not mutated) |
| ORGANIZATION_UPDATED | Admin organization settings |
| FACILITY_UPDATED | Admin facility update |
| NUMBERING_RULE_CHANGED | Admin numbering (audit; not aircraft timeline) |
| INSPECTION_POLICY_CHANGED | Admin inspection policy (audit; not aircraft timeline) |
| AUTHORIZATION_GRANTED / AUTHORIZATION_UPDATED | Personnel authorization admin |
| AIRCRAFT_STATUS_CHANGED | Fleet status derived from findings (AOG / maintenance / released) |
| USER_CREATED / USER_MEMBERSHIP_GRANTED | Overlay user APIs (`aviopec_events` + dual-write) |

Do not introduce a second name for the same action except the documented WORK_COMPLETED / WORK_ITEM_COMPLETED alias.

## Timeline

`GET /api/v1/aircraft/{id}/timeline` reads `ops_events` for the session organization and that aircraft (`aircraft_id` set). The default window is the **latest** `limit` events (default 200), returned oldest→newest. Administration events without an aircraft (numbering, inspection policy, generic permission changes) do **not** appear here; use `GET /api/v1/aviopec/admin/audit`.

Query: `category`, `event_type`, `since`, `until`, `limit`, `offset`.

Cross-tenant aircraft ids return **404**.

Audit list: `GET /api/v1/ops/events` (same filters, plus `aircraft_id` / `finding_id`). Prefer this path. Mercury connectors already occupy `GET /api/v1/events` (event bus). The findings router still registers `/api/v1/events` as an alias, but first-match routing means the connectors handler wins.
