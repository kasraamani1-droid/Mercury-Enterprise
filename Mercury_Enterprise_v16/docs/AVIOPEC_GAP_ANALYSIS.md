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

**Status: PARTIAL**

- **Current:** `PERMISSIONS_BY_ROLE` plus `PermissionService`. AVIOPEC strings (`organization.manage`, `aircraft.create`, `finding.close`, …) are merged into the session matrix. Helper `aviopec.authorization.require_permission`. Findings also use `findings/authz.py` intersected with `aviopec_profiles`.
- **Missing:** One authorization helper used by both overlay and findings. Operator/Reviewer matrix vs profile overlay can disagree.
- **Recommended:** Keep the existing RBAC engine. Point findings services at the same permission names. Do not invent a second RBAC store. Do not hardcode job titles in domain services.

## Tenant isolation

**Status: PARTIAL**

- **Current:** Membership-gated org switch; org-scoped fleet/planning/etc. Overlay APIs 404 get-by-id / 403 foreign `organization_id` query. Findings E2E denies east operator on demo-org findings. Documented in `docs/engineering/TENANT_ISOLATION.md`.
- **Missing:** SQL FK from tenant tables to `organizations.id`; global `GET /org/users`.
- **Recommended:** Keep the recipe: session user → org → scope query → 404 on cross-tenant IDs. Do not rely on UI filtering.

## Aircraft

**Status: PARTIAL**

- **Current:** Full registry plus current_location, total_time, total_cycles; facility_id alias; status catalog includes AOG / awaiting inspection / released / out of service. Overlay `/api/v1/aviopec/aircraft`. Get-by-id is tenant-checked.
- **Missing:** Aircraft overview UI still surfaces planning/deferred-defect chips more than open `ops_findings`.
- **Recommended:** Continue using `FleetService`. Do not clone a second aircraft table.

## Findings

**Status: PARTIAL**

- **Current:** `ops_findings` with title, ATA, zone, priority, severity, operational impact, assignment, due date, finding_number. APIs under `/api/v1/findings`. Demo seed (C-GAVP / Graphical WX). Mercury UI “Finding” remains `deferred_defects`; command `incidents` remain security/ops.
- **Missing:** Unify workflow with `aviopec/workflow.py`. Frontend Workspace object vs deferred-defect collision still needs product care.
- **Recommended:** **Do not** add `aviopec_findings`. **Do not** overload `incidents` or `deferred_defects`. Keep deferred defects for MEL. Extend `ops_findings`.

## Finding numbering

**Status: PARTIAL**

- **Current:** `aviopec_numbering_rules` per organization. Unique `(organization_id, finding_number)`.
- **Missing:** Org-configurable pattern UI; guaranteed `AVP-CL35-2026-######` product format in all orgs (demo org is seeded).
- **Recommended:** Keep the numbering service on `aviopec_numbering_rules`. Do not add a second counter table.

## Finding workflow

**Status: NEEDS_REFACTOR**

- **Current:** Official Alpha edges live in `aviopec/workflow.py` (CLOSED only from AWAITING_INSPECTION with inspection acceptance; CANCELLED from several states). Persistence uses `findings/constants.py` + `findings/workflow.py` (AWAITING_INSPECTION has no service edges; inspection service only; IN_WORK → ASSIGNED allowed).
- **Missing:** One transition function used by the findings service.
- **Recommended:** Point `findings` at `aviopec.workflow.transition_finding_status`. Do not use the generic platform workflow engine as the system of record.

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

- **Current:** `ops_attachments` plus `platform_file_objects` and incident evidence.
- **Missing:** Bytes storage policy for production object store; virus scan.
- **Recommended:** Reuse platform file storage; keep `ops_attachments` metadata. No new object store this session.

## Technician Sign-Off

**Status: PARTIAL**

- **Current:** Immutable `ops_signatures` on work items. Mercury digital stamps remain for MRO certification.
- **Missing:** Personnel-authorization eligibility gate on every sign-off.
- **Recommended:** Keep `ops_signatures` insert-only. Wire eligibility to personnel later.

## Inspection

**Status: PARTIAL**

- **Current:** `ops_inspection_cycles` accept/reject with reason; reinspection inserts a new cycle. Job-card inspection remains a separate MRO path.
- **Missing:** Align close-gate with `aviopec.workflow` (`inspection_accepted` flag).
- **Recommended:** Extend cycles. Do not add `aviopec_inspections`.

## Rejection / Rework / Reinspection

**Status: PARTIAL**

- **Current:** Finding reject → REWORK → new inspection cycle exists in `findings` services and `test_aviopec_alpha.py`.
- **Missing:** Same transition table as `aviopec/workflow.py` (CANCELLED from REJECTED/REWORK).
- **Recommended:** Unify the state machine; do not add a parallel loop.

## Closure

**Status: PARTIAL**

- **Current:** Findings close after inspection accept; technical record snapshot; row becomes immutable. Official helper still requires `inspection_accepted=True`.
- **Missing:** Single close function used by both packages.
- **Recommended:** Call `transition_finding_status(..., inspection_accepted=True)` from the findings close path.

## Technical Records

**Status: PARTIAL**

- **Current:** `ops_technical_records` snapshot at close. Mercury `technical_log_entries` remain logbook.
- **Missing:** PDF export.
- **Recommended:** Keep the snapshot table. PDF later.

## Aircraft Timeline

**Status: PARTIAL**

- **Current:** `/api/v1/aircraft/{id}/timeline` projects `ops_events`. Incident `timeline_events` remain security/ops.
- **Missing:** Overlay `aviopec_events` are not yet projected onto that timeline.
- **Recommended:** Unify event stores, then project one stream. Do not add a third timeline table.

## Audit Events

**Status: PARTIAL**

- **Current:** `audit_events` (Mercury). `ops_events` (findings timeline). `aviopec_events` (tenant overlay). Both domain stores dual-write `record_audit`. GET-only overlay events API.
- **Missing:** One append-only domain event table.
- **Recommended:** Prefer `ops_events` as the operational store (it already has aircraft_id/finding_id) and route overlay events into it, **or** keep `aviopec_events` only for org/facility/user/aircraft until a migration. Do not add a fourth store.

## Dashboards

**Status: PARTIAL**

- **Current:** `/api/v1/ops/dashboard` role queues plus UX2 **AVIOPEC** nav (Dashboard, Findings, My Work, Quality, Technical Records, Timeline, AI). Nav items filter on granted permissions. Aircraft object tab **Ops Findings** shows `ops_findings` and timeline.
- **Missing:** Permission customization UI per organization.
- **Recommended:** Keep binding dashboards to permissions, not job-title strings.

**Status: PARTIAL**

- **Current:** Operator dashboard summary, planning desk KPIs, logistics dashboard, UX2 workspaces, plus `/api/v1/ops/dashboard` role queues for findings.
- **Missing:** First-class UX2 navigation for Technician / Inspector / Supervisor without relying on demo seed users.
- **Recommended:** Do not visual-redesign this session. Bind dashboards to permissions, not job-title strings.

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

- **Current:** Broad backend suite plus `tests/test_aviopec_foundation.py` (org isolation, facility ownership, cross-tenant aircraft, permissions, append-only events, state machine) and `tests/test_aviopec_alpha.py` (finding lifecycle E2E).
- **Missing:** Browser E2E. Two pre-existing Mercury seed tests may fail (`WP-DEMO-001`, `wo-demo-powerplant`).
- **Recommended:** Do not claim the whole suite green while those seed tests fail; record them. Add tests for every new critical foundation change.

## Security

**Status: PARTIAL**

- **Current:** Strong session/OIDC/cookie/rate-limit/header baseline. Server-side RBAC. AVIOPEC granular grants on the session matrix. Finding rows become immutable after close.
- **Missing:** MFA enforcement; org-scoped Mercury `/org/users`; unified findings+overlay authorization.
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
| Permissions | PARTIAL |
| Tenant isolation | PARTIAL |
| Aircraft | PARTIAL |
| Findings | PARTIAL |
| Finding numbering | PARTIAL |
| Finding workflow | NEEDS_REFACTOR |
| Work Items | PARTIAL |
| Maintenance Actions | PARTIAL |
| Technical References | PARTIAL |
| Attachments | PARTIAL |
| Technician Sign-Off | PARTIAL |
| Inspection | PARTIAL |
| Rejection / Rework / Reinspection | PARTIAL |
| Closure | PARTIAL |
| Technical Records | PARTIAL |
| Aircraft Timeline | PARTIAL |
| Audit Events | PARTIAL |
| Dashboards | PARTIAL |
| Search | PARTIAL |
| AI foundation | PARTIAL (do not expand now) |
| Analytics foundation | MISSING |
| Testing | PARTIAL |
| Security | PARTIAL |
| Documentation | PARTIAL |
