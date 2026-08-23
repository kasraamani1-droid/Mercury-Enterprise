# AVIOPEC Administration

Administration is a **controlled records** layer on the existing AVIOPEC overlay. It does not replace Mercury SIM Admin (`admin` workspace). Frontend navigation is not authorization.

## Access

| Profile | Typical sections |
|---------|------------------|
| Administrator / Manager (`organization.manage`) | Organization, numbering, inspection policy, roles catalog, plus all below |
| Supervisor (`facility.manage`, `user.manage`, `audit.view`) | Facilities, Users & Personnel, Authorizations, Audit |
| Technician / Inspector / Viewer | No Administration nav. Direct API calls return **403**. |

Server-side enforcement uses `AviopecAuthz` (session role **intersected** with `aviopec_profiles`). Mercury Operator session grants such as `organization.manage` **do not** punch through a technician profile.

Inactive or suspended `aviopec_profiles` receive **no** ops grants, including Administrator session users who have an inactive profile.

Admin APIs are scoped to the **selected session organization**. Passing another `organization_id` returns **404**. Platform administrators must switch auth context; they cannot read another tenant by query parameter.

## UI

Workspace id: `aviopecAdmin` (`frontend/js/aviopec-admin.js`).

Sections:

- Organization
- Facilities
- Users & Personnel
- Roles & Permissions
- Numbering Rules
- Inspection Policy
- Authorizations
- Audit

## APIs (`/api/v1/aviopec/admin`)

| Method | Path | Permission |
|--------|------|------------|
| GET | `/organization` | `organization.manage` **or** `facility.manage` **or** `user.manage` |
| PATCH | `/organization` | `organization.manage` |
| GET/POST/PATCH | `/facilities` | `facility.manage` |
| GET/PATCH | `/personnel`, `/personnel/{username}` | `user.manage` |
| GET/POST | `/personnel/{username}/authorizations` | `user.manage` |
| PATCH | `/authorizations/{id}` | `user.manage` |
| GET | `/roles` | `organization.manage` (read-only catalog) |
| GET/PATCH | `/numbering` | `organization.manage` |
| POST | `/numbering/preview` | `organization.manage` |
| GET/PATCH | `/inspection-policy` | `organization.manage` |
| GET | `/audit` | `audit.view` (read-only) |

There is **no** DELETE for facilities or personnel. Status becomes `inactive` / `suspended`.

Request payloads cannot grant extra permissions. Role maps are not writable. Personnel PATCH accepts status only. Numbering PATCH cannot rewind the sequence.

## Organization settings

Editable: legal name, display name, organization type, country, status, default timezone. Changes emit `ORGANIZATION_UPDATED` (no `aircraft_id` — not on the aircraft timeline).

Numbering and inspection policy are shown as summaries; they are edited on their own pages.

## Facilities

Create / edit name, airport code, city, country, timezone, status. Deactivate instead of delete. Historical findings keep the facility id.

## Users & Personnel

List: name, employee number, email, facility, job title, aviation role, status (`ACTIVE` / `INACTIVE` / `SUSPENDED`), authorization status, nearest expiry.

Administrators cannot deactivate their own personnel record (409). Identity snapshots on historical sign-offs are unchanged when a person later becomes inactive.

## Roles & Permissions

GET `/roles` returns the default catalog grouped as Aircraft, Findings, Work, Inspection, Technical Records, Administration, Audit.

**Limitation (Alpha):** `editable: false`. Custom per-organization permission maps are not administered here so a user cannot grant themselves higher permissions from the UI. Server-side `AviopecAuthz` remains authoritative.

## Numbering rules

See `AVIOPEC_RECORD_CONTROL.md`. Preview uses a sample sequence (default `1284`) and **does not** increment `aviopec_numbering_rules.sequence`. Existing finding numbers never change.

## Inspection policy

Organization-scoped Alpha policy: **Independent Inspection Required** (default on). PATCH requires `change_reason`. Future `scope_type` values (work type, ATA, aircraft, customer, regulatory, task classification) are reserved and rejected in Alpha.

When enabled, the technician who signed applicable work cannot accept or reject that inspection cycle.

## Authorizations

Company operational authorizations only: `maintenance_signoff` / `stamp` / `aca` (sign-off), `inspector` / `independent_inspection` / `aca` (inspect), `supervisor`, `aircraft_release` (stored; aircraft release is not implemented).

These are **not** regulatory licences unless licence data is stored separately. Expired, inactive, or suspended authorizations deny controlled actions even if the user still has the matching permission. Permission without a current authorization is also denied.

## Audit

`GET /audit` filters: `since`, `until`, `actor_username`, `facility_id`, `event_type`, `entity_type`, `entity_id`.

Display: timestamp, actor, action, entity, metadata. Read-only. Tenant-scoped.

Organization-admin events (numbering, policy, generic permission catalog) stay here. Aircraft timeline only shows operational record events (`FINDING_REOPENED`, `RECORD_AMENDED`, `FINDING_RECLOSED`, `TECHNICAL_RECORD_REVISION_CREATED`, …).
