# AVIOPEC Authority Architecture

**Status:** Design only — not authorized for implementation  
**Current code:** `backend/app/authority/` lists **authority bodies**. It does **not** grant regulatory access to operator data. UI label “Authority Portal” is a Mercury catalog workspace.

**Grants, external auditors, and Audit Room:** [AVIOPEC_AUTHORITY_ACCESS.md](AVIOPEC_AUTHORITY_ACCESS.md)

No authority user obtains access because they selected an organization from a dropdown.

---

## 1. Principle

Aviation authorities are **first-class tenants of a different kind**, not super-operators.

Access is the product of:

```
Identity (authority personnel)
  × Mandate (who they are allowed to oversee)
  × Jurisdiction
  × Scope (orgs, approvals, aircraft types, time window)
  × Case or surveillance instrument
  × Permission (read vs request vs receive response)
  × Audit
```

If any factor is missing, the API returns **404** (no existence leak) or **403** (authenticated but not permitted) according to the same IDOR rules as operator APIs.

---

## 2. Use cases (future)

- Surveillance and audits
- Airworthiness oversight
- Licensing / approval verification (org and personnel) **with verification state**
- Finding / CAPA review **only for in-scope, released-to-authority records**
- Evidence requests and controlled organization responses
- Correspondence and inspection history
- Time-limited access for a specific audit

AVIOPEC does **not** become the authority’s official system of record unless a written integration says so.

---

## 3. Objects to add (when authorized)

| Object | Purpose |
|--------|---------|
| Authority organization | Tenant of type `authority` |
| Mandate | Legal/program basis (e.g. surveillance of approved org) |
| Jurisdiction | State / NAAs / bilateral limits |
| Scope grant | Which operator orgs, sites, aircraft, record classes, date range |
| Case / audit file | Time-boxed container |
| Evidence request | Specific documents/records; due date |
| Organization response | Controlled package; watermarked; logged |
| Access grant | Derived, revocable, never inferred from a UI list |

Operator organizations **opt-in or are legally compelled** via a recorded instrument. The product must support both: contractual sharing vs lawful request. Product-owner legal review is required before either is enabled in production.

---

## 4. Permission model

Authority permissions are **not** `finding.close` or `work.sign`.

Examples:

- `authority.case.read`
- `authority.evidence.request`
- `authority.correspondence.send`
- `authority.verification.view` (see ORGANIZATION_VERIFIED / AUTHORITY_VERIFIED credentials)
- `authority.mandate.admin` (authority-side only)

Read-only is the default. Any write is a **request or annotation on the case**, not a mutation of the operator’s finding workflow.

Authorities must **not** accept inspections or sign work on operator aircraft through this portal.

---

## 5. What operator data may appear

Only:

- records explicitly in scope of the grant
- classifications allowed (e.g. not OEM LICENSED if the licence does not cover the authority)
- redaction applied (personal data minimization)

Technical records and findings are **not** globally searchable by an authority user.

---

## 6. Relationship to current catalog

Keep `/api/v1/authority/bodies` as a **reference catalog** of authorities (names/codes).

Do not overload it into an access-control list. Access control belongs on mandates and grants.

---

## 7. Auditability

Every view, download, request, and response:

- WHO (authority identity)
- WHAT (record ids, classification)
- WHEN
- MANDATE / CASE
- SESSION / DEVICE
- WHY (case purpose)

Operator tenants can see **that** an authority access occurred if law/contract requires transparency — product-owner decision. Cyber vs operational retention still applies.

---

## 8. Risks

- Dropdown-driven access would be a severe compliance failure.
- Mixing SIM “Authority Portal” chrome with real NAA users would destroy trust — separate product surface.
- Cross-border data transfer for evidence packages needs legal design per deployment.
