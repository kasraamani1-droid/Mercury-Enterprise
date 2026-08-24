# AVIOPEC Access-Control Architecture

**Status:** Design only — not authorized for implementation  
**Companion docs:** [workspace context](AVIOPEC_WORKSPACE_CONTEXT.md) · [entitlements](AVIOPEC_ENTITLEMENT_ARCHITECTURE.md) · [authority / audit room](AVIOPEC_AUTHORITY_ACCESS.md) · [geographic / export](AVIOPEC_GEOGRAPHIC_COMPLIANCE.md) · [threat model](AVIOPEC_ACCESS_THREAT_MODEL.md)  
**Reuse, do not replace:** cookie sessions, `org_users`, `memberships`, `AviopecAuthz`, `PersonnelEligibility`, `require_controlled_action`, `record_audit`

This document is the canonical **access-decision model**. Frontend visibility is never authorization. Every mutating and sensitive-read API must evaluate server-side and **deny by default**.

---

## 0. What already exists (do not rebuild)

Committed foundation (through MFA/step-up checkpoint `7273b57`, Alembic `20260824_0029`):

| Layer | Implementation | Notes |
|-------|----------------|-------|
| Identity | `org_users` (globally unique `username`) | One person, many memberships |
| Authentication | Argon2id password, OIDC+PKCE, opaque HttpOnly cookie | No JWT operator sessions |
| MFA | TOTP via `platform_mfa_enrollments.totp_cipher` | Mandatory on production / HTTPS |
| Step-up | `require_controlled_action(action_id)` | Generic; five AVIOPEC actions wired |
| Session context | `POST /api/v1/auth/context` | Org + site on the server session |
| Membership | `memberships` | Org / optional site / dept / team + Mercury role |
| Permissions | `AviopecAuthz` ∩ session role ∩ overlay profile | Deny-closed when overlay exists |
| Aviation eligibility | `aviopec/eligibility.py` + `personnel_authorizations` | Independent of RBAC |
| Tenant isolation | Session `organization_id` + query predicates + 404 IDOR | Hard |
| Audit | `audit_events` (cyber) + `ops_events` (operational) | Do not add a fourth ops store |

**Not implemented:** entitlements, membership type/dates, student isolation, authority grants, audit rooms, geographic policy engine, support impersonation, service-account scopes wired to `require_session`.

---

## 1. Canonical access-decision pipeline

Every request that touches tenant or personal data runs this pipeline. Any stage may **DENY**. Later stages never override an earlier DENY. Ambiguous state is DENY.

```
1.  IDENTITY              Who is the principal? (org_users / service identity)
2.  AUTHENTICATION        Proof of that identity (session, OIDC, scoped API credential)
3.  SESSION ASSURANCE     MFA satisfied? session live? not revoked? auth_method known?
4.  ACTIVE CONTEXT        Which workspace is this session in? (server-side only)
5.  MEMBERSHIP            Is the principal a valid member of that context right now?
6.  FACILITY / SITE       Is the site in-scope for this membership?
7.  ACCOUNT TYPE          What kind of principal is this in this context? (constraint, not a grant)
8.  ENTITLEMENT           Has the org/account been granted this product capability?
9.  PERMISSION            May this user perform this action? (RBAC / overlay / extras)
10. AVIATION AUTHZ        For controlled aviation acts: qualification / authorization / independence
11. RESOURCE SCOPE        Does this object belong to the active tenant / grant / aircraft / record class?
12. WORKFLOW STATE        Is the transition legal? Is the record CLOSED/immutable?
13. GEO / COMPLIANCE      Versioned policy evaluation (signals, not identity proof)
14. SECURITY RISK         Device, travel, session age, privilege — may force STEP_UP or RESTRICT
15. CONTROLLED STEP-UP    If action_id is controlled, is step-up currently valid?
16. FINAL DECISION        ALLOW | DENY | STEP_UP | RESTRICTED | REVIEW
```

**Why this order (vs evaluating geo before membership):** membership and tenant scope fail closed with 404/403 using existing IDOR rules. Geo and risk are *overlays* on an otherwise authorized request. Evaluating them after resource scope avoids using IP country as a substitute for identity. High-risk sessions may still short-circuit to `STEP_UP` immediately after stage 3 (session assurance) when the action is already known to be privileged.

**Invariants**

- Client-supplied role, organization, permissions, MFA state, and step-up state are ignored.
- Frontend `perm` / hidden buttons are hints.
- API keys cannot switch context (already). They cannot satisfy interactive step-up when MFA is required (already).
- If authentication, membership, or context is missing or unparseable → DENY.

### Decision object (interface — do not implement yet)

Centralize evaluation in the monolith as `AccessDecisionService` (or equivalently `can_access(...)`) used by routers. **Do not** split this into a microservice.

```
can_access(principal, session, action, resource) -> Decision

Decision:
  result          ALLOW | DENY | STEP_UP_REQUIRED | RESTRICTED | REVIEW
  reason_code     e.g. membership_expired, entitlement_missing, aviation_authz_missing
  policy_id       geographic / risk / entitlement policy version
  required_step_up        action_id if applicable
  required_entitlement    feature key
  required_authorization  personnel authorization type
  restricted_fields       optional field mask
  audit                   who / context / action / resource class / outcome (no secrets)
```

Domain helpers already exist and **remain**: `require_session`, `deny_if_mfa_pending`, `AviopecAuthz.require`, `PersonnelEligibility`, `require_controlled_action`. The decision service **composes** them. It does not replace findings workflow or eligibility snapshots.

Until that service exists, new endpoints must still call the existing helpers in pipeline order rather than inventing a second permission language.

---

## 2. Identity vs workspace (summary)

A **global user identity** authenticates once. An **active workspace context** determines whose data they may see.

Kasra may be:

- Individual professional (personal workspace)
- Employee of Organization A
- Contractor for Organization B
- Instructor at School C

Those are **memberships / contexts**, not duplicate logins. Switching context is explicit (`POST /auth/context` today; extended in [AVIOPEC_WORKSPACE_CONTEXT.md](AVIOPEC_WORKSPACE_CONTEXT.md)). Operational queries **never** union two organizations in one response.

---

## 3. Account / membership types

Account type is a **constraint bundle and default UX home**. It is **not** a permission and **not** an entitlement.

| Type | Typical context | Hard constraints |
|------|-----------------|------------------|
| `COMPANY_EMPLOYEE` | Operator / MRO org | Employer-owned records |
| `CONTRACTOR` | Operator / MRO org | Time-bounded membership; no residual access after expiry |
| `INDIVIDUAL` | Personal workspace | No employer ops records |
| `STUDENT` | Training workspace | Hard deny live certifying actions |
| `INSTRUCTOR` | Training workspace | May assign training tasks; not production sign-off unless a separate production membership exists |
| `CUSTOMER` | External grant | Scoped, usually read-only |
| `OEM_USER` | Manufacturer org | Catalog/workspace; not operator findings unless granted |
| `SUPPLIER` | Supplier org | Marketplace / supply; not operator technical records |
| `EXTERNAL_AUDITOR` | Audit Room grant | Time-boxed, scoped, auditable |
| `AVIATION_AUTHORITY` | Authority tenant + mandate | Never a super-operator |
| `RECRUITER` / `EMPLOYER` | Talent product | Consent-scoped professional data only |
| `AVIOPEC_SUPPORT` | Support grant | No default customer-record access |
| `AVIOPEC_PLATFORM_ADMIN` | Platform administration | Infrastructure; **not** aviation certifying authority |

Store type on **membership / context**, not as the only field on `org_users`. A person can be `INSTRUCTOR` in School C and `COMPANY_EMPLOYEE` in Org A.

---

## 4. Organization membership (summary)

Extend `memberships` — do not create a parallel user directory.

Required future fields (design): membership_type, effective/expiry, status lifecycle (`INVITED` → `ACTIVE` → `SUSPENDED` / `EXPIRED` / `TERMINATED` / `REVOKED`), invited_by, approved_by, optional department/team (already present).

After membership ends, **historical aviation records remain attributable** (signature snapshots, `ops_events`). Access to *new* reads/writes is denied. Details: [AVIOPEC_WORKSPACE_CONTEXT.md](AVIOPEC_WORKSPACE_CONTEXT.md).

---

## 5. Role vs permission vs aviation authorization

These three layers must stay separate. Collapsing them is how administrators accidentally certify aircraft.

| Concept | Question | Current object | Future |
|---------|----------|----------------|--------|
| **Role** | What job-shaped bundle is assigned? | Session `Administrator/Operator/Reviewer/Viewer` + `aviopec_profiles.aviopec_role` | Keep both; roles only *suggest* permissions |
| **Permission** | May this user invoke this API capability? | `AviopecAuthz` / `ROLE_PERMISSIONS` / `PermissionService` | Same vocabulary (`work.sign`, `finding.view`, …) |
| **Aviation authorization** | Is this person eligible to perform a controlled aviation act *now*? | `personnel_authorizations` + `eligibility.py` | Keep org-scoped; add verification state later |
| **Entitlement** | Did the customer purchase/grant the *product*? | Missing (`platform_feature_flags` unused as a gate) | See entitlement architecture |

### Example

```
Role:                Technician
Permissions:         finding.view, work.perform, work.sign
Aviation authz:      Maintenance Sign-Off + aircraft/facility authorization, in date
Entitlement:         OPERATIONS enabled for the org
Step-up:             work.sign requires recent TOTP
```

All of the above must be true. Missing any one is DENY.

### Administrator vs certifying authority (current gap — product-owner blocked)

**Today:** session role `Administrator` and overlay `aviopec_role=administrator` short-circuit `AviopecAuthz.allows()` to true, including `work.sign` and `inspection.accept`. Eligibility still requires a personnel authorization for those acts, so a bare IT admin without a stamp **cannot** complete Alpha sign-off — but they **do** receive the permission set, and overlay administrator is treated as fully privileged.

**Target:** platform / IT administration ≠ aviation operational / certifying authority. A platform administrator must not automatically receive maintenance certification authority.

This change is **explicitly deferred** until a separate product/security decision (already recorded). Do not implement in the next checkpoint unless that decision is approved.

---

## 6. Session / device trust (future inputs)

Session record today: `operator`, `role`, `organization_id`, `site_id`, `auth_method`, `mfa_satisfied`, `step_up_until`.

Extend later (Redis JSON or `security_sessions` table — EXTEND session store, do not mint JWTs):

| Signal | Use |
|--------|-----|
| MFA assurance | TOTP today; WebAuthn later |
| Device trust | known / new / managed (premium) |
| IP + geo hint | risk only |
| Impossible travel | hint → STEP_UP / REVIEW, not auto-ban |
| Session age | idle timeout / re-auth |
| Recent password or MFA enrollment | raise assurance for privileged acts |
| Privileged role | shorter TTL, more step-up |
| Controlled-action requirement | existing `require_controlled_action` |

Outcomes: `normal` · `step-up required` · `restricted` · `session revoke` · `manual review`.

---

## 7. Support access / break-glass

AVIOPEC support **must not** have default access to customer aviation records.

| Mode | When | Controls |
|------|------|----------|
| **Support grant** | Customer case | Case id, purpose, requested scope, customer approval where appropriate, start/end, elevated session, auto-expiry, full audit |
| **Break-glass** | Genuine emergency (safety, legal hold, outage) | Dual control preferred, highly visible banner, paging, immutable audit, short TTL, post-incident review |

Reuse `platform_temporary_access` as a **substrate** (org, username, permissions, reason, approved_by, starts_at, ends_at) — EXTEND with case_id, grant_kind=`support|break_glass`, customer_approval, resource_scope. Do not treat env `MERCURY_ALLOW_PASSWORD_AUTH` as impersonation; that flag is an OIDC-required deployment escape hatch for *password login*, not customer-record access.

No silent “login as user.” If impersonation is ever allowed, it is a named support grant that still leaves `ops_events` attributed to the real actor plus `impersonated_user`.

---

## 8. Platform administrator boundary

| Platform administration MAY | MUST NOT automatically |
|-----------------------------|------------------------|
| Operate identity directory, IdP, feature flags, infra | Sign maintenance |
| Rotate platform secrets, view cyber audit | Accept/reject inspections |
| Grant support access *with* controls | Certify airworthiness |
| Seed demo data in non-production | Alter customer technical records |
| | Impersonate customers without a support grant |

`effective_role_for_org` already refuses to *elevate a membership* to platform Administrator. The remaining defect is the reverse: platform Administrator currently *is* treated as holding all ops permissions. Fix only after the product-owner decision.

---

## 9. API / service-account authorization

| Principal | Today | Target |
|-----------|-------|--------|
| Browser user | Cookie session | Keep |
| Env `MERCURY_API_KEY` | Synthetic `operator=api-key`, cannot switch org, cannot step-up | Keep as **deployment** machine key; least privilege |
| `platform_api_keys` / PATs | CRUD inventory only — **not** on `require_session` | Wire as tenant-bound credentials with scopes, expiry, rotation, revocation, audit |

Service accounts **do not** inherit `*` for the organization. Each credential lists scopes (`findings.read`, `fleet.read`, …). Controlled aviation actions remain interactive-human + step-up unless a future explicitly scoped “machine sign” product is legally designed (default: **never**).

Mobile apps use the same session model (cookie or BFF). Do not issue long-lived JWTs with org-wide power.

---

## 10. AI access boundary

AI is **not** an alternate authorization path.

```
Prompt
  → same pipeline as HTTP GET for the active user + context
  → retriever may only load objects that Decision.ALLOW for that GET
  → model
  → citations filtered to authorized sources
```

| Level | Data |
|-------|------|
| Pre-login L1 | Public help only |
| Authenticated L1 | Account/nav help; **no** operational records |
| L2 | Objects the user can already `GET` |
| L3 | Authorized technical library + org-approved sources; citations required |

`POST /api/v1/ops/ai/assist` today checks `finding.read|view` and scopes similar-findings to `organization_id`. Keep that invariant. Entitlement `AI_SUPPORT` / `AI_TECHNICAL` must be added *before* any real LLM gateway. AI must not certify, sign, inspect, or invent procedures ([AVIOPEC_AI_ARCHITECTURE.md](AVIOPEC_AI_ARCHITECTURE.md)).

---

## 11. Document entitlement / access

Publications and files are a **second authorization plane** on top of tenant + permission.

| Class | Typical access |
|-------|----------------|
| PUBLIC | Unauthenticated or any authenticated |
| SUBSCRIBER | Individual or org publication entitlement |
| ORGANIZATION INTERNAL | Org members with `library.read` (name TBD) |
| CONTROLLED TECHNICAL | Org library + applicable aircraft + licence |
| OEM LICENSED | Named OEM licence / seat |
| REGULATORY | Authority grant or org correspondence |
| RESTRICTED | Export-control / need-to-know + geo policy |

`publications.access_classification` exists (`internal` default) — EXTEND, do not fork. See [AVIOPEC_ENTITLEMENT_ARCHITECTURE.md](AVIOPEC_ENTITLEMENT_ARCHITECTURE.md) and [AVIOPEC_DATA_GOVERNANCE.md](AVIOPEC_DATA_GOVERNANCE.md).

---

## 12. Security vs commercial tiers

**Never monetize by weakening mandatory security.**

**Mandatory for every internet-facing / production customer**

Secure authentication · MFA · tenant isolation · RBAC/permissions · encryption in transit · session protection · audit · rate limiting · input validation · protected CLOSED records · eligibility for certifying acts · 404 IDOR

**Premium (more control, not fewer controls)**

SSO/SAML at customer scale · SCIM · customer-configurable conditional access · geographic policy packs · IP allowlists · managed devices · SIEM · advanced analytics · extended retention · CMEK · dedicated environments

MFA is **not** an add-on (product decision already approved and implemented).

---

## 13. Database proposal (architecture only — no migrations)

| Entity | Verdict | Notes |
|--------|---------|-------|
| `org_users` | **EXISTS** / **EXTEND** | Add home_country, status already exists; do not fork a second login table |
| `organizations` / `org_sites` | **EXISTS** | Tenant + facility substrate |
| `memberships` | **EXTEND** | type, dates, status lifecycle, invited/approved by |
| `aviopec_profiles` | **EXISTS** | Per-org job overlay |
| `personnel_*` | **EXISTS** | Org employment + aviation authorizations |
| `workspace_context` (session fields) | **EXTEND** session store | `workspace_kind`, `context_id`; optional later table for defaults |
| `role` / `permission` / `role_permission` | **EXISTS** (code catalogs + `platform_custom_roles`) | Unify callers; avoid a third catalog |
| `user_role` | **EXISTS** as membership.role + profile | Avoid a new assignment table unless custom roles need it |
| `user_permission_override` | **EXISTS** as `platform_temporary_access` | EXTEND for support grants |
| `aviation_authorization` / `qualification` | **EXISTS** | `personnel_authorizations`, `personnel_qualifications` |
| `plan` / `entitlement` / `feature` / `limit` | **NEW** | Data-driven; do not use plan-name `if` in routers |
| `organization_subscription` / `individual_subscription` | **NEW** | After billing domain is authorized |
| `platform_feature_flags` | **EXISTS** | Scaffolding only today; may back entitlements **or** remain ops flags — do not confuse with paid plans |
| `access_policy` / `geographic_policy` | **NEW** | Versioned rows |
| `external_access_grant` | **NEW** | Auditor / customer representative |
| `audit_room` | **NEW** | Time-boxed container |
| `authority_scope` / mandate / case | **NEW** | Not `authority_bodies` |
| `authority_bodies` | **EXISTS** | Catalog only — **AVOID** using as ACL |
| `service_account` / `api_scope` | **EXTEND** `platform_api_keys` | Wire into `require_session` |
| `session_risk` | **EXTEND** session JSON | Optional table later |
| `support_access_grant` | **EXTEND** temp access | Dedicated kind |
| Duplicate `aviopec_users` / JWT session table | **AVOID** | |
| Second findings store | **AVOID** | |
| Fourth operational event store | **AVOID** | |

---

## 14. Gap analysis vs this target

| Area | Classification | Evidence |
|------|----------------|----------|
| Tenant isolation | **STRONG** | Session org + predicates + 404 |
| Organization membership | **PARTIAL** | Multi-org yes; no type/dates/invite lifecycle |
| Facility / site scope | **PARTIAL** | Session site + membership.site_id; dual facility models (`org_sites` vs `platform_facilities`) |
| Roles | **STRONG** | Four Mercury roles + overlay jobs |
| Permissions | **STRONG** / **NEEDS REFACTOR** | Dual catalogs (`findings.constants` vs `aviopec.permissions`); Administrator short-circuit |
| Eligibility | **STRONG** (Alpha) | Sign/inspect gated; quals mostly advisory |
| MFA | **STRONG** | Prod/HTTPS mandatory TOTP |
| Step-up | **STRONG** (five actions) | Generic helper; more actions not wired |
| Entitlements | **MISSING** | Feature flags unused as product gates |
| Workspace switching | **PARTIAL** | Org/site switch exists; no individual/training/authority kinds |
| Student isolation | **MISSING** | |
| Authority access | **MISSING** | Body catalog only |
| External access | **MISSING** | |
| Geographic policy | **MISSING** | Country strings only |
| Service accounts | **PARTIAL** | Env key works; DB keys not authn |
| AI scope | **PARTIAL** | Heuristic assist is tenant-scoped; no LLM envelope |
| Support-access controls | **PARTIAL** | Temp access exists; no impersonation / customer-approved support session |
| Platform vs certifying admin | **NEEDS REFACTOR** | Blocked on product-owner decision |

---

## 15. Product-owner decisions (only those that block design)

See the detailed list in this file’s companion report section of [AVIOPEC_MASTER_ARCHITECTURE.md](AVIOPEC_MASTER_ARCHITECTURE.md) and §27 below.

Highest-priority remaining **security** decision: **split platform administrator from aviation certifying authority.** Implementation of that split must **not** start until approved.

---

## 16. Recommended next implementation checkpoint

**Workspace Context + Multi-Organization Membership** (small, foundational, testable).

Why this, not the other candidates:

| Candidate | Why not first |
|-----------|----------------|
| Entitlement engine | Needed soon, but current ops APIs do not commercially gate; entitlements attach cleanly once context/org is first-class |
| Platform admin / certifying split | **Blocked** on product-owner decision; eligibility already stops unsigned admins from Alpha sign-off |
| External audit access | Depends on grants + a non-operator workspace kind |
| Geographic policy engine | Overlay; VPN bypass is inherent; premium-configurable |

Workspace/membership is the substrate for students, individuals, contractors, expiry, and later grants. `POST /api/v1/auth/context` already exists — this checkpoint **extends** it rather than inventing a new auth system.

**Out of that checkpoint:** billing, Publications, Jobs, Advertising, Authority Portal, AI, mobile, UX redesign, admin-certifying split unless separately approved.

---

## 17. Implementation rules (when a phase is authorized)

1. Additive columns/tables on existing PKs.
2. One permission vocabulary.
3. Deny by default; 404 for cross-tenant IDs.
4. No JWT operator sessions.
5. No plan-name conditionals in routers.
6. Do not implement from this document until product-owner review authorizes a checkpoint.
