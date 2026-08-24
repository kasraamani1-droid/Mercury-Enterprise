# AVIOPEC Authority, External Access, and Audit Room

**Status:** Design only — not authorized for implementation  
**Current code:** `authority_bodies` is a **readiness catalog**. It must never become an ACL.  
**See also:** [AVIOPEC_AUTHORITY_ARCHITECTURE.md](AVIOPEC_AUTHORITY_ARCHITECTURE.md) (principles — this file adds grants, auditors, and Audit Room)

Aviation authorities and external auditors are **not** operator members with a special badge.

---

## 1. Authority access (regulatory)

### Principle

```
Identity (authority personnel)
  × Authority organization (tenant of kind authority)
  × Mandate (legal/program basis)
  × Jurisdiction
  × Scope grant (operators, sites, aircraft, record classes, date range)
  × Case / surveillance instrument
  × Permission (authority.* — not work.sign)
  × Audit
```

Missing any factor → 404 (cross-tenant / existence) or 403 (authenticated, out of grant) using the same IDOR rules as operator APIs.

Authority users **must not** receive unrestricted global access. Dropdown of organizations is not a grant.

### What authorities may do (future)

- Surveillance and audits
- Airworthiness oversight **of in-scope released records**
- Licensing / qualification **verification** (see verification states — never relabel self-declared as certified)
- Finding / CAPA review only for in-scope records
- Evidence requests and controlled organization responses
- Correspondence on the **case**, not mutation of operator workflow
- Time-limited access for a specific audit

Authorities **must not** accept inspections or sign work on operator aircraft through this portal.

### Access grants vs compelled access

| Path | Meaning | Product requirement |
|------|---------|---------------------|
| **Contractual / opt-in** | Operator shares a package or Audit Room | Recorded instrument, expiry, revocable |
| **Lawful compelled** | Legal order / mandated surveillance | Recorded instrument, legal review, minimization, audit |

**Product-owner + legal** must approve before either is enabled in production. Implementation must support both *shapes* so the code is not “sharing only” or “backdoor only.”

### Authority permissions (examples)

- `authority.case.read`
- `authority.evidence.request`
- `authority.correspondence.send`
- `authority.verification.view`
- `authority.mandate.admin` (authority-side)

Default is read-only. Writes are requests/annotations on the case.

Keep `GET /api/v1/authority/bodies` as names/codes only.

---

## 2. External customer / auditor access (non-NAA)

Examples: customer auditor, lease-return auditor, third-party quality auditor, approved inspector, contract customer representative.

Access is **explicit, scoped, time-limited where appropriate, auditable**.

### Grant dimensions

| Dimension | Example |
|-----------|---------|
| Organization | Operator org |
| Facility / site | YUL only |
| Aircraft / fleet | C-GAVP or fleet subset |
| Record type | Technical records, inspections, findings, CAPA |
| Date range | 2024-01-01 .. 2026-08-30 |
| Case / audit | Lease return 2026 |
| Mode | read-only / comment / (rarely) action |
| Expiry | 2026-08-30 23:59 UTC |
| Identity | named `org_users` with type `EXTERNAL_AUDITOR` or `CUSTOMER` |

Do **not** add these people as `COMPANY_EMPLOYEE` with Viewer role on the whole org “for convenience.”

Approved inspector who must **perform** inspection is not an “auditor grant”; that is a **contractor membership** plus `personnel_authorizations` plus independence rules.

---

## 3. Audit Room (concept)

A first-class, time-boxed **container** of authorized artifacts — not a second database of findings.

### Example

```
Audit Room: Transport Authority Review
Aircraft:   C-GAVP
Valid:      23–30 Aug
Mode:       Read only
```

### Possible contents (explicitly attached or query-scoped)

- Technical records (selected)
- Inspection records
- Findings and corrective actions
- Personnel authorization **evidence** (minimized)
- Airworthiness evidence
- Selected audit trail (`ops_events` subset)
- Selected publications/evidence locators

### Controls

| Control | Requirement |
|---------|-------------|
| Scope | Aircraft / org / record class / date — stored on the room |
| Expiry | Automatic deny after end; no silent extension |
| Access approval | Named identities + authority or auditor membership |
| Download / export | Policy per room (forbid / watermark / log) |
| Watermarking | Conceptual: identity + room + timestamp on exports |
| Access log | Every view/download — who, what, when, session, mandate/room |
| Revocation | Immediate; subsequent GETs fail |
| Evidence request | Structured request + org response package |
| Comments / response | On the room/case, not as finding status changes |

Do not implement now. Do not overload `platform_temporary_access` as the whole Audit Room — temp access may **authorize a user** into a room, but the room is the scope object.

---

## 4. Suggested entities (no migrations)

| Entity | Purpose |
|--------|---------|
| `authority_organization` | Reuse `organizations.organization_type=authority` |
| `authority_mandate` | Legal/program basis |
| `authority_scope_grant` | What the mandate covers |
| `authority_case` | Time-boxed instrument |
| `evidence_request` / `evidence_response` | Packages |
| `external_access_grant` | Non-authority auditors/customers |
| `audit_room` | Container + expiry + export policy |
| `audit_room_artifact` | Explicit inclusion list and/or saved query |
| `audit_room_access_log` | Or `audit_events` with action `audit_room.view` |

**AVOID:** granting `finding.read` globally to anyone with `authority.read` on the body catalog.

---

## 5. Auditability

Every view, download, request, response:

WHO (identity) · WHAT (ids, classification) · WHEN · MANDATE / CASE / ROOM · SESSION · WHY

Operator transparency (“you were reviewed”) is a **product-owner / legal** decision. Cyber vs operational retention still applies ([AVIOPEC_DATA_GOVERNANCE.md](AVIOPEC_DATA_GOVERNANCE.md)).

---

## 6. Risks

- Catalog dropdown → operator data would be a severe failure.
- Mixing Command “Authority Portal” SIM chrome with real NAA users destroys trust — separate product surface.
- Cross-border evidence packages need legal design per deployment.
- Watermarking is deterrence, not cryptography; still log exports.
