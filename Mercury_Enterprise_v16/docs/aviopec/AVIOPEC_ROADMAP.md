# AVIOPEC Development Roadmap

**Status:** Design only — not authorized for implementation  
Priorities: (1) safety (2) security (3) data integrity (4) operational value (5) usability (6) customer value (7) revenue (8) ecosystem expansion.

Legend: **MUST** · **SHOULD** · **LATER** · **DO NOT BUILD YET**

---

## Phase 0 — Current foundation (done)

Working and committed:

- Tenant / org / facility overlay
- Aircraft, findings, work, sign-off, independent inspection, rejection/rework, controlled closure
- Technical records, amendments, audit/timeline, eligibility
- Integrity / idempotency hardening
- Product UX
- Manufacturer Catalog + workspaces
- Mandatory MFA (TOTP) on production / HTTPS + controlled-action step-up (`7273b57`)
- Alembic through `20260824_0029`
- Cookie auth, OIDC hooks, RBAC, CSP/HSTS in production Compose

Do not rewrite Phase 0.

---

## Phase 1 — Access substrate (recommended NEXT)

**Theme:** finish identity/context before commercial modules. MFA/step-up are **done**.

| Item | Priority |
|------|----------|
| **Workspace context + multi-org membership** (type, dates, status lifecycle, explicit switch tests) | MUST — **next checkpoint** |
| Entitlement registry (data) + feature keys for modules | MUST (so later modules don’t hardcode plans) — **after** membership/context |
| Unify authz helper usage (same permission names) | SHOULD |
| Split “tenant admin” vs “certifying authority” for Administrator overlay | **product-owner decision — blocked until approved** |
| Jurisdiction / geographic policy engine v0 (allow / step-up / deny with versioning) | SHOULD (not next) |
| Session list / revoke UI; device inventory | SHOULD |
| Notification wiring: assignment, inspection, rejection → in-app + email adapter | SHOULD |
| File upload limits + malware scan architecture | SHOULD |
| Wire `platform_api_keys` into `require_session` with scopes | SHOULD |
| No new findings workflow | DO NOT BUILD YET: second snag system |

**Out of Phase 1:** payments, editorial CMS, jobs, ads, live OEM APIs, native apps, L3 AI, Authority cases in production, Audit Room implementation.

---

## Phase 2 — Hardening, records, integrations

| Item | Priority |
|------|----------|
| OAuth/PAT scopes for tenant APIs; webhook signatures | SHOULD |
| Document classification on library + attachments | MUST if sharing/export grows |
| Professional credential objects (self-declared vs org-verified) | SHOULD |
| Billing domain + provider adapter (still can be invoice-only) | SHOULD |
| AVIOPEC Secure+ pack (SSO at customer scale, IP allowlist, SIEM export) | LATER inside this phase if a paying enterprise needs it |
| Responsive/PWA ops (no offline sign-off) | SHOULD |
| Live Postgres migration gate in CI | SHOULD |

---

## Phase 3 — Ecosystem start (after security baseline)

| Item | Priority |
|------|----------|
| Editorial publications (Press) MVP | LATER |
| Jobs MVP with consent | LATER |
| L1/L2 AI envelope | SHOULD if support load appears |
| Manufacturer `AVAILABLE/CONFIGURED/CONNECTED` only with real adapters | MUST honesty; LATER connections |
| Authority mandates/cases (legal review first) | LATER |

---

## Phase 4 — Commercial network

| Item | Priority |
|------|----------|
| Advertising inventory with hard labels | LATER |
| Marketplace KYC / payments take-rate | LATER |
| L3 technical AI with citations | LATER |
| Learn / student | LATER |
| Native mobile convenience (camera, push) | LATER |

---

## Phase 5+

| Item | Priority |
|------|----------|
| Dedicated Regulated environments / CMEK | LATER |
| SCIM, advanced ABAC (aircraft assignment graphs) | LATER |
| Offline controlled actions | **DO NOT BUILD YET** |
| Custom aviation foundation model | **DO NOT BUILD YET** |
| Microservices split | **DO NOT BUILD YET** unless blast-radius requires it |
| SPA framework rewrite | **DO NOT BUILD** |

---

## Explicit DO NOT BUILD YET

- Payment provider wiring before billing domain
- Authority dropdown access to operator tenants
- OEM “connected” UI without a real integration
- AI certification / auto-inspect
- Offline sign-off
- Merging deferred defects, incidents, and `ops_findings`
- A fourth event store
- Weakening MFA on a cheap plan

---

## Recommended next implementation phase (after this review)

**One checkpoint:** Workspace Context + Multi-Organization Membership.

Then re-review. Entitlement engine is the likely *following* checkpoint. Platform-admin vs certifying split waits for an explicit product-owner decision. Do not start Press, Jobs, Ads, Authority cases, or OEM connectors.
