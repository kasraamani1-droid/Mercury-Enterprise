# AVIOPEC API

REST under `/api/v1`. Cookie session required. Authorization is server-side. OpenAPI: `/docs`.

Two complementary routers:

- `/api/v1/aviopec/*` — tenant overlay (org, facility, user, aircraft, overlay events)
- Findings workflow — `/api/v1/findings`, `/work-items`, `/inspections`, `/ops/*`

## Authentication

`POST /api/v1/auth/login` `{operator, password}` → HttpOnly session cookie.

Demo AVIOPEC operators (password = `MERCURY_AUTH_PASSWORD`):

| Operator | Session role | Aviation profile |
|----------|--------------|------------------|
| `aviopec-admin` | Administrator | administrator |
| `aviopec-supervisor` | Operator | supervisor |
| `aviopec-tech` | Operator | technician |
| `aviopec-inspector` | Reviewer | inspector |
| `aviopec-viewer` | Viewer | readonly |

Switch tenant: `POST /api/v1/auth/context` `{organization_id, site_id}`. Demo org `org-aviopec-demo`, site `site-aviopec-yul`.

## Overlay (`/api/v1/aviopec`)

| Method | Path | Permission |
|--------|------|------------|
| GET | `/permissions` | authenticated |
| GET/POST | `/organizations` | view / `organization.manage` |
| GET/POST | `/facilities` | view / `facility.manage` |
| GET/POST | `/users` | view / `user.manage` |
| GET/POST/PATCH | `/aircraft` | `aircraft.view` / create / edit |
| GET | `/events` | `audit.view` |

Cross-tenant get-by-id returns **404**. Querying another `organization_id` returns **403**.

## Finding workflow

| Method | Path | Notes |
|--------|------|-------|
| GET | `/ops/me` | Profile + granted permissions |
| GET | `/ops/dashboard` | Role-aware queues |
| POST | `/ops/ai/assist` | Advisory only; cites tenant records |
| GET/POST | `/findings` | List/filter (`q`, status, ATA, aircraft, assigned, unassigned) |
| GET/PATCH | `/findings/{id}` | Closed findings reject PATCH with 409 |
| POST | `/findings/{id}/assign` | OPEN/ASSIGNED only |
| POST | `/findings/{id}/close` | All work closed + accepted inspection |
| POST | `/findings/{id}/cancel` | OPEN/ASSIGNED only |
| POST | `/findings/{id}/work-items` | Additional steps |
| POST | `/work-items/{id}/start` | OPEN/ASSIGNED/REJECTED → IN_PROGRESS |
| POST | `/work-items/{id}/complete` | IN_PROGRESS → COMPLETED |
| POST | `/work-items/{id}/block` | Requires reason |
| POST | `/work-items/{id}/sign` | `confirm: true`; immutable |
| GET | `/work-items/{id}` | Tenant-scoped |
| POST | `/work-items/{id}/maintenance-actions` | Structured action |
| GET | `/maintenance-actions/{id}` | Tenant-scoped |
| POST | `/references` | Link to finding or work item |
| GET | `/references/{id}` | Tenant-scoped |
| POST | `/attachments` | Metadata (path/URL) |
| GET | `/attachments/{id}` | Tenant-scoped |
| GET | `/signatures/{id}` | Tenant-scoped; no PATCH |
| GET | `/inspections` | Filter by status / finding |
| GET | `/inspections/{id}` | Includes finding detail |
| POST | `/inspections/{id}/accept` | `confirm: true`; eligibility |
| POST | `/inspections/{id}/reject` | `confirm` + `rejection_reason` |
| GET | `/technical-records` | Closure snapshots |
| GET | `/ops/events` | Canonical `ops_events` (`event_type`, `since`, `until`, `limit`, `offset`). Prefer this over `/events`, which collides with the connectors event bus. |
| GET | `/aircraft/{id}/timeline` | Projection of `ops_events` (`event_type`, `since`, `until`, `limit`, `offset`) |

Errors: 400 validation, 401 unauthenticated, 403 permission, 404 unknown or other-tenant, 409 illegal lifecycle / immutable record.

AI `POST /ops/ai/assist` always returns `advisory_only: true` and the safety disclaimer. It does not invent document numbers.

## Filtering

Finding list: `aircraft_id`, `status`, `assigned_user`, `ata_chapter`, `priority`, `q`, `unassigned`, `limit`, `offset`.
