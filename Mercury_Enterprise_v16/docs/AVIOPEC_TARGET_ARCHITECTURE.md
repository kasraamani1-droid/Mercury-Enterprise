# AVIOPEC Target Architecture (Alpha)

AVIOPEC Alpha is a **modular monolith** overlay on Mercury Enterprise: FastAPI + SQLAlchemy + vanilla JS. No microservices. No SPA rewrite. No second database.

The product is **operational objects, workflows, events, permissions, and traceable records** — not a page-centric CRUD app.

---

## Architectural decision

| Decision | Choice | Why |
|----------|--------|-----|
| Shape | Modular monolith (`backend/app/aviopec/` + extensions to `org`, `fleet`, `security`) | Matches the existing process model; Alpha does not need independent deployables. |
| Tenant key | `organization_id` | Already the Mercury tenant boundary. Site/facility is operational scope inside the org. |
| Facility | `org_sites` (AVIOPEC Facility) | Session already uses `site_id`. `platform_facilities` remain buildings (hangar/shop). |
| Users | `org_users` + `memberships` | Do not force a single `users.organization_id` PK; membership is the tenant grant. Profile fields live on `org_users`. |
| Aircraft | Existing `aircraft` | Extend columns; do not clone a registry. |
| Findings | Existing `backend/app/findings/` (`ops_*` tables) | Do **not** clone `aviopec_findings`. Do not reuse `incidents` or `deferred_defects`. |
| Events | **`ops_events` canonical timeline**; `aviopec_events` overlay dual-writes; `audit_events` compliance log | Do not add a third domain event table. |
| Authn | Preserve cookie sessions | Not broken. |
| Authz | Granular permissions on the existing role matrix | Job titles are not authorization. |

---

## Entity relationships (Alpha core)

```
Company (Mercury holding; keep)
  └── Organization                          tenant
        ├── Facility (org_sites)            airport / station
        ├── Department / Team               already exist
        ├── Membership ── OrgUser           tenant-aware user
        ├── PersonnelEmployee               certs / stamps (existing)
        └── Aircraft
              ├── Registration
              ├── Finding (`ops_findings`)
              │     ├── WorkItem
              │     │     └── MaintenanceAction
              │     ├── TechnicalReference
              │     ├── Attachment
              │     ├── Signature (immutable)
              │     ├── InspectionCycle (append-only)
              │     └── TechnicalRecord (produced at close)
              └── Event history (`ops_events` + overlay `aviopec_events`)
```

Required Alpha chain from the prompt:

**Organization → Facility → User → Aircraft → Finding → Work Item → Maintenance Action → Reference → Attachment → Signature → Inspection → Technical Record → Event / Audit History**

This session implements through **Aircraft**, plus permission, event, and finding **state-machine** foundations. The findings package already implements the rest of the Alpha object chain — next work is unification, not a second module.

---

## Tenant boundaries

1. **Organization** is the hard tenant. No query may return another org’s operational rows.
2. **Facility (`org_sites.id`)** is optional scope inside the org (home base, hangar station). Same airport code in two orgs are different rows.
3. **Users** may exist globally (login id) but **may only see orgs they have an active membership for**. Platform Administrator is the exception (directory role `Administrator`, never via membership elevation).
4. Cross-tenant resource ids: **404** on get-by-id (no existence leak). Explicit `organization_id` query for a foreign org: **403**.
5. Isolation is **server-side** (`assert_org_access` / `assert_resource_visible` + `organization_id` predicates). UI filters are never sufficient.

Enforcement recipe for every tenant-owned AVIOPEC endpoint:

1. Authenticated session (`require_session`).
2. Permission check (`require_permission`).
3. Resolve organization from session (optional override membership-checked).
4. Scope SQL by `organization_id`.
5. For writes, verify every FK (facility, aircraft, user) belongs to that organization.

---

## Permission architecture

Session roles remain:

| Session role | AVIOPEC jobs (mapping) |
|--------------|------------------------|
| Administrator | Organization admin |
| Operator | Technician, Supervisor, Planner, Engineer, Manager (Alpha) |
| Reviewer | Inspector / QA |
| Viewer | Read-only / customer |

Granular permissions (initial):

```
organization.manage
facility.manage
user.manage
aircraft.create  aircraft.view  aircraft.edit
finding.create   finding.view   finding.assign  finding.edit  finding.close
work.perform     work.sign
inspection.view  inspection.accept  inspection.reject
timeline.view    audit.view
```

Runtime: `PERMISSIONS_BY_ROLE` ∪ org-scoped temp/custom grants via `PermissionService`. Overlay code calls `aviopec.authorization.require_permission`. Findings currently also use `findings.authz.AviopecAuthz` (profile intersect). Next: one helper, same permission names. Never `if job_title == "Inspector"`.

Platform `role_templates` document aviation jobs; custom roles may grant extra AVIOPEC permissions later per organization.

---

## Workflow / state transitions (findings)

Official AVIOPEC Alpha finding lifecycle (canonical rules in `backend/app/aviopec/workflow.py`; findings persistence must adopt these edges):

```
OPEN → ASSIGNED → IN_WORK → AWAITING_INSPECTION
                              ├─(reject)→ REJECTED → REWORK → AWAITING_INSPECTION
                              └─(accept)→ CLOSED
OPEN / ASSIGNED / IN_WORK / REJECTED / REWORK → CANCELLED
CLOSED and CANCELLED are terminal.
```

### Allowed transitions

| From | To | Extra rule |
|------|----|------------|
| OPEN | ASSIGNED | |
| OPEN | CANCELLED | |
| ASSIGNED | IN_WORK | |
| ASSIGNED | OPEN | unassign (explicit) |
| ASSIGNED | CANCELLED | |
| IN_WORK | AWAITING_INSPECTION | |
| IN_WORK | CANCELLED | |
| AWAITING_INSPECTION | REJECTED | inspection reject |
| AWAITING_INSPECTION | CLOSED | **only if** `inspection_accepted=True` |
| REJECTED | REWORK | |
| REJECTED | CANCELLED | |
| REWORK | AWAITING_INSPECTION | |
| REWORK | CANCELLED | |
| CLOSED | REOPENED | `finding.reopen` + reason; original closure preserved |
| REOPENED | ASSIGNED, IN_WORK, CANCELLED | New work after reopen |
| CANCELLED | — | none |

Arbitrary `status=` patches are forbidden. The only mutation path is `transition_finding_status(...)`. Every successful transition **must** emit `FINDING_STATUS_CHANGED` (and specialized types such as `FINDING_ASSIGNED` when applicable).

Work-item statuses (later): OPEN, ASSIGNED, IN_PROGRESS, BLOCKED, COMPLETED, AWAITING_INSPECTION, REJECTED, CLOSED — subordinate to the finding; they cannot close the finding by themselves.

---

## Event / audit architecture

### `aviopec_events` (tenant overlay) and `ops_events` (operational timeline)

Both are append-only. No update or delete API.

`aviopec_events` fields: `id`, `organization_id`, `facility_id`, `actor_user_id`, `actor_username`, `event_type`, `entity_type`, `entity_id`, `occurred_at`, `metadata_json`, `source`.

`ops_events` additionally stores `aircraft_id`, `finding_id`, `before_state`, `after_state`, `summary`.

Initial overlay event types:

- `ORGANIZATION_CREATED`
- `FACILITY_CREATED`
- `AIRCRAFT_CREATED`
- `AIRCRAFT_UPDATED`
- `FINDING_CREATED` / `FINDING_ASSIGNED` / `FINDING_STATUS_CHANGED` (when recorded by overlay helpers)
- `USER_CREATED` / `USER_MEMBERSHIP_GRANTED`

**Unification (next, not a third table):** write overlay org/facility/user/aircraft events into `ops_events` *or* project both stores in the timeline API. Prefer `ops_events` as the operational system of record because aircraft/finding FKs already exist there.

### `audit_events`

Keep `record_audit` for Mercury observability (action strings, site, outcome). Dual-write from AVIOPEC mutations.

Aircraft Timeline = query `ops_events` (and, until unified, overlay `aviopec_events`) where entity is the aircraft or a finding whose `aircraft_id` matches, ordered by `occurred_at`. Do not hand-copy events into a third timeline table.

---

## Immutable signed records (later modules)

When implemented:

- Signatures, inspection decisions, technical records, and audit/domain events are **insert-only**.
- Corrections = new row (amendment) with pointer to the prior record.
- Soft-delete is allowed on facilities/users/aircraft **operational** rows (`status=archived` or `deleted_at` where Mercury already uses it). It is **not** allowed on signatures, inspections, technical records, or `aviopec_events`.

---

## API structure

Keep existing `/api/v1/organizations`, `/api/v1/sites`, `/api/v1/fleet/*`.

Tenant overlay:

```
/api/v1/aviopec/organizations
/api/v1/aviopec/facilities
/api/v1/aviopec/users
/api/v1/aviopec/aircraft
/api/v1/aviopec/events          (GET only)
/api/v1/aviopec/permissions     (effective grants for the session)
```

Operational findings (already present — extend, do not replace):

```
/api/v1/findings
/api/v1/work-items
/api/v1/inspections
/api/v1/technical-records
/api/v1/ops/events              (ops_events; prefer this)
/api/v1/events                 (connectors event bus occupies this path first)
/api/v1/aircraft/{id}/timeline
/api/v1/ops/me
/api/v1/ops/dashboard
```

Conventions: Pydantic validation, pagination, 401/403/404/409/422, session cookie auth, org scope, OpenAPI tags.

---

## Frontend structure

Unchanged: vanilla JS, UX2 shell, Workspace Engine. Alpha foundation does **not** redesign navigation. Permission-aware AVIOPEC nav: Dashboard, Aircraft, Findings, My Work, Quality, Technical Records, Timeline, Administration.

---

## Service / domain layer

```
Router  →  AviopecService  →  OrgService / FleetService / EventRecorder
                ↓
         workflow.transition_finding_status   (canonical rules)
                ↓
         authorization.require_permission

Findings router → FindingsService → same workflow helper (target) + ops_events
```

Business rules (tenant, transitions, numbering) live in services, not in routers or the UI.

---

## Security boundaries

| Boundary | Control |
|----------|---------|
| Network | TLS in production Compose; CORS allow-list |
| Identity | Cookie session or configured API key |
| Authorization | Server-side permissions + membership |
| Tenant | `organization_id` on every operational row + query predicates |
| Data | Pydantic input limits; redaction on audit details |
| Records | Append-only events; future immutable signatures |
| Secrets | Environment variables only (`.env.example` has no live secrets) |

AI (future) is advisory only: it must not release aircraft, sign work, accept inspections, or invent technical references.

---

## Finding numbering

Format example: `AVP-CL35-2026-001284`  
Per-organization counter in `aviopec_numbering_rules`. Unique `(organization_id, finding_number)`. Do not add a second numbering table.

---

## What Alpha will not add

Payroll, ERP, procurement-as-product, crew scheduling, passenger booking, full LMS, CAD, billing, microservices, React, a second auth stack, or a rewrite of logistics/marketplace/twin programs.
