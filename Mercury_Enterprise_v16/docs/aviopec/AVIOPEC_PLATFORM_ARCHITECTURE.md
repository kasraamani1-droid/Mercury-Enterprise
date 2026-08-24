# AVIOPEC Platform Architecture

**Status:** Design only — not authorized for implementation  
**Constraint:** Modular monolith. Additive domains. No SPA rewrite. No duplicate operational stores.

---

## 1. Current repository architecture (discovered)

### Runtime shape

```
Browser (vanilla JS UX 2.0 + Workspace Engine)
    → same-origin /api/v1  (NGINX in Compose; dual-process local uses config.local.js)
FastAPI process (backend/app/main.py includes domain routers)
    → SQLAlchemy 2  (PostgreSQL production / SQLite local+pytest)
    → Redis optional (sessions, PKCE, rate limits in production overlay)
    → Alembic linear chain (head 20260824_0029)
```

### Domain packages already present

| Package | Role today | AVIOPEC future |
|---------|------------|----------------|
| `org/` | Company, organization, site, membership, directory user | **Identity tenant substrate** |
| `security/` | Sessions, RBAC matrix, OIDC, CSRF, rate limit, API key | **Zero-trust control plane** |
| `aviopec/` | Overlay orgs/facilities/users/events/workflow/admin | **Operations administration** |
| `findings/` | `ops_*` operational chain + `AviopecAuthz` | **Operations core — do not clone** |
| `fleet/` | Aircraft, models, manufacturers | Fleet + aircraft identity |
| `personnel/` | Employees, quals, auths, stamps | Org employment + eligibility |
| `oem/` | Global manufacturer catalog + org support directory | Manufacturer ecosystem |
| `publications/` | Org technical library metadata | Controlled technical documents |
| `maintenance/`, `work_orders/`, `planning/` | MRO execution / packages / programs | Parallel MRO lane (map later; do not merge into findings) |
| `logistics/` | Warehouse, stock, PO, tools | Supply (commercial + stores) |
| `marketplace/` | Sellers, listings, quotes, orders | Commercial marketplace |
| `authority/` | Authority **body catalog** | Seed for real Authority Portal |
| `platform/` | MFA rows, API keys, notifications, files, search, custom roles | Cross-cutting platform |
| `event_fabric/`, `twin/`, `plugins/` | Mercury platform programs | Keep; do not use as findings timeline |
| Command / incidents in `main.py` | Security/ops incidents (SIM) | **Not** maintenance findings |

Frontend: `frontend/js/aviopec.js` (ops UX), `ux2/` (shell, OEM, product nav), `workspace-engine/` (object workspaces). Product nav is role-filtered; backend remains authoritative.

---

## 2. Domain map (proposed)

Keep one process. Separate **logical domains** with clear owners and tables.

```
┌──────────────────────────────── AVIOPEC MODULAR MONOLITH ────────────────────────────────┐
│ Identity & Access     Organizations & Facilities     Security & Session                  │
│ Entitlements          Billing (later)                Jurisdiction policy                 │
├──────────────────────────────────────────────────────────────────────────────────────────┤
│ OPERATIONS (exists)   Fleet/Aircraft (exists)        Technical Records (exists)          │
│ Qualifications/Elig.  Manufacturer catalog (exists)  Technical Library (exists)          │
├──────────────────────────────────────────────────────────────────────────────────────────┤
│ Authority Portal      Professional Identity          Notifications                       │
│ Documents/classif.    Audit (ops + cyber)            Integrations / API                  │
├──────────────────────────────────────────────────────────────────────────────────────────┤
│ ECOSYSTEM (later)     Editorial Publications         Jobs/Talent                         │
│ Advertising           Marketplace (exists, extend)   Learn / training                    │
│ AI Assist (L1/L2/L3)  Public website                 Mobile clients                      │
└──────────────────────────────────────────────────────────────────────────────────────────┘
```

MRO work orders / job cards / logbook remain a **sibling lane** until a dedicated mapping project. They must not become a second findings workflow.

---

## 3. What to reuse vs extend vs create

### Already available — reuse as-is

- Finding lifecycle (`aviopec/workflow.py` + `findings/service.py`)
- Independent inspection policy and eligibility snapshots
- Technical records + amendments (original never overwritten)
- `ops_events` as canonical operational timeline
- `record_audit` fail-closed compliance log
- Session cookie + OIDC hooks
- `assert_org_access` / 404 IDOR pattern
- Manufacturer Catalog + six-section workspace
- Workspace Engine object tabs (Open Findings / Work / Records / Timeline / Manufacturer)
- NGINX CSP / HSTS / security headers in production

### Partially available — extend, do not replace

| Partial | Gap |
|---------|-----|
| `org_users` + `memberships` | Account category, professional identity, multi-org UX, delegated admin |
| `aviopec_profiles` | Job overlay is org-scoped; not a global professional record |
| `personnel_*` | Org employment; not portable; not authority-verified |
| `platform_mfa_enrollments` | TOTP ciphertext + replay counters; login **enforces** MFA on production/HTTPS |
| `platform_notifications` | Schema exists; ops events are not fully fan-out |
| `platform_file_objects` + `ops_attachments` | Classification and malware scanning architecture missing |
| `authority/` | Body catalog only; no mandate, case, or evidence request |
| `marketplace/` | Commercial demo; no airworthiness coupling (keep it that way) |
| `publications.access_classification` | Exists (`internal` default); not full PUBLIC…RESTRICTED engine |
| `PermissionService` custom/temp roles | Incomplete assignment UX |
| Copilot / `aviopecAi` | Simulated / advisory stubs — not tenant-isolated RAG |

### Genuinely new domains (later)

- Global professional credential wallet (with verification states)
- Authority cases, mandates, time-boxed grants, Audit Room — [AVIOPEC_AUTHORITY_ACCESS.md](AVIOPEC_AUTHORITY_ACCESS.md)
- Workspace membership type/dates — [AVIOPEC_WORKSPACE_CONTEXT.md](AVIOPEC_WORKSPACE_CONTEXT.md)
- Entitlement / plan / limit registry (data-driven) — [AVIOPEC_ENTITLEMENT_ARCHITECTURE.md](AVIOPEC_ENTITLEMENT_ARCHITECTURE.md)
- Billing ledger (provider-independent)
- Jurisdiction / geographic policy engine (versioned) — [AVIOPEC_GEOGRAPHIC_COMPLIANCE.md](AVIOPEC_GEOGRAPHIC_COMPLIANCE.md)
- Editorial CMS (distinct from Technical Library)
- Jobs / applications / consent
- Advertising inventory with hard separation from technical search
- Mobile native/PWA clients
- Security analytics / SIEM export
- Level-3 technical AI with citation store

---

## 4. Duplication risks (do not create)

| Do not create | Because this already exists |
|---------------|-----------------------------|
| `aviopec_findings` / second snag table | `ops_findings` |
| Third event table | `ops_events` + overlay dual-write + `audit_events` |
| Second org or facility table | `organizations`, `org_sites`, `platform_facilities` (buildings) |
| Second aircraft registry | `aircraft` |
| Second manufacturer catalog | `oem_manufacturers` + fleet `manufacturers` (link, don’t fork) |
| Second permission language | `finding.*` / `work.*` / `inspection.*` / `oem.*` |
| Editorial CMS inside `publications/` | Technical library is licensed manuals, not news |
| Marketplace status on a finding | Commercial ≠ airworthy |
| Authority access via org dropdown | Would violate mandate design |
| JWT operator sessions | Opaque cookie sessions are the standard |

---

## 5. Technical debt to respect (not a rewrite trigger)

- Dual authz helpers: `aviopec/authorization.py` vs `findings/authz.py` — **unify callers over time**, keep one permission vocabulary.
- Dual event write (`aviopec_events` + `ops_events`) — keep canonical `ops_events`; do not add more stores.
- `GET /api/v1/org/users` is administrator global directory — **must not** be the professional/org people API.
- Four Mercury session roles (Administrator / Operator / Reviewer / Viewer) vs AVIOPEC jobs on `aviopec_profiles` — **keep both**; jobs intersect session grants.
- `datetime.utcnow()` naive UTC across models.
- Oversized `logistics/service.py`, `main.py` — extract only when a new domain lands, not as a cleanup epic.
- Command SIM workspaces remain in the shell; product nav already hides them for AVIOPEC sessions — keep SIM labeled.

---

## 6. Likely future database additions (not to implement now)

Logical tables only — **no migrations in this phase**:

- `aviopec_identities` or columns on `org_users`: account_category, home_country, status
- `aviopec_org_relationships` (employment / contract / contractor)
- `aviopec_professional_credentials` + `credential_verifications`
- `aviopec_entitlements`, `aviopec_plans`, `aviopec_feature_flags` (org + user)
- `aviopec_billing_accounts`, `aviopec_invoices` (no PSP yet)
- `aviopec_jurisdiction_policies` + `policy_versions` + `policy_evaluations`
- `aviopec_authority_mandates`, `aviopec_authority_cases`, `aviopec_evidence_requests`
- `aviopec_editorial_*` (articles, issues, subscriptions)
- `aviopec_jobs_*` (postings, applications, consents)
- `aviopec_ads_*` (campaigns, placements, labels)
- `security_sessions` device inventory (if not promoted from Redis session JSON)
- Notification routing preferences

Prefer **columns and satellite tables** on existing PKs (`org_users.id`, `organizations.id`, `oem_manufacturers.code`).

---

## 7. Likely future API additions (not to implement now)

Keep `/api/v1` versioning. New prefixes, not a rewrite:

| Prefix | Domain |
|--------|--------|
| `/api/v1/identity/` | account, memberships, professional profile |
| `/api/v1/entitlements/` | effective features/limits |
| `/api/v1/security/` | MFA, passkeys, devices, step-up |
| `/api/v1/authority/` | extend existing; add cases/mandates |
| `/api/v1/notifications/` | user inbox + preferences |
| `/api/v1/publications-media/` | editorial (name TBD) — **not** `/publications` |
| `/api/v1/jobs/` | talent |
| `/api/v1/ads/` | labeled commercial placements |
| `/api/v1/ai/` | L1/L2/L3 with policy envelopes |

Existing `/api/v1/findings`, `/aviopec`, `/oem`, `/fleet`, `/personnel` stay.

---

## 8. Frontend module additions (not to implement now)

- Identity / switch-org / professional profile workspace
- Security settings (MFA, devices)
- Entitlement-aware nav (extend `registry.js` `perm` + entitlement keys)
- Authority case workspace (separate from catalog)
- Editorial reader (public/authenticated)
- Jobs (public + employer)
- Notification center wired to `platform_notifications`
- Mobile-responsive ops already started; native shell later

Preserve vanilla JS. Do not introduce React/Vue/Angular/Next.

---

## 9. Process topology

```
Internet
  → TLS terminator (NGINX / Let's Encrypt)   [production]
  → static frontend + /api reverse proxy
  → FastAPI workers (Redis-backed sessions)
  → PostgreSQL
  → object storage (future documents)
  → workers (notifications, malware scan, AI) as **in-process or job queue**, not new services, until scale requires it
```

Dedicated environments (Regulated tier) are a **deploy topology**, not a code fork.

---

## 10. Boundary rule for new work

If a feature can be expressed as:

- a permission on the existing overlay,
- a status on an existing object,
- a manufacturer catalog field,
- a personnel authorization type,

then it belongs in the **existing domain**.

Only start a new package when the **ubiquitous language** is different (billing vs findings, editorial vs AMM, jobs vs personnel employment).
