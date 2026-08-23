# AVIOPEC Gap Analysis

**Compared to:** AVIOPEC Master Build Prompt (Alpha)  
**Against:** Mercury Enterprise V2.0 as inspected 2026-08-21, including the operational findings package (`backend/app/findings/`) and the tenant overlay (`backend/app/aviopec/`).

Statuses: **EXISTS** · **PARTIAL** · **MISSING** · **NEEDS_REFACTOR**

Do not treat PARTIAL as a rewrite trigger. Extend working foundations. Do **not** create a second findings module or a third event store.

Three layers coexist:

1. **Mercury Enterprise** — auth, org/fleet/MRO, deferred defects, incidents.
2. **`findings/`** — Alpha maintenance objects (`ops_*` tables, `/api/v1/findings`, timeline, dashboards).
3. **`aviopec/`** — tenant overlay used as the reusable org/facility/user/aircraft/permission/event/workflow foundation.

---

## Organization

**Status: PARTIAL**

- **Current:** `organizations` under `companies`. Seeded `org-aviation-east` / `org-aviation-west` plus demo `org-aviopec-demo`. Fields include legal_name, display_name, organization_type, country. CRUD via `/api/v1/organizations` and overlay `/api/v1/aviopec/organizations`. Membership-filtered lists.
- **Missing:** Company remains an extra Mercury layer (keep it). No dedicated `organization.view` permission (reads use `aircraft.view`). Overlay create still attaches to an existing company.
- **Recommended:** Keep extending `organizations`. Do not add a second org table.

## Facility

**Status: PARTIAL**

- **Current:** `org_sites` is the operational facility (session `site_id`) with airport_code, city, country. Overlay `/api/v1/aviopec/facilities`. `platform_facilities` models hangars/shops inside an org.
- **Missing:** Product copy still uses “site” in Mercury APIs. Two concepts without a single UI name.
- **Recommended:** Treat **`org_sites` as AVIOPEC Facility**. Keep `platform_facilities` as buildings. Do not duplicate a third facilities table.

## Users

**Status: PARTIAL**

- **Current:** `org_users` now has first_name, last_name, employee_number, job_title, primary_facility_id. Tenant binding via `memberships`. Overlay `/api/v1/aviopec/users` lists/creates through memberships. `aviopec_profiles` is a per-org job overlay for findings authz. Personnel employees remain a separate HR/cert record.
- **Missing:** `GET /org/users` is still not membership-scoped. Login identity is global (by design). New overlay users are registered in `operator_store` as Viewer (same as Mercury `/org/users`); membership role is the org grant.
- **Recommended:** Keep memberships as the tenant relationship. Do not merge `aviopec_profiles` into `org_users`. Link personnel later for licenses.

## Authentication

**Status: EXISTS**

- **Current:** Cookie sessions, Argon2id, optional OIDC+PKCE, optional API key, rate limits, CSRF, production secret gating.
- **Missing:** Enforced MFA; org-branded login. Not required to replace auth for Alpha.
- **Recommended:** Preserve. AVIOPEC users must register into `operator_store` + `org_users` like existing `/org/users`.

## Roles

**Status: PARTIAL**

- **Current:** Four session roles (Administrator, Operator, Reviewer, Viewer). Aviation personas documented; `platform_role_templates` (technician, inspector, planner, platform.admin). Membership cannot assign Administrator.
- **Missing:** First-class Technician / Inspector / Supervisor / Engineer / Planner / Manager / Customer as session principals.
- **Recommended:** **Do not replace** the four session roles. Map AVIOPEC jobs onto them + granular permissions + templates. Inspector → Reviewer; Technician/Supervisor/Planner/Engineer → Operator; Customer → Viewer; org admin → Administrator.

## Permissions

**Status: IMPLEMENTED** (org-custom maps **PLANNED**)

- **Current:** Overlay catalog + findings `AviopecAuthz` with aliases (`finding.view`↔`finding.read`, `inspection.view`↔`inspection.read`). Defaults exist for administrator, manager, supervisor, technician, inspector, engineer, planner, readonly. Enforced in services, not the UI.
- **Missing:** Per-organization permission editor UI.
- **Recommended:** Keep permissions authoritative. Do not hardcode business rules to role name strings.

## Tenant isolation

**Status: IMPLEMENTED** for AVIOPEC ops APIs (**PARTIAL** for global Mercury `/org/users`)

- **Current:** Nested findings/work/action/reference/attachment/signature/inspection/record/timeline routes org-scope the parent chain and 404 cross-tenant ids. Attachment to `maintenance_action` / `inspection` is org-scoped.
- **Missing:** SQL FK from tenant tables to `organizations.id`; global `GET /org/users`.
- **Recommended:** Keep the recipe: session user → org → scope query → 404 on cross-tenant IDs.

## Finding numbering

**Status: IMPLEMENTED**

- **Current:** `aviopec_numbering_rules` per organization. Format `{prefix}-{type}-{year}-{seq}` (example `AVP-CL35-2026-001284`). Type token is the aircraft **model code**, not a hardcoded CL35. Sequence increment uses `SELECT … FOR UPDATE` on PostgreSQL; unique `(organization_id, finding_number)` plus create retry on IntegrityError. Administration UI + `POST /api/v1/aviopec/admin/numbering/preview` (does not consume sequence). Changing a rule does not renumber existing Findings. Sequence is never rewound. Collision check on the next formatted number.
- **Missing:** Per-entity numbering beyond findings (work orders, technical records besides `TR-{finding_number}`).
- **Recommended:** Keep the numbering service. Do not add a second counter table.

## Finding workflow

**Status: IMPLEMENTED**

- **Current:** `aviopec/workflow.py` is the only legal finding matrix. Findings service persists via `_transition_finding` → `transition_finding_status`. CLOSED requires `inspection_accepted=True`. CANCELLED allowed from OPEN/ASSIGNED/IN_WORK/REJECTED/REWORK/REOPENED. Controlled reopen: `CLOSED → REOPENED` (`finding.reopen` + reason). Original closure is preserved. Reclose writes a technical-record **revision**, not an overwrite.
- **Missing:** None for Alpha reopen/amendment. Broader amendment of signed fields remains annotation-only.
- **Recommended:** Do not add a second state machine. Do not reuse OPEN as a reopen state.

## Technician Sign-Off

**Status: IMPLEMENTED** (full licence LMS **PLANNED**)

- **Current:** `work.sign` plus active personnel, facility membership, and a current `stamp` or `aca` authorization. Signatures store identity + authorization snapshot + hash + revision. No update API.
- **Missing:** Licence category / aircraft endorsement checks.
- **Recommended:** Keep insert-only signatures. Corrections = new revision after rework.

## Inspection

**Status: IMPLEMENTED**

- **Current:** `inspection.accept` / `inspection.reject` plus personnel `independent_inspection` (or `inspector` / `aca`) authorization. Default org policy `organizations.independent_inspection_required=true`: the technician who signed cannot inspect. Administration UI + `PATCH /api/v1/aviopec/admin/inspection-policy` (reason required, audited). Cycles are append-only. Policy changes do not rewrite completed cycles.
- **Missing:** Scoped policies (work type, ATA, aircraft, customer, regulatory, task classification) — reserved `scope_type` values only.
- **Recommended:** Extend cycles. Do not overwrite rejected rows.

## Aircraft Timeline

**Status: IMPLEMENTED**

- **Current:** `GET /api/v1/aircraft/{id}/timeline` projects `ops_events` with pagination, event-type, and date filters. Overlay aircraft events dual-write into `ops_events`. Labels are human-readable.
- **Missing:** Richer UI grouping.
- **Recommended:** Do not add a third timeline table.

## Audit Events

**Status: IMPLEMENTED** (single physical table **PARTIAL**)

- **Current:** Canonical timeline = `ops_events`. Overlay `aviopec_events` dual-writes. Both dual-write Mercury `audit_events`. Taxonomy: `docs/AVIOPEC_EVENTS.md`. List path: `GET /api/v1/ops/events`. Mercury connectors occupy `GET /api/v1/events`.
- **Missing:** Dropping `aviopec_events` after a compatibility window; unifying the `/events` URL without breaking the connectors bus.
- **Recommended:** Do not add a fourth store.

## Aircraft

**Status: PARTIAL**

- **Current:** Full registry plus current_location, total_time, total_cycles; facility_id alias; status catalog includes AOG / awaiting inspection / released / out of service. Overlay `/api/v1/aviopec/aircraft`. Get-by-id is tenant-checked.
- **Missing:** Aircraft overview UI still surfaces planning/deferred-defect chips more than open `ops_findings`.
- **Recommended:** Continue using `FleetService`. Do not clone a second aircraft table.

## Findings

**Status: IMPLEMENTED** (MEL deferred-defect UI remains a **separate** Mercury concept — **PARTIAL** product naming)

- **Current:** `ops_findings` with title, ATA, zone, priority, severity, operational impact, assignment, due date, finding_number. APIs under `/api/v1/findings`. Demo seed (C-GAVP / Graphical WX). Workflow uses `aviopec/workflow.py`.
- **Missing:** Frontend Workspace object vs deferred-defect collision still needs product care.
- **Recommended:** **Do not** add `aviopec_findings`. **Do not** overload `incidents` or `deferred_defects`. Keep deferred defects for MEL. Extend `ops_findings`.

## Work Items

**Status: PARTIAL**

- **Current:** `ops_work_items` under findings (`/api/v1/work-items`). Job cards remain a different MRO concept.
- **Missing:** Optional link from a work item to a job card id.
- **Recommended:** Extend `ops_work_items`. Do not rename job cards.

## Maintenance Actions

**Status: PARTIAL**

- **Current:** Append-only `ops_maintenance_actions`. Mercury tasks/logbook remain MRO certification records.
- **Missing:** Richer structured fields / measurement validation as product grows.
- **Recommended:** Keep appending rows. Do not overwrite.

## Technical References

**Status: PARTIAL**

- **Current:** Publications library plus `ops_technical_references` on finding/work/action. AI assist is forbidden from inventing references.
- **Missing:** Optional FK to `publications` on every ops reference; revision snapshot enforcement.
- **Recommended:** Extend `ops_technical_references`. Do not add `aviopec_technical_references`.

## Attachments

**Status: PARTIAL**

- **Current:** `ops_attachments` plus `platform_file_objects` and incident evidence. Create is tenant-scoped through the parent finding/work/action/inspection. No public byte URLs in Alpha (metadata `storage_path` only).
- **Missing:** Bytes storage policy for production object store; virus scan.
- **Recommended:** Reuse platform file storage; keep `ops_attachments` metadata. No new object store this session.

## Rejection / Rework / Reinspection

**Status: IMPLEMENTED**

- **Current:** Reject keeps cycle 1. Rework emits `REWORK_STARTED`. Resubmit emits `REWORK_COMPLETED` and inserts cycle 2. Cycle 1 is never overwritten.
- **Missing:** None for Alpha loop integrity.
- **Recommended:** Do not add a parallel loop.

## Closure

**Status: IMPLEMENTED**

- **Current:** Close only via `transition_finding_status(..., inspection_accepted=True)` after accepted inspection. CLOSED remains read-only on normal edit endpoints. Controlled reopen: `POST /api/v1/findings/{id}/reopen` → `REOPENED` with reason; original closure preserved. Controlled amendment: `POST /api/v1/technical-records/{id}/amendments` (does not mutate snapshot JSON).
- **Missing:** None for Alpha reopen vs amendment distinction.
- **Recommended:** Do not PATCH closed findings. Do not collapse reopen into OPEN.

## Technical Records

**Status: IMPLEMENTED** (PDF **PLANNED**)

- **Current:** `ops_technical_records` JSON snapshot at first close. Reclose appends `ops_technical_record_revisions` without overwriting revision 1. Amendments are `ops_record_amendments`. UI shows original, revisions, and amendments.
- **Missing:** PDF export.
- **Recommended:** Keep the snapshot table. PDF later.

## Audit Events

**Status: IMPLEMENTED** (single physical table **PARTIAL**)

- **Current:** Canonical timeline = `ops_events`. Overlay `aviopec_events` dual-writes. Both dual-write Mercury `audit_events`. Administration audit UI: `GET /api/v1/aviopec/admin/audit`. Taxonomy: `docs/AVIOPEC_EVENTS.md`. List path: `GET /api/v1/ops/events`. Mercury connectors occupy `GET /api/v1/events`.
- **Missing:** Dropping `aviopec_events` after a compatibility window; unifying the `/events` URL without breaking the connectors bus.
- **Recommended:** Do not add a fourth store.

## Dashboards

**Status: PARTIAL**

- **Current:** `/api/v1/ops/dashboard` role queues plus UX2 **AVIOPEC** nav (Dashboard, Findings, My Work, Quality, Technical Records, Timeline, AI, Administration). Nav items filter on granted permissions (arrays supported). Aircraft object tab **Ops Findings** shows `ops_findings` and timeline.
- **Missing:** Per-organization custom permission-map editor.
- **Recommended:** Keep binding dashboards to permissions, not job-title strings.

## Search

**Status: PARTIAL**

- **Current:** `platform_search_documents`; technical library search; command palette object open.
- **Missing:** Finding number / ATA / technician / inspector filters as a product search.
- **Recommended:** Index AVIOPEC entities into platform search later; SQL filters on list endpoints first.

## AI foundation

**Status: PARTIAL**

- **Current:** Mercury AI engine/copilot plus advisory `/api/v1/ops/ai/assist` (no LLM certification).
- **Missing:** RAG over real technical publications.
- **Recommended:** Keep AI advisory-only. Do not expand this foundation session.

## Analytics foundation

**Status: MISSING** (data shape PARTIAL)

- **Current:** Structured planning/fleet fields exist; no AVIOPEC metrics product.
- **Recommended:** Prefer structured columns (ATA, hours, status) so later analytics do not parse prose. No analytics UI now.

## Testing

**Status: PARTIAL**

- **Current:** `tests/test_aviopec_foundation.py`, `tests/test_aviopec_alpha.py`, `tests/test_aviopec_hardening.py`, `tests/test_aviopec_admin.py` (admin authz, numbering preview, inspection policy, eligibility, reopen, amendment, audit isolation).
- **Missing:** Browser E2E. Two pre-existing Mercury seed tests may fail (`WP-DEMO-001`, `wo-demo-powerplant`).
- **Recommended:** Do not claim the whole suite green while those seed tests fail; record them.

## Security

**Status: PARTIAL**

- **Current:** Server-side RBAC; nested resource 404; personnel eligibility on sign/inspect; independent inspection default; immutable signatures/cycles/records/events. AI assist cannot sign, inspect, close, or cross tenants.
- **Missing:** MFA enforcement; org-scoped Mercury `/org/users`.
- **Recommended:** Keep the stack; close isolation gaps on every new endpoint.

## Documentation

**Status: PARTIAL**

- **Current:** Mercury engineering docs plus this AVIOPEC overlay set (`AVIOPEC_CURRENT_ARCHITECTURE.md`, gap, target, database plan, checklist).
- **Missing:** README still branded Mercury-only.
- **Recommended:** Keep Mercury docs. Treat AVIOPEC as an overlay, not a parallel architecture.

---

## Summary matrix

| Area | Status |
|------|--------|
| Organization | PARTIAL |
| Facility | PARTIAL |
| Users | PARTIAL |
| Authentication | EXISTS |
| Roles | PARTIAL |
| Permissions | IMPLEMENTED (custom maps PLANNED) |
| Tenant isolation | IMPLEMENTED (ops APIs); PARTIAL (`/org/users`) |
| Aircraft | PARTIAL |
| Findings | IMPLEMENTED |
| Finding numbering | IMPLEMENTED |
| Finding workflow | IMPLEMENTED (REOPENED) |
| Work Items | PARTIAL |
| Maintenance Actions | PARTIAL |
| Technical References | PARTIAL |
| Attachments | PARTIAL |
| Technician Sign-Off | IMPLEMENTED (licence LMS PLANNED) |
| Inspection | IMPLEMENTED |
| Rejection / Rework / Reinspection | IMPLEMENTED |
| Closure | IMPLEMENTED (controlled reopen) |
| Technical Records | IMPLEMENTED (PDF PLANNED; revisions + amendments) |
| Aircraft Timeline | IMPLEMENTED |
| Audit Events | IMPLEMENTED (admin UI; overlay table retained) |
| Administration | IMPLEMENTED (custom role maps PLANNED) |
| Dashboards | PARTIAL |
| Search | PARTIAL |
| AI foundation | PARTIAL (do not expand now) |
| Analytics foundation | MISSING |
| Testing | PARTIAL |
| Security | PARTIAL |
| Documentation | PARTIAL |
