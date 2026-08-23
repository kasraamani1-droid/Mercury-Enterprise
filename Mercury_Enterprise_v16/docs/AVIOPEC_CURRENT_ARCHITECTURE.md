# AVIOPEC Current Architecture

**Inspected:** 2026-08-22  
**Repository:** Mercury Enterprise V2.0 (package 16.0.0)  
**Product overlay:** AVIOPEC — Aviation Operations Platform Ecosystem  

This report describes the **existing** Mercury codebase as found in the repository. It is not the AVIOPEC target design. See `AVIOPEC_TARGET_ARCHITECTURE.md` for the recommended Alpha overlay.

---

## Existing Stack

### Frontend

| Item | Reality |
|------|---------|
| Framework | **Vanilla JavaScript** (no React/Vue/Angular/Next). Workspace rule: do not introduce SPA frameworks. |
| Shell | `frontend/index.html` + `frontend/js/app.js` (UX 2.0 / UX2) |
| Object UI | Workspace Engine under `frontend/js/workspace-engine/` |
| Design system | `frontend/css/design-system.css`, `components.css`, `ux2-shell.css`, `workspace-engine.css` |
| API client | `frontend/js/api.js`, `frontend/js/ux2/api.js` |
| Realtime | `frontend/js/websocket.js` → `/api/v1/ws` |
| Local dual-process | `frontend/js/config.local.js` points UI at FastAPI `:8000` |
| Tests | No `package.json` / Jest / Playwright. Frontend contracts are asserted from Python tests that read JS source. |

Primary UI modules: command center, incidents, maintenance, planning, logistics, personnel, publications/library, twin, copilot, timeline, enterprise dashboards.

### Backend

| Item | Reality |
|------|---------|
| Framework | **FastAPI** (`backend/app/main.py`) |
| Language | Python 3, Pydantic v2 |
| Process | Single worker (Compose). Sessions: in-memory or Redis. |
| Layout | Domain packages under `backend/app/<domain>/` with `models.py`, `schemas.py`, `repository.py`, `service.py`, `router.py` |
| API prefix | `/api/v1` |
| Docs | OpenAPI `/docs` (Swagger) and `/redoc`; enrichment in `backend/app/openapi_docs.py` |

Dependencies (`backend/requirements.txt`): FastAPI, Uvicorn, SQLAlchemy 2, Alembic, Pydantic 2, psycopg, pytest, httpx2, Prometheus, python-multipart, Redis, argon2-cffi, PyJWT, fakeredis.

### Database

| Item | Reality |
|------|---------|
| Production | **PostgreSQL** via `DATABASE_URL=postgresql+psycopg://…` |
| Local / pytest | **SQLite** default `sqlite:///./mercury.db`; `ensure_schema()` + `create_all` |
| ORM | **SQLAlchemy 2.0** mapped classes (`Mapped` / `mapped_column`) |
| Migrations | Alembic under `backend/alembic/versions/` (linear chain; head `20260822_0027`) |
| IDs | String PKs (`uid()` UUID or stable public ids such as `org-aviation-east`) |

### Authentication

| Item | Reality |
|------|---------|
| Operator sessions | Opaque **HttpOnly cookie** (`MERCURY_SESSION_COOKIE`, default `mercury_session`). Not JWT access/refresh. |
| Password hashing | **Argon2id** (`argon2-cffi`); legacy SHA-256 rehashed on verify |
| Directory | `org_users` + in-memory `operator_store` hydrated from DB |
| Login | `POST /api/v1/auth/login` with operator + password |
| Optional SSO | OIDC authorization-code + PKCE (`MERCURY_AUTH_MODE`, JWKS). Production HTTPS can require OIDC. |
| Machine auth | Optional `MERCURY_API_KEY` (`X-API-Key` / Bearer) |
| MFA | `platform_mfa_enrollments` table exists; runtime MFA not enforced |

### API

REST under `/api/v1`. Representative routers:

- Auth, incidents, approvals, alerts, dashboard, decisions, audit, reports (`main.py`)
- Organizations / sites / memberships (`org/`)
- Fleet / aircraft / registrations (`fleet/`)
- Components, publications, personnel, maintenance, work orders, planning, logistics
- Platform foundation (`/api/v1/platform`)
- Marketplace, OEM, authority, fabric, ecosystem, connect, network, twin, plugins, event fabric
- WebSocket `/api/v1/ws`

Validation: Pydantic request bodies. Pagination: `limit`/`offset` via `clamp_page`. Errors: 401/403/404/409/422; cross-tenant get-by-id typically **404** (IDOR).

### Testing

| Item | Reality |
|------|---------|
| Runner | `pytest` in `backend/tests/` |
| Client | FastAPI `TestClient` |
| Baseline (2026-08-21, before AVIOPEC foundation) | **715 passed, 2 failed, 1 skipped** |
| After AVIOPEC foundation (`afcfe68`) | **731 passed, 1 skipped** |
| After this hardening session | AVIOPEC+migrations **44 passed, 1 skipped**; remaining Mercury **698 passed** then closed-loop pagination fix **passed**. Isolated pytest SQLite: `backend/tests/_mercury_pytest.db`. |
| Pre-existing failures | `test_work_order_list_filters_open_context_and_rbac` and `test_closed_loop_c_gmea_api_walk` failed on long-lived `mercury.db` missing `wo-demo-powerplant` / `WP-DEMO-001`. Pytest now uses `backend/tests/_mercury_pytest.db` unless `DATABASE_URL` is PostgreSQL or `MERCURY_TEST_KEEP_DATABASE_URL=1`. |
| Frontend | Python tests that inspect JS strings (no browser suite in-repo) |
| Migrations | `test_postgresql_migrations.py` (Alembic chain on SQLite batch; optional live Postgres) |

### Deployment

| Item | Reality |
|------|---------|
| Local Windows | `START_ALL.bat` / SQLite / frontend `:3000` + API `:8000` |
| Compose | `docker-compose.yml`: postgres, backend, frontend (NGINX reverse-proxies `/api`) |
| Production | `docker-compose.production.yml` + Let's Encrypt (`docs/pilot/`, `docs/security/HTTPS.md`) |
| Backend port | Not published on host in production Compose |
| Secrets | `.env` (not committed). Template: `.env.example` |
| Backup | `scripts/backup_database.sh` / restore; optional backup key file |

---

## Directory Structure (runtime)

```
backend/app/          FastAPI application
  core/               config, logging, health, metrics
  security/           sessions, operators, RBAC, OIDC, CSRF, rate limit
  org/                companies, organizations, sites, memberships
  fleet/              manufacturers, models, aircraft, registrations
  components/         ATA, serialized components, configuration
  publications/       technical library metadata
  personnel/          employees, qualifications, authorizations, stamps
  maintenance/        tasks, certification, logbook, signatures
  work_orders/        packages, orders, job cards
  planning/           programs, MPD, AD/SB/EO, deferred defects, forecast
  logistics/          warehouse, inventory, purchasing, tools
  platform/           facilities (buildings), custom roles, workflow, files, search
  event_fabric/       durable enterprise events (catalog, DLQ, replay)
  aviopec/            tenant overlay: orgs/facilities/users/aircraft/events/permissions/workflow
  findings/           operational findings, work, sign-off, inspection, technical records, ops_events
  models.py           incidents, evidence, timeline_events, audit_events
frontend/             vanilla JS operator UI
docs/                 product + engineering documentation
deploy/               NGINX / TLS
```

---

## Existing Core Features

These already work in the repository (APIs + seed data + tests, except the two demo WP/WO seed failures noted above):

1. **Operator authentication** — password session cookie; optional OIDC; Argon2id; rate-limited login.
2. **Session RBAC** — Administrator / Operator / Reviewer / Viewer with `PERMISSIONS_BY_ROLE` plus platform temporary/custom overlays (`PermissionService`).
3. **Multi-tenant organizations** — Company → Organization → Site → Department → Team; memberships; context switch `POST /api/v1/auth/context`.
4. **Tenant isolation (command + many domain APIs)** — `assert_org_access` / `assert_resource_visible`; incident writes via `_get_scoped_incident`; WebSocket incident fan-out org/site scoped.
5. **Fleet registry** — shared manufacturer/model/status catalog; org-scoped operators, fleets, aircraft, registrations; list queries filtered by `organization_id`.
6. **Aircraft configuration** — components, ATA, install/remove history.
7. **Publications / technical library** — org-scoped metadata, revisions, locators.
8. **Personnel** — employees, qualifications, authorizations, digital stamps; linked to usernames.
9. **Maintenance task engine** — tasks, certification chain, technical logbook, digital signatures.
10. **Work packages / work orders / job cards** — technician/QA/ACA execution path.
11. **Planning** — programs, MPD, checks, AD/SB/EO, MEL/CDL, **deferred defects** (UI “Finding” objects), forecast, hangar/workforce lines.
12. **Logistics** — warehouses, part master, stock, tools, purchasing.
13. **Platform foundation** — API keys/PATs, MFA enrollment rows, **platform_facilities** (hangar/shop/station), role templates, custom roles, temp access, generic workflow engine, notifications, versioned files, search index, settings/flags.
14. **Audit log** — `audit_events` via fail-closed `record_audit` on many mutations; site-scoped operator list; admin cross-site.
15. **Incident command** — incidents, evidence, timeline events (security/ops incidents — **not** AVIOPEC maintenance findings).
16. **Event fabric** — in-process event framework + durable fabric catalog (`FindingRaised` / `FindingClosed` exist as catalog types, not AVIOPEC finding workflow).
17. **Observability** — `/health` `/ready` `/live` `/metrics`; JSON logs.
18. **Security edge** — CORS allow-list, CSRF, security headers, TLS profile, secret gating in production.
19. **AVIOPEC tenant overlay** — `/api/v1/aviopec` organizations, facilities, membership-scoped users, aircraft, GET-only events, permission catalog; server-side org isolation.
20. **AVIOPEC operational findings** — `/api/v1/findings` and related work/inspection/record APIs in `backend/app/findings/` (distinct from deferred defects).
21. **AVIOPEC administration & record control** — `/api/v1/aviopec/admin` organization/facility/personnel/numbering/inspection-policy/authorizations/audit; controlled reopen (`REOPENED`) and technical-record amendments/revisions.

---

## Existing Models Relevant to AVIOPEC

| AVIOPEC concept | Existing table / model | Notes |
|-----------------|------------------------|-------|
| Organization | `organizations` (`org/models.py`) | Nested under `companies`. Extended with legal_name, display_name, organization_type, country. Overlay API `/api/v1/aviopec/organizations`. |
| Facility (airport / station) | `org_sites` | Session `site_id`. Extended with airport_code, city, country. Overlay `/api/v1/aviopec/facilities`. |
| Facility (building) | `platform_facilities` | Hangar/shop/station/warehouse/office; optional `site_id`; soft-delete `deleted_at`. |
| User | `org_users` | Global username; **not** org-owned. Extended with first_name, last_name, employee_number, job_title, primary_facility_id. |
| Tenant–user link | `memberships` | user_id + organization_id + optional site/dept/team + session role. |
| AVIOPEC job overlay | `aviopec_profiles` | Per-org aviation role (technician/inspector/…) used by `findings/authz.py`. |
| Employee / AME record | `personnel_employees` | Org-scoped; employee_number; qualifications/authorizations. |
| Aircraft | `aircraft` | Org-scoped. Extended with current_location, total_time, total_cycles. `facility_id` aliases `home_base_site_id`. Overlay `/api/v1/aviopec/aircraft`. |
| Finding (UI name / MEL) | `deferred_defects` | MEL/CDL deferral. Number like `DD-1001`. **Not** AVIOPEC snags. |
| Finding (AVIOPEC snag) | `ops_findings` | `/api/v1/findings`. Numbering via `aviopec_numbering_rules`. |
| Work (AVIOPEC) | `ops_work_items`, `ops_maintenance_actions` | Child of finding. Distinct from MRO job cards. |
| Work (MRO) | `work_orders`, `job_cards`, `maintenance_tasks` | Existing Mercury execution path. |
| Signatures (AVIOPEC) | `ops_signatures` | Immutable finding/work sign-off snapshots. |
| Inspection (AVIOPEC) | `ops_inspection_cycles` | Accept/reject/rework cycles. |
| Technical record (AVIOPEC) | `ops_technical_records` + `ops_technical_record_revisions` + `ops_record_amendments` | Original snapshot is never overwritten. Revisions on reclose. Amendments are annotations. |
| Inspection policy | `organizations.independent_inspection_required` + `aviopec_inspection_policies` | Alpha enforcement is organization-scoped. |
| Technical record (MRO) | `technical_log_entries` | Existing logbook. |
| Domain events | Canonical `ops_events`; overlay `aviopec_events` dual-writes | Aircraft timeline reads `ops_events`. `GET /api/v1/ops/events` is the ops audit list. |
| Timeline | `timeline_events` (incidents) plus findings `/api/v1/aircraft/{id}/timeline` from `ops_events` | Incident timeline is the wrong aggregate for maintenance. |
| Attachments | `platform_file_objects`, incident `evidence`, `ops_attachments` | Finding evidence metadata exists in ops_attachments. |
| Incidents | `incidents` | Command/security incidents. Do **not** reuse as maintenance findings. |

---

## Reusable Components (must remain)

Do not rewrite or replace these; AVIOPEC should **extend** them:

- FastAPI + vanilla JS architecture and folder layout
- SQLAlchemy 2 + Alembic dual path (Postgres prod / SQLite dev)
- Session cookie auth, Argon2id, OIDC hooks, `operator_store`
- `OrganizationService.assert_org_access` / `assert_resource_visible` / `assert_site_in_org`
- `PermissionService` + `runtime_authz.require_allowed`
- `record_audit` (fail-closed audit)
- Fleet aircraft registry (org-scoped CRUD + registration uniqueness)
- Org hierarchy and memberships
- Platform facilities (physical buildings) and role templates
- Personnel qualifications / authorizations (**Alpha eligibility** for technician sign-off and inspector decisions)
- Publications metadata (future technical references)
- Work order / job card / logbook (future mapping, not Alpha finding workflow)
- OpenAPI enrichment, rate limits, security headers, Compose/TLS deployment
- Workspace Engine object model (later Finding/Aircraft tabs)

---

## Technical Debt

### Duplicated logic

- Login helpers copied across nearly every test file (`login_as`).
- Audit wrappers duplicated per router (`_audit` in fleet, `_audit_org` in org, platform `_audit_required`).
- Event emission split across `record_audit`, `event_framework.publish_sync`, Event Fabric, **`aviopec_events`** (overlay compatibility), and **`ops_events`** (canonical operational store; overlay dual-writes here).
- “Finding” in the UI is a deferred defect; Event Fabric catalog also has `FindingRaised`; AVIOPEC snags are `ops_findings` — three different meanings.
- Authorization split: `aviopec/authorization.py` (session role matrix) vs `findings/authz.py` (intersect with `aviopec_profiles`). Permission **names** are now aliased (`finding.view`/`finding.read`, `inspection.view`/`inspection.read`).
- Finding state machine: **IMPLEMENTED** — `findings` calls `aviopec.workflow.transition_finding_status`. Direct `finding.status = CLOSED` paths were removed.

### Oversized files

| File | Approx. lines |
|------|----------------|
| `backend/app/logistics/service.py` | 3762 |
| `backend/app/main.py` | 2071 |
| `backend/app/planning/service.py` | 1948 |
| `backend/app/maintenance/service.py` | 1296 |
| `backend/app/platform/service.py` | 1217 |
| `backend/app/work_orders/service.py` | 1175 |

`main.py` still hosts incidents, auth, dashboard, and WebSocket. Do not rewrite it for AVIOPEC; add a dedicated package instead.

### Weak data modeling (for AVIOPEC)

- Organization/site/user/aircraft Alpha columns now exist; Company remains an extra Mercury layer.
- Users are still not tenant-owned; isolation is membership-only (correct for multi-org humans).
- `organization_id` on fleet tables is a string index, not a SQL FK (application-enforced).
- Deferred defect statuses (`open|deferred|…`) remain a separate MEL concept from `ops_findings`.
- Dual event stores remain (`aviopec_events` overlay + canonical `ops_events`). Overlay dual-writes into `ops_events`. Do not add a third findings table or a third event table.

### Security concerns

- `GET /api/v1/org/users` lists **all** directory users (administrator-gated, **not org-scoped**).
- Session roles are four coarse buckets; aviation personas are documentation + templates, not runtime principals.
- Temporary/custom role overlays exist but custom role assignment is incomplete (“role:code” via temp grants).
- Alerts and some command stores remain in-process (not AVIOPEC Alpha).
- `datetime.utcnow()` used widely (naive UTC); deprecation warnings in tests.
- Platform MFA enrollment does not enforce MFA at login.

### Hardcoded values

- Seed org/site ids (`org-aviation-east`, `site-cyul`, …) appear in code, docs, and some audit fallbacks.
- Login rate-limit audit in `main.py` stamps `org-aviation-east` / `site-cyul` when identity is unknown.
- API key default org/site in `.env.example`.

### Missing validation / authorization gaps

- Finding-style deferred defects can be created with a client-supplied `defect_number`; no org numbering scheme.
- Membership roles cannot be Administrator (good) but AVIOPEC job titles (Technician, Inspector) are not first-class permissions.
- Catalog writes (manufacturers/models) require platform admin — correct; aircraft writes use `fleet.manage` (Operator+), not `aircraft.create` as a distinct grant.

### Tenant isolation

- **Exists** for organizations, fleet lists, aircraft get-by-id, incidents, many domain modules.
- Residual: global user directory listing; some in-memory command features; Event Framework in-process history is not a tenant-durable store.
- Fleet `organization_id` is not a foreign key — orphaned org ids possible.

### Missing tests (AVIOPEC-shaped)

- Foundation overlay isolation/permission tests live in `tests/test_aviopec_foundation.py`.
- Finding E2E + east-operator isolation live in `tests/test_aviopec_alpha.py`.
- Hardening matrix (nested IDOR, eligibility, numbering, timeline filters) live in `tests/test_aviopec_hardening.py`.
- Administration / reopen / amendment / numbering preview live in `tests/test_aviopec_admin.py`.
- Pytest sets `MERCURY_EVENT_FABRIC_DUAL_WRITE=0` so SQLite request transactions are not locked by a second Event Fabric session. Production dual-write remains enabled by default.
- Closed-loop C-GMEA walk uses `limit=500` so demo `WP-DEMO-001` is not hidden by other suite-created packages.

### Fragile architecture

- Dual identity: `operator_store` vs `org_users.password_hash` (login uses DB via `authenticate_credentials`, roles still cached in memory).
- Dual facility concepts (`org_sites` vs `platform_facilities`) without a documented AVIOPEC mapping (until this program).
- Dual “finding” concepts (deferred defect UI vs `ops_findings`).
- Dual event systems (audit_events vs event_fabric vs in-memory framework vs aviopec_events vs ops_events).
- SQLite `ensure_schema` ALTERs vs Alembic — both must stay in sync for new columns.

---

## Current Security Approach (summary)

Server-side session RBAC, membership-gated org switch, org-scoped SQL on domain lists, IDOR 404 on cross-tenant get-by-id, fail-closed audit, Argon2id, cookie flags, CORS allow-list, rate limits, optional OIDC, optional API key. Authorization must never be UI-only. See `SECURITY.md` and `docs/engineering/TENANT_ISOLATION.md`.

## Current Deployment Assumptions

- Dev: SQLite + local Python HTTP frontend.
- Pilot/prod: Postgres + Redis (sessions/OIDC) + NGINX TLS.
- Single API worker until a shared session store is required.
- Not certified operational aviation software (`README.md`).
