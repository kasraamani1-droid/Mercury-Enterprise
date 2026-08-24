# AVIOPEC Ecosystem Modules

**Status:** Design only — not authorized for implementation  
Covers editorial publications, jobs, advertising, marketplace, and manufacturer extension.

These modules **must not** mutate findings, inspections, or technical records.

---

## 1. Manufacturer / OEM ecosystem

### What exists

- Global `oem_manufacturers` catalog (ATR, Airbus, Bell, Boeing, … plus Textron, Thales)
- Filters: All Manufacturers / Aircraft / Rotorcraft / Engines / Avionics / Systems
- Reusable workspace: Overview, Products/Systems, Technical Resources, Support, Active Records, Integrations
- Org-scoped support directory (`oem_support_resources`)
- Honest empty states; **no live OEM APIs**
- Integration values today include `CATALOG_ONLY` and `INTERNAL_REFERENCES`
- Overlay auth: technicians can read; manage/link is supervisor+

### Target integration states (align names; do not imply connectivity)

| State | Meaning |
|-------|---------|
| `CATALOG` | Directory card only |
| `AVAILABLE` | Integration product exists; this tenant has not configured it |
| `CONFIGURED` | Credentials/config present; not proven healthy |
| `CONNECTED` | Authenticated health check succeeding |
| `DEGRADED` | Connected but errors |
| `SUSPENDED` | Disabled by AVIOPEC or OEM |

UI copy: never “official OEM portal” unless a contract and `CONNECTED` (or better) exist.

### Future workspace content (authorized data only)

Products, families, engines, avionics, systems, components, **authorized** publications links (existing `publications` + OEM link API), operator relationships, fleet applicability, support cases (tenant-owned, not scraped).

Link `fleet_manufacturer_id` rather than forking `manufacturers`.

---

## 2. Aviation e-publications (editorial)

**Distinct from** Technical Library (`/api/v1/publications`) which is AMM/SB/EO **metadata**.

Editorial content: industry news, maintenance articles, systems explainers, regulatory **news** (not official AD text unless licensed), safety lessons, careers, interviews, OEM announcements (labeled).

### Subscriptions

FREE · PROFESSIONAL · TECHNICAL · STUDENT · ENTERPRISE · AUTHORITY

Features: newsletters, saved articles, alerts, topic feeds, org-wide seats, premium technical journalism.

**Editorial ≠ advertising.** Sponsor slots are labeled. Technical search / AI L3 must not boost sponsors.

Do not store copyrighted OEM manuals as magazine articles.

---

## 3. Jobs platform

Actors: employer org, recruiter account, candidate (professional/individual).

Objects: posting, application, saved job, alert, consent.

Matching (advisory): licence, endorsement, location, aircraft type, discipline, employment type, shift, experience — using **verification states**, never “authority certified” for self-declared skills.

### Monetization (later)

Standard post, featured post, recruiter seat, enterprise recruiting, talent search, verified employer.

### Privacy

Employers see candidate data **only** after application or explicit consent. No silent scrape of another tenant’s `personnel_*` tables. Org A employment records are not a résumé database for Org B.

---

## 4. Advertising / sponsorship

Advertisers: manufacturers, MROs, training, tooling, avionics, suppliers, schools, recruiters, service providers.

Placements: publication, jobs, marketplace, manufacturer **promotion** (not catalog ranking of airworthiness), newsletter, events.

### Hard rules

1. Clearly labeled (`Advertisement`, `Sponsored`).
2. Must not resemble AD / SB / AMM / inspection decision UI.
3. Must not influence safety-critical recommendations or L3 answers.
4. Must not manipulate technical library search order.
5. Paid manufacturer promotion ≠ `CONNECTED` integration.

---

## 5. Marketplace

### What exists

`/api/v1/marketplace` — sellers, products, listings, quotes, carts, orders, reviews. Org-scoped commercial demo.

### Future

Parts, tooling, GSE, maintenance services, training, engineering, calibration, logistics.

Add: supplier verification **state**, RFQ, purchase request, optional PO link to `logistics` (commercial), traceability **documents as commercial artifacts**.

### Isolation from airworthiness

| Marketplace | Operations |
|-------------|------------|
| Order status `shipped` | Does not close a finding |
| Seller rating | Not an inspection |
| “PMA part listed” | Not installed configuration until logistics + configuration APIs say so |

Do not put `airworthy: true` on a listing.

---

## 6. Shared platform needs

- Entitlements for which modules are on
- Notifications (job alerts vs inspection alerts — different templates, no leakage)
- Identity categories (recruiter vs technician)
- Audit of downloads and applications
