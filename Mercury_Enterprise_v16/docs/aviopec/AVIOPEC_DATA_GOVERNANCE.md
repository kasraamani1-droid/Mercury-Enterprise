# AVIOPEC Data Governance

**Status:** Design only — not authorized for implementation  
**Reuse:** `audit_events`, `ops_events`, `aviopec_events` dual-write, `ops_signatures` snapshots, technical record revisions, `MERCURY_AUDIT_RETENTION_DAYS`

---

## 1. Data planes (keep separated)

| Plane | Examples | Access |
|-------|----------|--------|
| Identity | username, email, MFA, devices | security + user |
| Membership | org/site grants | tenant admin |
| Professional credentials | licences, verification state | user + verifying org/authority |
| Employment | personnel employee, stamps | **that org only** |
| Operational maintenance | findings, work, inspections | ops permissions + eligibility |
| Technical records | TR numbers, amendments | records + audit |
| Authority | cases, mandates, responses | mandate-scoped |
| Billing | invoices, tax | billing admins |
| Analytics | aggregates | no drill-down beyond authz |
| AI history | prompts, citations | user + org policy; no training by default |
| Security telemetry | login failures, risk | security admins / SIEM |

Do not store card PANs. Do not mix marketplace GMV into `ops_events` as if it were a closure.

---

## 2. Document classification

Extend `publications.access_classification` and file objects:

| Class | Intent |
|-------|--------|
| PUBLIC | marketing, public news |
| SUBSCRIBER | editorial premium |
| ORGANIZATION INTERNAL | org procedures |
| CONTROLLED TECHNICAL | AMM/CMM licensed |
| OEM LICENSED | named licence / seat |
| REGULATORY | authority correspondence |
| CONFIDENTIAL | HR, commercial |
| RESTRICTED | export-controlled / need-to-know |

Access considers: org, entitlement, aircraft applicability, contract, jurisdiction, role, qualification, revision, effective date.

Revision history already exists for publications and technical records — **keep immutable locators**.

---

## 3. Audit architecture

Capture for important actions:

WHO · WHAT · WHEN · WHERE (facility) · ORGANIZATION · SESSION · DEVICE/RISK · BEFORE/AFTER · REASON · AUTHORIZATION CONTEXT

Important actions include: login/failure, permission/role/qualification change, sign-off, inspection, rejection, closure, reopen, amendment, document access, authority access, export, security policy, billing admin.

**Operational records** (`ops_events`) support airworthiness traceability.  
**Cybersecurity events** (`audit_events` / future `security_events`) support IR.

Retention and who may read them may differ (Regulated tier longer; cyber may be security-only).

Do not add a fourth operational event table.

---

## 4. Privacy, retention, closure

| Event | Operational data | Identity | Credentials |
|-------|------------------|----------|-------------|
| User leaves org | membership inactive; personnel status inactive | identity remains | org-verified stamps stay historical on records |
| User deletes account | cannot delete signed records | anonymize login where law allows | preserve signature snapshots |
| Org terminates | legal hold / export / archive | billing close | OEM licences terminate |
| Legal hold | freeze deletion | freeze | freeze |

Technical records and signatures are **not** erased because a user clicked delete. Account closure ≠ record destruction.

Credential portability: user-initiated export of **self-declared + proofs they own**, not silent export of org authorizations.

---

## 5. Analytics and AI

- Default: no foundation-model training on customer ops data.
- Aggregates must not become an IDOR (unique aircraft counts across tenants).
- AI logs stored with TTL; redacted secrets.

---

## 6. Notifications and leakage

Templates use finding **numbers** and org-safe titles. Email/push must not include full defect narratives by default. Recipients must still be authorized if they click through.
