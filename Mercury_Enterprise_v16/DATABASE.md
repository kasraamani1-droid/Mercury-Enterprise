# AVIOPEC data model

AVIOPEC Alpha is an additive product layer on Mercury Enterprise. Tenant identity remains `organizations` / `org_sites` / `org_users` / `memberships`. Operational maintenance records live in `ops_*` tables.

PostgreSQL is the production database. SQLite is for local development via `ensure_schema()`. Apply Alembic: `alembic upgrade head` (head `20260822_0027`).

## Tenant

| Table | Role |
|-------|------|
| `organizations` | Tenant. Additive fields: `legal_name`, `display_name`, `organization_type`, `country`, `default_timezone`, `independent_inspection_required` (default `true`). |
| `org_sites` | Facility (airport/site). Additive: `airport_code`, `city`, `country`, `timezone`. Hangars stay `platform_facilities`. |
| `org_users` | Login identity. Additive: `first_name`, `last_name`, `employee_number`, `job_title`, `primary_facility_id`. |
| `memberships` | User ↔ organization (and optional site). Isolation key. |
| `aviopec_profiles` | Per-org aviation role overlay (technician, inspector, supervisor, …). |
| `aviopec_numbering_rules` | Per-org finding number pattern. Default `{prefix}-{type}-{year}-{seq:06d}`. Additive: `sequence_length`, `include_facility`, `include_year`, `include_type`, `separator`, `type_token_mode`, `facility_token`, `active`. |
| `aviopec_inspection_policies` | Organization-scoped inspection policy rows (Alpha: `independent_inspection`). Room for future scopes. |
| `personnel_employees` / `personnel_authorizations` | Eligibility for sign-off and inspection (Alpha). Additive auth columns: `notes`, `granted_by_username`, `facility_id`. |

## Aircraft

Uses Mercury `aircraft` plus `current_location`, `total_time`, `total_cycles`. Facility maps to `home_base_site_id`. Demo airframe: `ac-c-gavp` / C-GAVP / MSN 20999.

## Operational records (append-oriented)

| Table | Notes |
|-------|-------|
| `ops_findings` | Snag lifecycle. Unique `(organization_id, finding_number)`. Additive reopen fields: `original_closed_*`, `reopen_count`, `reopen_reason`, `reopened_at`, `reopened_by`. Soft-delete is not used. |
| `ops_technical_records` | JSON snapshot at **first** closure. Unique per finding. Never overwritten on reclose. |
| `ops_technical_record_revisions` | Revision 1 = original closure; later closes append. Unique `(finding_id, revision)`. |
| `ops_record_amendments` | Controlled historical corrections. Original snapshot JSON is not mutated. |
| `ops_finding_transitions` | Every status change. |
| `ops_work_items` | Child work of a finding. Unique sequence per finding. |
| `ops_work_item_dependencies` | Reserved for future graphs. |
| `ops_maintenance_actions` | Structured work performed. New row per action; never overwritten. |
| `ops_technical_references` | Citation snapshot (type, number, revision). Retained after sign-off. |
| `ops_attachments` | Evidence metadata (`storage_path` may be a demo URI). |
| `ops_signatures` | Immutable technician/inspector statements + hash + revision + `authorization_snapshot`. No update API. |
| `ops_inspection_cycles` | One row per quality cycle. Rejections are never replaced. |
| `ops_technical_records` | JSON snapshot at **first** closure. Unique per finding. Never overwritten on reclose. |
| `ops_technical_record_revisions` | Revision 1 = original closure; later closes append. Unique `(finding_id, revision)`. |
| `ops_record_amendments` | Controlled historical corrections. Original snapshot JSON is not mutated. |
| `ops_events` | **Canonical** immutable domain events. Aircraft timeline is a projection of this table. |
| `aviopec_events` | Overlay tenant events (org/facility/user/aircraft CRUD). Dual-writes into `ops_events`. |

Signed, inspection, technical-record, and event rows are not soft-deleted.

## Indexes and constraints

Tenant `organization_id` is on every operational table. Findings number uniqueness is per organization. Inspection cycles are unique on `(work_item_id, cycle_number)`. Timeline indexes: `(organization_id, aircraft_id, occurred_at)` and `(organization_id, event_type, occurred_at)`.

Foreign keys reference Mercury work-item/finding IDs where the child table is created in the same migration. Cross-module aircraft/org IDs are stored as strings and enforced in services (session org match → 404).

## SQLite vs PostgreSQL

| Topic | SQLite (local/pytest) | PostgreSQL (production) |
|-------|----------------------|-------------------------|
| Schema | `create_all` + `ensure_schema()` ALTERs | Alembic `upgrade head` |
| Numbering lock | `FOR UPDATE` ignored; uniqueness + retry | `SELECT … FOR UPDATE` on the numbering row |
| Unique `(org, finding_number)` | Enforced | Enforced |
| Concurrent writes | DB file lock (timeout 30s) | Row locks |

## Migrations

- `20260821_0024` — org/site/aircraft columns + ops finding workflow tables
- `20260821_0025` — org_users profile fields + `aviopec_events`
- `20260821_0026` — independent inspection flag, numbering config columns, signature authorization snapshot
- `20260822_0027` — numbering tokens, finding reopen columns, inspection policies, TR revisions, amendments

See `backend/alembic/versions/` and `docs/AVIOPEC_DATABASE_PLAN.md`.
