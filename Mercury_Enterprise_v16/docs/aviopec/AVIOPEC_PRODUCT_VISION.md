# AVIOPEC Product Vision

**Status:** Design only — not authorized for implementation

---

## 1. Meaning

**AVIOPEC** = **Aviation Operations Platform Ecosystem**.

The long-term product is a **trusted digital environment for aviation work**, not a generic SaaS dashboard and not a single MRO module.

It must feel:

- premium and aviation-specific
- technically serious
- globally usable
- regulator-aware without pretending to be a regulator
- modular so a charter operator, an MRO, an OEM, a student, and an authority do not receive the same product surface

---

## 2. Who the ecosystem is for

### Enterprise organizations

Airlines, aircraft operators, business aviation and charter operators, MROs, AMOs, maintenance organizations, aircraft / engine / avionics / component manufacturers, suppliers, training organizations, schools, recruitment firms, and other aviation organizations.

### Authority / regulatory

Aviation authorities, airworthiness and safety inspectors, licensing officers, authorized auditors, and investigation / oversight personnel **where legally appropriate**. Access is mandate- and case-scoped. It is never “pick an operator from a dropdown.”

### Professionals

Technicians / AMEs, inspectors, engineers, quality, planners, technical records, continuing airworthiness, reliability, stores / logistics, management, and (later, only where a module requires it) pilots.

### Education

Students, instructors, school administrators.

### Individuals

Independent professionals, job seekers, publication subscribers, training subscribers.

A **person may belong to multiple organizations** and still hold a personal AVIOPEC identity. Organization A’s aircraft, findings, personnel, and commercial data must never leak into Organization B.

---

## 3. Product promise

| Promise | Meaning |
|---------|---------|
| Operational integrity | Findings, work, independent inspection, and technical records remain controlled and auditable. |
| Least privilege | An administrator of a tenant does not automatically receive sign-off or inspection authority. |
| Honest catalog | Manufacturer and authority surfaces state Catalog / Connected / Unavailable truthfully. |
| Modular purchase | Operations, records, manufacturer, jobs, publications, AI, and security add-ons are separable. |
| Human authority | Licensed people certify. Software records, constrains, and traces. |

---

## 4. What already delivers the core promise

The repository already implements the operational spine:

- tenant / organization / facility
- aircraft
- findings and work execution
- technician sign-off with eligibility snapshots
- independent inspection, rejection, rework
- controlled closure and technical records
- audit / timeline
- Product UX (role-aware navigation, aircraft workspace, finding detail)
- Manufacturer Catalog and reusable manufacturer workspaces (catalog-honest)

The next generation **wraps an ecosystem around that spine**. It does not replace it.

---

## 5. Public website (future)

The public site is a **trust and acquisition surface**, not the operator application.

Suggested information architecture:

| Section | Purpose |
|---------|---------|
| Platform | What AVIOPEC is; modular ecosystem |
| Solutions | Operator, MRO, OEM, records, quality |
| Industries | Airline, business aviation, rotorcraft, training |
| Security | Zero-trust story; what is baseline vs premium |
| AI | Advisory only; prohibitions stated plainly |
| Manufacturers | Catalog concept; no fake connectivity |
| Professionals | Portable profile (future) |
| Students | Learn / student plan |
| Authorities | Mandate-based portal (future) |
| Publications | Editorial aviation media (distinct from Technical Library) |
| Jobs | Employment marketplace |
| Marketplace | Parts/services commerce (distinct from airworthiness) |
| Pricing | Entitlement-based packaging |
| Resources | Docs, status, compliance papers |
| Company | Trust, governance |
| Support | Human + Level-1 AI |
| Sign in | Existing session/OIDC |

Visual identity: aviation-specific, dark operational product + restrained public marketing. Avoid generic “blue SaaS gradient.” See [AVIOPEC_UX_DESIGN_SYSTEM.md](AVIOPEC_UX_DESIGN_SYSTEM.md).

The operator application remains vanilla JS UX 2.0 / Workspace Engine. The public site may later be a separately deployed static/marketing surface; it must not become a second operational client.

---

## 6. Design principles for product decisions

1. **Safety before growth.** A jobs board must never ship before MFA and entitlement controls if internet exposure is planned.
2. **One object, one meaning.** “Finding” means `ops_findings`. Deferred defects, incident command, and Event Fabric `FindingRaised` stay distinct.
3. **Labels are not law.** “OEM Portal” is an internal manufacturer workspace, not an OEM-owned integration.
4. **Advertising is labeled.** Paid content never looks like an AD, SB, AMM, or inspection decision.
5. **Education is not operations.** Student accounts cannot sign, inspect, or close live aircraft records.

---

## 7. Questions reserved for the product owner

- Which customer is first after current operator/MRO demo: business aviation, MRO network, or OEM catalog expansion?
- Whether AVIOPEC is sold as a Mercury overlay brand or the primary public brand.
- Which aviation authorities, if any, will ever be real integration partners versus catalog entries.
- Whether professional credentials are portable across tenants in v1 of Professional, or remain org-verified only.
