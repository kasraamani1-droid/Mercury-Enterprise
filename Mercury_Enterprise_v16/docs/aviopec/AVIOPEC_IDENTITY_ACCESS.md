# AVIOPEC Identity and Access

**Status:** Design only — not authorized for implementation  
**Reuse:** `org_users`, `memberships`, `aviopec_profiles`, `personnel_employees`, session cookie, `AviopecAuthz`  
**Canonical pipeline:** [AVIOPEC_ACCESS_CONTROL_ARCHITECTURE.md](AVIOPEC_ACCESS_CONTROL_ARCHITECTURE.md) · [AVIOPEC_WORKSPACE_CONTEXT.md](AVIOPEC_WORKSPACE_CONTEXT.md)

Authorization must **not** depend only on role names.

---

## 1. Identity layers (keep them separate)

| Layer | Existing object | Meaning |
|-------|-----------------|---------|
| **Global user identity** | `org_users` (username unique) | The person who can authenticate |
| **Organization membership** | `memberships` | Grant to enter a tenant |
| **Facility / site membership** | `memberships.site_id` + `org_sites` | Operational location scope |
| **Mercury session role** | Administrator / Operator / Reviewer / Viewer | Coarse platform bucket |
| **AVIOPEC job overlay** | `aviopec_profiles.aviopec_role` | technician, inspector, supervisor, … **per organization** |
| **Permissions** | `ROLE_PERMISSIONS` ∩ session ∩ `PermissionService` | What the API allows |
| **Employment / HR record** | `personnel_employees` | Org employee number, department |
| **Qualification / authorization** | `personnel_qualifications`, `personnel_authorizations`, stamps | Eligibility for controlled acts |
| **Active organization context** | `POST /api/v1/auth/context` | Which tenant this session is in |
| **Account / org status** | user + org + profile `status` | active / inactive / suspended |

Do **not** collapse these into one `users.role` column.

---

## 2. Account categories

Account category is a **label + default entitlement bundle + UX home**, not a permission.

### Enterprise

Airline, Operator, MRO/AMO, OEM/Manufacturer, Supplier, Training Organization, School, Recruitment organization, Other.

Maps to `organizations.organization_type` (already present) plus a future `account_category` on the org or billing account.

### Authority / regulatory

Aviation Authority, Regulator, Inspector, Licensing Officer, Authorized Auditor.

These identities **must not** use the operator Product UX as a superuser. They use the Authority Portal with mandates. See [AVIOPEC_AUTHORITY_ARCHITECTURE.md](AVIOPEC_AUTHORITY_ARCHITECTURE.md).

### Professional

Technician/AME, Inspector, Engineer, Quality, Planner, Technical records, and later Pilot only if a module requires it.

A professional identity is **global**. Employment is **per organization**.

### Education

Student, Instructor, School administrator. Students are blocked from live sign-off / inspection / closure even if someone assigns a technician profile in error (hard entitlement + eligibility deny).

### Individual

Independent professional, job seeker, publication subscriber, training subscriber.

---

## 3. Multi-organization person (required scenario)

Example: a technician authenticates as one global identity.

| Binding | Org A (MRO Montréal) | Org B (operator Toronto) | Individual |
|---------|----------------------|--------------------------|------------|
| Membership | active, site YUL | active, site YYZ | n/a |
| Profile | technician | technician | professional |
| Personnel | employee + stamp | contractor authorization | none |
| May see | Org A aircraft/findings only | Org B aircraft/findings only | own profile, jobs, pubs |

Switching context (`auth/context`) is the only way to change tenant. APIs ignore client-supplied `organization_id` unless membership-checked (today: foreign org → 404 on overlay admin).

**Never** union two organizations’ operational queries in one session.

---

## 4. Delegated administration

| Actor | May administer | Must not automatically receive |
|-------|----------------|--------------------------------|
| Platform directory Administrator | users, IdP, break-glass | Live `work.sign` / `inspection.accept` on an operator tenant |
| Tenant `organization.manage` | org settings, numbering, policy | Sign-off or inspection unless also eligible |
| `user.manage` / `facility.manage` | personnel status, facilities | Extra permissions beyond catalog |
| Authority admin | mandates and cases in their authority tenant | Operator aircraft by browsing |

This matches current AVIOPEC admin: **permission catalog is not writable by payload**; numbering sequence cannot rewind; inactive profiles receive no ops grants.

---

## 5. Authorization model (RBAC + ABAC)

### Evaluation order (every mutating ops API)

Canonical order is in [AVIOPEC_ACCESS_CONTROL_ARCHITECTURE.md](AVIOPEC_ACCESS_CONTROL_ARCHITECTURE.md). Condensed:

```
1. Authenticated session
2. MFA / session assurance (production/HTTPS: mandatory)
3. Active workspace context (server-side org/site)
4. Membership status / dates (future expiry)
5. Entitlement allows the feature (future)
6. Permission check (AviopecAuthz deny-closed when overlay profile exists)
7. Tenant + facility / aircraft / record scope
8. Workflow state (legal transition only)
9. Eligibility (personnel authorization, independence, expiry)
10. Geographic / risk policy (future)
11. Step-up for controlled actions
12. Audit + ops event
```

Frontend `perm` on nav items is a **hint**.

### Scopes

| Scope | Existing hook | Future |
|-------|---------------|--------|
| Tenant | `organization_id` on ops rows | keep |
| Facility | session `site_id`, finding `facility_id` | optional facility-limited memberships |
| Aircraft | `aircraft.organization_id`, finding.aircraft_id | assigned-aircraft ABAC |
| Record | technical record org + finding chain | classification |
| Qualification | `eligibility.py` | licence category / type rating |
| Workflow | `transition_finding_status` | unchanged |
| Regulatory | inspection policy | authority mandate |

### Least-privilege examples

**Technician Org A / Facility Montréal**

- Allowed: assigned work on aircraft in that org/facility when `work.perform` and eligibility.
- Denied: Org B fleet, Org A payroll, OEM manage, inspection accept, other technicians’ unassigned work (unless permission says otherwise).

**Inspector**

- Allowed: `inspection.accept` / `reject` when independent of the signing technician (policy) and authorization type matches.
- Denied: Start work / Save work as technician; OEM manage.

**Tenant administrator**

- Allowed: numbering, facilities, user status, audit view.
- Denied: automatic `work.sign` and `inspection.accept`. Today Administrator session **does** receive `ALL_OPS_PERMISSIONS` in `AviopecAuthz` — **this is a product-owner decision**. Recommended future: split **platform admin** from **operational certifying authority**. That change is **not** to be made in this design phase without explicit approval because it would alter the current Administrator overlay.

---

## 6. Professional credentials (future)

Store separately from employment.

| Field class | Examples |
|-------------|----------|
| Licence / rating / endorsement | AME licence, type rating, inspection authorization |
| Training | Initial, recurrent, expiry |
| Experience / skills | Self-declared vs verified |
| Documents | Scans with classification |
| Verification state | SELF_DECLARED / ORGANIZATION_VERIFIED / TRAINING_ORG_VERIFIED / AUTHORITY_VERIFIED |

**Unverified data must never be labeled certified.** UI copy: “Self-declared” vs “Verified by {org}” vs “Verified by {authority}”.

Portable credentials are a **copy-with-consent** or **verification request**, not silent reads of another tenant’s personnel tables.

---

## 7. Employment / contract relationship

Future satellite of membership:

- employee | contractor | temporary | student placement | authority secondment
- start / end
- home facility
- supervisor (optional)

Personnel employee records already exist per org. Link them; do not replace them.

---

## 8. Implementation guidance (when authorized)

1. Add account category and professional profile **tables or columns** — do not fork `org_users` into a new login directory.
2. Keep `aviopec_profiles` as **per-org job overlay**.
3. Keep personnel as **per-org eligibility source** for Alpha actions.
4. Unify permission checks behind one helper that still intersects overlay + session + extras.
5. Do not introduce JWT operator sessions.
6. Do not grant authority users `*` on operator tenants.
