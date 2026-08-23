# AVIOPEC data model

AVIOPEC Alpha is an additive product layer on Mercury Enterprise. Tenant identity remains `organizations` / `org_sites` / `org_users` / `memberships`. Operational maintenance records live in `ops_*` tables.

PostgreSQL is the production database. SQLite is for local development via `ensure_schema()`. Apply Alembic: `alembic upgrade head` (head `20260821_0025`).

## Tenant

| Table | Role |
|-------|------|
| `organizations` | Tenant. Additive fields: `legal_name`, `display_name`, `organization_type`, `country`. |
| `org_sites` | Facility (airport/site). Additive: `airport_code`, `city`, `country`. Hangars stay `platform_facilities`. |
| `org_users` | Login identity. Additive: `first_name`, `last_name`, `employee_number`, `job_title`, `primary_facility_id`. |
| `memberships` | User ↔ organization (and optional site). Isolation key. |
| `aviopec_profiles` | Per-org aviation role overlay (technician, inspector, supervisor, …). |
| `aviopec_numbering_rules` | Per-org finding number pattern. Default `{prefix}-{type}-{year}-{seq:06d}`. |

## Aircraft

Uses Mercury `aircraft` plus `current_location`, `total_time`, `total_cycles`. Facility maps to `home_base_site_id`. Demo airframe: `ac-c-gavp` / C-GAVP / MSN 20999.

## Operational records (append-oriented)

| Table | Notes |
|-------|-------|
| `ops_findings` | Snag lifecycle. Unique `(organization_id, finding_number)`. Soft-delete is not used. |
| `ops_finding_transitions` | Every status change. |
| `ops_work_items` | Child work of a finding. Unique sequence per finding. |
| `ops_work_item_dependencies` | Reserved for future graphs. |
| `ops_maintenance_actions` | Structured work performed. New row per action; never overwritten. |
| `ops_technical_references` | Citation snapshot (type, number, revision). Retained after sign-off. |
| `ops_attachments` | Evidence metadata (`storage_path` may be a demo URI). |
| `ops_signatures` | Immutable technician/inspector statements + hash + revision. No update API. |
| `ops_inspection_cycles` | One row per quality cycle. Rejections are never replaced. |
| `ops_technical_records` | JSON snapshot at closure. Unique per finding. |
| `ops_events` | Immutable domain events. Aircraft timeline is a projection of this table. |
| `aviopec_events` | Overlay tenant events (org/facility/user/aircraft CRUD). |

Signed, inspection, technical-record, and event rows are not soft-deleted.

## Indexes and constraints

Tenant `organization_id` is on every operational table. Findings number uniqueness is per organization. Inspection cycles are unique on `(work_item_id, cycle_number)`.

Foreign keys reference Mercury work-item/finding IDs where the child table is created in the same migration. Cross-module aircraft/org IDs are stored as strings and enforced in services (session org match → 404).

## Migrations

- `20260821_0024` — org/site/aircraft columns + ops finding workflow tables
- `20260821_0025` — org_users profile fields + `aviopec_events`

See `backend/alembic/versions/`.
