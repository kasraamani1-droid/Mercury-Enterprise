# AVIOPEC Master Architecture

**Status:** Design / product architecture — not authorized for implementation  
**Product:** AVIOPEC — Aviation Operations Platform Ecosystem  
**Foundation commit family:** tenant overlay, operational integrity (`fd9b5db`), Product UX + Manufacturer Catalog (`3da57e5`), MFA + controlled-action step-up (`7273b57`)  
**Stack constraint:** FastAPI + SQLAlchemy + Alembic + vanilla JS modular monolith. No SPA rewrite. No premature microservices.

This file is the executive index. Detailed designs live in sibling documents. Inspection of the current repository is recorded in [AVIOPEC_CURRENT_ARCHITECTURE.md](../AVIOPEC_CURRENT_ARCHITECTURE.md). Alpha overlay rules remain in [AVIOPEC_TARGET_ARCHITECTURE.md](../AVIOPEC_TARGET_ARCHITECTURE.md).

---

## 1. What AVIOPEC is

AVIOPEC is not only a maintenance application.

It is a **secure aviation digital ecosystem** that can connect — under explicit authorization, entitlement, and jurisdiction — airlines and operators, MROs/AMOs, manufacturers, suppliers, licensed personnel, quality and continuing-airworthiness staff, authorities, training organizations, and individual professionals.

A customer must **not** need every capability. Packaging is modular. Entitlements, not plan-name `if` statements, gate features.

Safety-critical operational records already exist and must remain the source of truth:

Organization → Facility → User → Aircraft → Finding → Work → Sign-off → Independent inspection → Technical record → Event / audit

---

## 2. Architectural law

1. **Additive, not replacement.** Extend `org_users`, `memberships`, `organizations`, `org_sites`, `aircraft`, `ops_*`, `personnel_*`, `oem_*`, `publications`, `platform_*`. Do not clone them.
2. **Backend authorization is authoritative.** Frontend hiding is not security.
3. **Permission + eligibility + workflow state.** Role names are never sufficient for sign-off, inspection, closure, or authority access.
4. **Tenant isolation is hard.** Cross-tenant IDs return 404. Organization data never mixes.
5. **Honest integration states.** Catalog is not Connected. No implied OEM, authority, or AI certification.
6. **Commercial status ≠ airworthiness status.** Marketplace, advertising, and jobs never close a finding or certify a release.
7. **AI never certifies, signs, inspects, or invents procedures.**
8. **Baseline security is never weakened to create an upsell.**
9. **Modular monolith first.** Separate a process only for security blast-radius, compliance isolation, or proven scale — not fashion.
10. **Vanilla JS + FastAPI remain.** Workspace Engine and UX 2.0 are the UI substrate.

---

## 3. Document map

| Document | Contents |
|----------|----------|
| [AVIOPEC_PRODUCT_VISION.md](AVIOPEC_PRODUCT_VISION.md) | Ecosystem vision, audiences, modularity, public website |
| [AVIOPEC_PLATFORM_ARCHITECTURE.md](AVIOPEC_PLATFORM_ARCHITECTURE.md) | Domains, boundaries, reuse map, duplication risks |
| [AVIOPEC_IDENTITY_ACCESS.md](AVIOPEC_IDENTITY_ACCESS.md) | Identity layers, professional credentials (original) |
| [AVIOPEC_ACCESS_CONTROL_ARCHITECTURE.md](AVIOPEC_ACCESS_CONTROL_ARCHITECTURE.md) | Canonical pipeline, decision service, gap analysis, next checkpoint |
| [AVIOPEC_WORKSPACE_CONTEXT.md](AVIOPEC_WORKSPACE_CONTEXT.md) | Global identity vs workspace, membership, students, individuals |
| [AVIOPEC_ENTITLEMENT_ARCHITECTURE.md](AVIOPEC_ENTITLEMENT_ARCHITECTURE.md) | Plan/feature/limit; security vs commercial boundary |
| [AVIOPEC_SECURITY_ARCHITECTURE.md](AVIOPEC_SECURITY_ARCHITECTURE.md) | Zero-trust, MFA, SSO, tiers, jurisdiction engine |
| [AVIOPEC_GEOGRAPHIC_COMPLIANCE.md](AVIOPEC_GEOGRAPHIC_COMPLIANCE.md) | Geo signals, sanctions/export adapters |
| [AVIOPEC_AUTHORITY_ARCHITECTURE.md](AVIOPEC_AUTHORITY_ARCHITECTURE.md) | Regulatory portal principles |
| [AVIOPEC_AUTHORITY_ACCESS.md](AVIOPEC_AUTHORITY_ACCESS.md) | Grants, external auditors, Audit Room |
| [AVIOPEC_ACCESS_THREAT_MODEL.md](AVIOPEC_ACCESS_THREAT_MODEL.md) | Access-control threats and authorization test matrix |
| [AVIOPEC_AI_ARCHITECTURE.md](AVIOPEC_AI_ARCHITECTURE.md) | Three AI levels, isolation, prohibitions, escalation |
| [AVIOPEC_ECOSYSTEM.md](AVIOPEC_ECOSYSTEM.md) | Publications, jobs, advertising, marketplace, manufacturer |
| [AVIOPEC_COMMERCIAL_MODEL.md](AVIOPEC_COMMERCIAL_MODEL.md) | Entitlements, billing, monetization |
| [AVIOPEC_PRODUCT_PACKAGING.md](AVIOPEC_PRODUCT_PACKAGING.md) | Product family and navigation grouping |
| [AVIOPEC_MOBILE_STRATEGY.md](AVIOPEC_MOBILE_STRATEGY.md) | Web / tablet / mobile, offline limits |
| [AVIOPEC_DATA_GOVERNANCE.md](AVIOPEC_DATA_GOVERNANCE.md) | Privacy, retention, audit, document classification |
| [AVIOPEC_INTEGRATION_ARCHITECTURE.md](AVIOPEC_INTEGRATION_ARCHITECTURE.md) | APIs, webhooks, build/buy/integrate |
| [AVIOPEC_UX_DESIGN_SYSTEM.md](AVIOPEC_UX_DESIGN_SYSTEM.md) | Future AVIOPEC visual and interaction system |
| [AVIOPEC_ROADMAP.md](AVIOPEC_ROADMAP.md) | Phased build sequence |

---

## 4. Current foundation (do not rebuild)

| Capability | Where it lives | Status |
|------------|----------------|--------|
| Cookie sessions, Argon2id, OIDC+PKCE | `security/`, `docs/engineering/AUTHENTICATION.md` | Exists |
| Org / site / membership | `org/` | Exists (extend type/dates — not rebuilt) |
| AVIOPEC overlay + admin | `aviopec/` | Exists |
| Findings workflow + records | `findings/` (`ops_*`) | Exists, hardened |
| Eligibility (stamp / independent inspection) | `aviopec/eligibility.py` + `personnel/` | Exists (org-scoped) |
| Product UX | `frontend/js/aviopec.js`, `ux2/`, workspace engine | Exists |
| Manufacturer Catalog + workspace | `oem/`, `frontend/js/ux2/oem.js` | Exists (catalog-honest) |
| Technical library metadata | `publications/` | Exists (not editorial media) |
| Marketplace (commercial) | `marketplace/` | Exists (not airworthiness) |
| Authority body catalog | `authority/` | Exists as **readiness catalog only** |
| Notifications table | `platform_notifications` | Partial (schema; not ops-wired) |
| MFA (TOTP) + step-up | `security/mfa.py`, `controlled_actions.py` | **Exists and enforced** on production / HTTPS |
| API keys / PATs | env `MERCURY_API_KEY` live; `platform_api_keys` CRUD only | Partial |
| Event + audit | `ops_events`, `aviopec_events`, `audit_events` | Exists (do not add a fourth store) |
| Alembic | linear head `20260824_0029` | Exists |

---

## 5. Recommended next implementation phase

**Not yet authorized.** MFA + controlled-action step-up are **done**. After this access-architecture review, the next **single** implementation checkpoint should be:

**Workspace Context + Multi-Organization Membership**

Extend `memberships` (type, dates, status lifecycle) and session `workspace_kind` on the existing `POST /api/v1/auth/context` path. Keep tenant isolation. Do not start entitlements, billing, Authority Portal, Jobs, Ads, AI, or the platform-admin vs certifying split (the last is blocked on a product-owner decision).

See [AVIOPEC_ROADMAP.md](AVIOPEC_ROADMAP.md) and [AVIOPEC_ACCESS_CONTROL_ARCHITECTURE.md](AVIOPEC_ACCESS_CONTROL_ARCHITECTURE.md) §16.

---

## 5b. Product-owner decisions (access control)

These require product / legal / commercial input. Architecture can proceed; some checkpoints cannot start.

| Question | Options | Recommendation | Why | Can implementation start without this? |
|----------|---------|----------------|-----|----------------------------------------|
| May one person belong to multiple orgs? | Forbid / allow with explicit switch | **Allow** (already true in `memberships`) | Matches contractor/instructor reality | **Yes** — next checkpoint extends it |
| Platform admin vs aviation certifying authority | Keep admin=`*` / split | **Split** (do not auto-grant `work.sign`) | Safety; already deferred | **No** for that checkpoint; **yes** for workspace/membership |
| Authority compelled access | Opt-in only / lawful request / both | **Both shapes**, legal review before production | NAA reality | **Yes** to design; **no** to enable in prod |
| Student vs live data | Same org flag / separate training org | **Separate organization + TRAINING kind** | Isolation already works by `organization_id` | **Yes** to implement isolation substrate |
| Plan packaging / SKUs | Fixed SKUs now / catalog later | **Catalog of entitlements**, SKUs later | Avoid plan-name `if` | **Yes** — do not implement billing yet |
| Geographic restrictions | Baseline deny lists / premium packs / none | **Signals + versioned policy**; no DIY sanctions list; premium customization | VPN honesty; legal data | **Yes** — geo engine is not the next checkpoint |
| Qualification portability | Org-only / user wallet with verification states | **Org authorizations stay org-owned**; portable = consent/verify | Airworthiness attribution | **Yes** |
| External auditor permissions | Viewer membership / scoped grant | **Scoped, time-limited grant / Audit Room** | Least privilege | **Yes** to design; later checkpoint |
| Support impersonation | Silent login-as / grant + audit / never | **Never silent**; support grant; break-glass dual control | Customer trust | **Yes** to refuse impersonation now |

---

## 6. Explicit non-goals for this design cycle

- Rewriting findings, inspection, or technical records
- Replacing vanilla JS with React/Vue/Angular/Next
- Splitting the monolith into microservices
- Claiming official OEM, authority, or AI certification
- Offline technician sign-off
- Payment-provider implementation
- Fabricating manuals, support APIs, or regulatory access
