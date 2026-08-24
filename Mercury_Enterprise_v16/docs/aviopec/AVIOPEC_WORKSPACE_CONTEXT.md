# AVIOPEC Workspace Context

**Status:** Design only — not authorized for implementation  
**Reuse:** `org_users`, `memberships`, `GET/POST /api/v1/auth/context`, session `organization_id` / `site_id`

A person authenticates as **one global identity**. They operate in **one active workspace** at a time. Data from different tenants must never appear together by default.

---

## 1. Global user identity

**Today:** `org_users` — globally unique `username`, password/OIDC, `platform_role`, `status`.

Keep this as the login principal. Do **not** require a second account because someone works for two organizations.

Extend later (columns, not a new directory):

- `home_country` (declared; signal only)
- optional display identity independent of employment
- account-level status (`active` / `suspended`) already exists

Email is not unique today — do not use email as a tenant key.

---

## 2. Workspace / operating context

A **workspace context** is the hat the session is wearing:

| `workspace_kind` | Bound object | Data plane |
|------------------|--------------|------------|
| `ORGANIZATION` | `organizations.id` + optional `org_sites.id` | Employer/operator/MRO/OEM/supplier ops |
| `INDIVIDUAL` | personal org *or* user-scoped personal space | Profile, resume, personal pubs, jobs, personal AI |
| `TRAINING` | training organization | Synthetic fleet / learn |
| `AUTHORITY` | authority organization + active mandate/case | Mandate-scoped evidence |
| `SUPPORT` | support grant | Minimum necessary customer scope |
| `AUDIT_ROOM` | `audit_room.id` | Time-boxed external review |

**Today** the session only stores `organization_id` + `site_id` (implicitly `ORGANIZATION`). API keys cannot switch context.

### Recommended reuse for INDIVIDUAL

Give each individual a first-class `organizations` row with `organization_type=individual` (type already exists on organizations). Then existing tenant predicates apply. Employer findings stay on the employer `organization_id`. **Do not** store employer `ops_findings` on the personal org.

### Active vs default context

| Field | Meaning |
|-------|---------|
| `active_context` | Server session only; what this request uses |
| `default_context` | Membership or user preference for next login |
| Context switch | Explicit user action; audited (`auth.context` already) |

Never infer context from `Referer`, client JSON `organization_id`, or “last used in localStorage” without a server session update.

---

## 3. Multi-organization person (required scenario)

```
Kasra (org_users.username unique)
  memberships:
    Org A  type=COMPANY_EMPLOYEE  status=ACTIVE  site=YUL
    Org B  type=CONTRACTOR        status=ACTIVE  site=YYZ  expires=2026-12-31
    School C type=INSTRUCTOR      status=ACTIVE  workspace_kind=TRAINING
  individual org: type=individual (profile, pubs)
```

| Rule | Behavior |
|------|----------|
| Switch | User selects Org A → session org/site become A/YUL |
| Queries | Findings list is Org A only |
| Wrong tenant ID | 404 |
| Expired contractor | Cannot switch into Org B; cannot call Org B APIs |
| Individual home | Personal workspace has no `ops_findings` from A or B |

`effective_role_for_org` already computes a session role from memberships and **never elevates** a member to platform Administrator. Keep that.

---

## 4. Membership architecture

**Today (`memberships`):** `user_id`, `organization_id`, optional `site_id` / `department_id` / `team_id`, Mercury `role`, `status` (default `active`), timestamps, `notes`. Unique on `(user, org, site, dept, team, role)`.

**Extend (do not replace):**

| Field | Purpose |
|-------|---------|
| `membership_type` | COMPANY_EMPLOYEE, CONTRACTOR, STUDENT, … |
| `effective_at` / `expires_at` | Access window |
| `status` | INVITED, ACTIVE, SUSPENDED, EXPIRED, TERMINATED, REVOKED |
| `invited_by` / `approved_by` | Audit |
| `employment_relationship` | employee / contractor / temporary / placement / secondment (optional satellite) |

Role assignments remain membership.role + `aviopec_profiles` (per-org job) + optional `platform_custom_roles`. Permission extras remain `platform_temporary_access`. Aviation authorizations remain `personnel_authorizations` **on that org**.

### Status effects

| Status | Access | History |
|--------|--------|---------|
| INVITED | No ops APIs until accepted + ACTIVE | Invite audit |
| ACTIVE | Pipeline continues | — |
| SUSPENDED | DENY | Records remain |
| EXPIRED / TERMINATED / REVOKED | DENY | Signatures and `ops_events` stay attributable |

Job-of-work: a nightly or request-time check sets EXPIRED when `expires_at` passed (do not rely on the client).

---

## 5. Facility / site membership

Nullable `memberships.site_id` already means “org-wide if null, site-limited if set.” Keep that model.

Finding `facility_id` vs `org_sites.id` vs `platform_facilities` is **technical debt**. Access checks should treat **session site + membership site** as the operational facility scope. Do not invent a fourth facility table. A later mapping project may alias `platform_facilities.site_id` → `org_sites`.

---

## 6. Student / training environment

Students must not accidentally access live operational records.

### Preferred architecture: training **organization** + `workspace_kind=TRAINING`

- School is an `organizations` row (`organization_type` training/school).
- Synthetic aircraft, synthetic findings, simulated tasks live **in that tenant**.
- Same Postgres, same `ops_*` tables, **same tenant isolation** as production orgs.
- Instructor assignments, learning publications, quizzes, training records are school-scoped.
- Hard deny: `STUDENT` membership cannot call production org APIs. Even a mistaken `aviopec_role=technician` on a **production** org for a student must be refused by **account type + entitlement** (`LEARN` only) + eligibility.

### May training and production coexist in one database?

**Yes**, as separate `organization_id` values with existing predicates. Isolation requirements:

1. No cross-org queries (already).
2. No shared aircraft IDs across orgs (already org-scoped).
3. Entitlement `OPERATIONS` certifying features absent on training orgs **or** blocked for `STUDENT`.
4. Backup/restore and analytics jobs must not union training + production when building “fleet airworthiness” reports.
5. Optional later: separate schema/database for regulated airline production (premium dedicated env) — not required to start Learn.

**Avoid** a boolean `training_mode` on a live airline org that mixes synthetic and real tails in one findings list. If a school and an MRO are the same legal entity, still use **two organizations** (or two sites with a hard policy) rather than one mixed fleet.

### Instructor dual-hat

An instructor who also certifies at an MRO has **two memberships**. Production sign-off is only possible after switching to the MRO context, with that org’s personnel authorization and step-up. Training context never grants `work.sign` on live aircraft.

---

## 7. Individual professional accounts

Individual workspace contents (future products — not this design’s implementation):

- Professional profile, resume, qualifications (self-declared vs verified)
- Personal publication seats
- Job search (consent)
- Personal training
- Personal AI (L1 / entitled L2)
- Notifications

**Separation:** employer maintenance records are **company records**. Leaving Org A inactivates membership; Org A retains findings, signatures, and authorizations it issued. The individual retains self-declared credentials and personal files.

Portable qualifications are **copy-with-consent** or verification request — not silent reads of `personnel_*` in another tenant ([AVIOPEC_IDENTITY_ACCESS.md](AVIOPEC_IDENTITY_ACCESS.md)).

---

## 8. Context audit

Already: `auth.context` on switch.

Extend details (no secrets): `workspace_kind`, from_org, to_org, from_site, to_site, membership_id, reason if support grant.

Login should record `default_context` chosen. Failed switch (expired membership) is an authz failure audit.

---

## 9. Suggested next-checkpoint shape (when authorized)

1. Add `workspace_kind` (default `ORGANIZATION`) to the session record.
2. Extend `memberships` with type, dates, richer status.
3. Enforce expiry/status on `POST /auth/context` and on `require_session` for org-bound routes.
4. Tests: multi-org isolation, expired contractor, wrong context, student cannot hit production finding IDs (404), individual org has no employer findings.
5. Do **not** build Learn LMS, Jobs, or Authority Portal in that checkpoint.
