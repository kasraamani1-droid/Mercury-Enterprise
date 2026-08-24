# AVIOPEC Product Packaging

**Status:** Design only — not authorized for implementation

Avoid dozens of unrelated products in the operator sidebar. Package **capabilities**; navigate **work**.

---

## 1. Recommended family

| Product name | User-facing job | Built from |
|--------------|-----------------|------------|
| **AVIOPEC Operations** | Findings, work, inspection, dashboard, aircraft ops workspace | `findings/`, `aviopec/`, Product UX |
| **AVIOPEC Fleet** | Aircraft identity, configuration entry points | `fleet/`, components |
| **AVIOPEC Records** | Technical records, amendments, timeline | `ops_technical_records`, timeline |
| **AVIOPEC Quality** | Inspection policy, independence, quality queues | admin policy + inspection UX |
| **AVIOPEC Manufacturer** | Catalog + manufacturer workspace | `oem/` |
| **AVIOPEC Supply** | Inventory, tools, purchasing | `logistics/` |
| **AVIOPEC Market** | Commercial marketplace | `marketplace/` |
| **AVIOPEC Library** | Controlled technical publications | `publications/` |
| **AVIOPEC Authority** | Mandate/case portal | new; catalog exists |
| **AVIOPEC Identity** | Profile, memberships, credentials | `org_users` + future professional |
| **AVIOPEC Secure** | MFA, devices, SSO, policies | `security/` + platform MFA |
| **AVIOPEC Assist** | AI L1–L3 | new envelope |
| **AVIOPEC Press** | Editorial publications | new CMS |
| **AVIOPEC Talent** | Jobs | new |
| **AVIOPEC Learn** | Training orgs / students | later |
| **AVIOPEC Connect** | APIs, webhooks, OEM connections | PATs + future OAuth |

Retired as **primary nav labels:** Command Ops SIM, Radar SIM, Cloud HA SIM — remain in Mercury shell as simulated, not AVIOPEC products.

---

## 2. Operator navigation grouping (product UX)

Keep the current AVIOPEC product nav pattern (Dashboard, Aircraft, Findings, My Work / Inspection, Technical Records, Maintenance, Manufacturers, Administration).

Map packages → **sections**, not 16 top-level icons:

| Section | Items |
|---------|-------|
| Work | Dashboard, Aircraft, Findings, My Work, Inspection |
| Records | Technical Records, Timeline, Library |
| Organization | Administration, Personnel (when entitled) |
| Ecosystem | Manufacturers, Supply, Market |
| Account | Profile, Security, Notifications |

Jobs, Press, Learn, Authority live in **their own shells** (or clearly separated modes) so an AME at work does not see recruiter chrome.

---

## 3. Naming notes

- Prefer **Manufacturers** in the UI (already). “OEM Portal” is internal.
- Prefer **AVIOPEC Press** or **AVIOPEC Briefing** over “Publications” to avoid clash with Technical Library.
- Prefer **AVIOPEC Talent** over “HR” to avoid clash with personnel employment.

---

## 4. Packaging vs entitlements

A customer buying **Operations + Records + Manufacturer** should not download Jobs or Ads code paths as required UX. Feature flags/entitlements hide routes; APIs still 403.
