# AVIOPEC Database Plan (Alpha)

**Policy:** extend existing Mercury tables when safe. Do not create duplicate Organization, User, or Aircraft registries. Do **not** create `aviopec_findings` — operational findings already live in `ops_*` tables from revision `20260821_0024`.

Production schema authority: **PostgreSQL + Alembic**. SQLite `ensure_schema()` must apply the same additive columns for local/dev.

---

## Mapping: requested tables → decision

| Requested | Decision | Table |
|-----------|----------|--------|
| organizations | **Extend** | `organizations` |
| facilities | **Extend** `org_sites` (AVIOPEC Facility). Keep `platform_facilities` as buildings. | `org_sites` |
| users | **Extend** | `org_users` |
| roles | **Keep code + templates** | Session `Role` enum; `platform_role_templates`; `memberships.role` |
| permissions | **Keep code matrix** | `PERMISSIONS_BY_ROLE` + AVIOPEC strings. Custom: `platform_custom_roles` |
| role_permissions | **Do not duplicate** | Encoded in templates (`permissions` text) and Python matrix |
| user_roles | **Use memberships** | `memberships` (user_id, organization_id, role, site_id) |
| aircraft | **Extend** | `aircraft` |
| findings | **Exists** — do not duplicate | `ops_findings` |
| finding_status_history | **Exists** | `ops_finding_transitions` |
| work_items | **Exists** | `ops_work_items` |
| maintenance_actions | **Exists** | `ops_maintenance_actions` |
| technical_references | **Exists** | `ops_technical_references` |
| attachments | **Exists** (plus platform files) | `ops_attachments` |
| signatures | **Exists** | `ops_signatures` |
| inspections / inspection_cycles | **Exists** | `ops_inspection_cycles` |
| technical_records | **Exists** | `ops_technical_records` |
| events | **Canonical `ops_events`** + overlay dual-write | `ops_events` and `aviopec_events` |
| audit_logs | **Keep** | `audit_events` (Mercury). Dual-write from AVIOPEC. |

---

## This session — physical changes

### `organizations` (extend)

| Column | PK/FK | Notes |
|--------|-------|-------|
| id | PK | Public organization_id |
| company_id | FK → companies.id | Unchanged |
| name | | Operational name |
| legal_name | | Defaults to name |
| display_name | | Defaults to name |
| code | UNIQUE (company_id, code) | Unchanged |
| organization_type | index | `oem\|mro\|amo\|airline\|business_aviation\|charter\|maintenance_provider\|other` |
| country | | ISO-ish free text (2–80) |
| status | index | active / archived |
| created_at / updated_at | | |

**Tenant identifier:** `id` **is** the tenant id. Soft-delete: `status` (do not hard-delete if memberships/aircraft exist).

### `org_sites` — AVIOPEC Facility (extend)

| Column | PK/FK | Notes |
|--------|-------|-------|
| id | PK | Public facility/site id |
| organization_id | FK → organizations.id | **Tenant** |
| name | | |
| code | UNIQUE (organization_id, code) | Often ICAO |
| airport_code | index | ICAO/IATA (e.g. CYUL) |
| city | | |
| country | | |
| timezone | | existing |
| status | | active / archived |
| created_at / updated_at | | |

Soft-delete: `status=archived`. Do not cascade-delete aircraft.

`platform_facilities` unchanged (building inside a site).

### `org_users` (extend)

| Column | PK/FK | Notes |
|--------|-------|-------|
| id | PK | |
| username | UNIQUE | Login |
| first_name / last_name | | |
| display_name / email | | existing |
| employee_number | | Not globally unique; uniqueness later per org via personnel |
| job_title | | Display only — **not** authorization |
| primary_facility_id | index, app-checked → org_sites.id | Home facility |
| password_hash, platform_role, oidc_*, status | | existing |

**Tenant:** via `memberships.organization_id`, not a single FK on the user (users may later belong to multiple orgs). AVIOPEC Alpha create always inserts a membership.

### `memberships` (unchanged structure)

PK `id`. FKs: user, organization, optional site/dept/team. UNIQUE scope `(user_id, organization_id, site_id, department_id, team_id, role)`. Indexes: user+org, org+status.

### `aircraft` (extend)

| Column | PK/FK | Notes |
|--------|-------|-------|
| id | PK | |
| organization_id | index **tenant** (app FK) | Required |
| model_id | FK → aircraft_models.id | Manufacturer/model via join |
| fleet_id / operator_id | optional FKs | Must match org |
| home_base_site_id | **AVIOPEC facility_id** | Must be a site of the same org |
| serial_number | UNIQUE (organization_id, serial_number) | |
| manufacturer_serial | | MSN |
| current_location | | Free text / station |
| total_time | Numeric(12,2) | Hours |
| total_cycles | Integer | |
| status_code | FK → aircraft_statuses.code | See statuses below |
| status | | row active/archived (soft) |
| notes, year_built, timestamps | | |

Registration remains `registrations` (UNIQUE registration_mark globally today — known Mercury constraint).

**New status catalog rows (additive):** `awaiting_parts`, `awaiting_engineering`, `awaiting_inspection`, `aog`, `released`, `out_of_service`. Keep `active`, `maintenance`, `grounded`, `reserved`, `retired`.

### `aviopec_events` (new, immutable)

| Column | PK/FK | Notes |
|--------|-------|-------|
| id | PK | uuid |
| organization_id | index **tenant** | Required |
| facility_id | index | Optional site |
| actor_user_id | | Optional `org_users.id` |
| actor_username | | Snapshot |
| event_type | index | e.g. AIRCRAFT_CREATED |
| entity_type | | organization, facility, aircraft, finding, user, … |
| entity_id | | |
| occurred_at | index | UTC naive consistent with Mercury |
| metadata_json | Text | JSON object |
| source | | api / system |

Indexes:

- `(organization_id, occurred_at)`
- `(organization_id, entity_type, entity_id)`
- `(organization_id, event_type)`

**Immutable:** no UPDATE/DELETE endpoints; repository insert + select only. Not soft-deleted. Retention follows Mercury audit policy operationally (do not expose delete).

`ops_events` (findings package) is the richer operational store (`aircraft_id`, `finding_id`). Overlay mutations write `aviopec_events` and `record_audit`. Unify later; do not add a third domain event table.

---

## Already present — operational findings (`20260821_0024`)

Do **not** create placeholder `aviopec_*` duplicates. All tenant-owned. PK string uuid. `organization_id` required + indexed.

| Table | Role | Immutable / soft-delete |
|-------|------|-------------------------|
| `aviopec_numbering_rules` | Per-org finding number sequence | Soft via unused rows only |
| `aviopec_profiles` | Per-org job overlay (not login identity) | Soft `status` |
| `ops_findings` | Snag. UNIQUE `(organization_id, finding_number)` | Soft `status`; CLOSED becomes read-only (`immutable`) |
| `ops_finding_transitions` | Status history | Append-only |
| `ops_work_items` | Child work. UNIQUE `(finding_id, sequence_number)` | Soft `status` |
| `ops_maintenance_actions` | Structured technician record | Append-only |
| `ops_technical_references` | Citations | History retained |
| `ops_attachments` | Evidence metadata | No casual delete API |
| `ops_signatures` | Sign-off snapshots | **Immutable** |
| `ops_inspection_cycles` | Accept/reject; UNIQUE `(work_item_id, cycle_number)` | **Immutable cycles** |
| `ops_technical_records` | Close pack. UNIQUE `(organization_id, record_number)` | **Immutable** |
| `ops_events` | Operational timeline | **Immutable** |

---

## Tenant identifier rule

Every operational AVIOPEC row except:

- shared catalogs (`manufacturers`, `aircraft_models`, `aircraft_statuses`, `platform_role_templates`)
- login identity (`org_users` — bound via memberships)

**must store `organization_id`** and every repository list/get must include it (get-by-id: load then `assert_resource_visible`).

---

## Soft-delete vs immutable

| Kind | Rule |
|------|------|
| Organization, facility, user, aircraft | Soft: `status` (and platform facilities `deleted_at`) |
| Membership | `status=inactive` |
| Domain events, audit, signatures, inspections, technical records, status history | **No delete**. No update of signed payload. |
| Findings after CLOSED | Read-only on normal edits; controlled reopen (`REOPENED`) and amendment rows |

---

## Migration

- Alembic `20260821_0024` — org/site/aircraft Alpha columns + findings/`ops_*` tables + numbering + profiles
- Alembic `20260821_0025` — `org_users` profile fields + `aviopec_events` + related indexes (`down_revision` `20260821_0024`)
- Alembic `20260821_0026` — `independent_inspection_required`, numbering `sequence_length` / facility token, signature `authorization_snapshot`
- Alembic `20260822_0027` — numbering tokens, finding reopen columns, inspection policies, technical-record revisions, record amendments, authorization notes/facility
- SQLite: `ensure_schema()` ALTERs for new columns + `create_all` for new tables
