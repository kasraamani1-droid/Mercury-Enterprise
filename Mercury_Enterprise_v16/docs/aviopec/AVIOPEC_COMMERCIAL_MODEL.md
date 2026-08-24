# AVIOPEC Commercial Model

**Status:** Design only — not authorized for implementation  
**Do not** implement a payment provider in this phase.  
**Do not** gate security baseline behind a plan name.

---

## 1. Entitlement architecture

Never scatter `if plan == "ENTERPRISE"` through routers.

```
PLAN (catalog)
  → ENTITLEMENTS (booleans / quotas)
    → FEATURES (product flags)
    → LIMITS (seats, aircraft, storage, AI tokens, API calls)
    → POLICY (retention days, SSO required, geo pack)
```

Runtime: `EntitlementService.allows(org_id, user_id, feature_key)` used **after** authn and **beside** permission checks.

Full model: [AVIOPEC_ENTITLEMENT_ARCHITECTURE.md](AVIOPEC_ENTITLEMENT_ARCHITECTURE.md).

A user may have personal entitlements (publications, jobs) **and** org entitlements (operations). Effective set = union with org policy constraints (org can disable L3 AI even if the user paid personally).

---

## 2. Candidate plans

| Plan | Typical buyer | Includes (intent) |
|------|---------------|-------------------|
| Individual Free | student / explorer | L1 help, public pubs, job search |
| Individual Professional | AME / inspector person | professional profile, premium pubs |
| Student / Instructor | schools | Learn; no live certifying actions |
| Small Operator | charter / small fleet | Operations core, limited aircraft |
| MRO | maintenance orgs | Operations + more seats + supply |
| Enterprise | airline / large MRO | SSO, admin, API, retention |
| OEM | manufacturers | Manufacturer workspace + listings |
| Supplier | parts/services | Marketplace seller |
| Authority | NAAs | Authority portal seats |
| Custom Enterprise | contract | negotiated entitlements |

Add-ons: AI L2/L3, e-Publications, Jobs/Recruiting, Manufacturer integrations, analytics, Security+, Compliance packs, digital records storage, API, premium support.

---

## 3. Billing domain (provider-independent)

Objects:

- Billing account (may map 1:1 to organization or to a company holding several orgs)
- Subscription (plan + add-ons + quantity)
- Price book (per-seat, per-aircraft, per-facility, usage)
- Invoice, credit, discount, tax jurisdiction
- Trial, grace, cancel, renew
- Usage records (AI tokens, API, storage)

Adapter interface: `BillingProvider.create_subscription`, `record_usage`, `webhooks`. Stripe/Adyen/etc. are **adapters**, not the domain.

Do not put Stripe IDs on `ops_findings`.

---

## 4. Monetization map

| Stream | Customer | Value | Billing unit | Dependencies | Risk | Margin (qualitative) | Phase |
|--------|----------|-------|--------------|--------------|------|----------------------|-------|
| SaaS operations | Operator / MRO | Controlled findings/records | org + seats and/or aircraft | Current ops platform | High value, high duty of care | High | 1–2 |
| Per-aircraft | Operators | Fleet scale | aircraft active | fleet registry | Under/over counting | High | 2 |
| Facility | MRO networks | Multi-base | site | `org_sites` | Low | Medium | 2 |
| Premium security | Enterprise | SSO, SIEM, CMEK | org | baseline security | Selling fear vs trust | High | 2–3 |
| AI L1 | All internet | Support deflection | included / fair use | gateway | Cost overrun | Low | 2 |
| AI L2/L3 | Ops + library | Productivity | tokens + seat | authz envelope | Safety/hallucination | Medium | 3–4 |
| e-Publications | Individuals / orgs | Media | subscription | CMS | Copyright, ads conflict | Medium | 3 |
| Jobs | Employers | Hiring | post / seat | consent | Privacy, spam | Medium | 3 |
| Advertising | Industry vendors | Reach | impression/campaign | labeled ads | Trust damage if unlabeled | High | 4 |
| Marketplace take-rate | Sellers/buyers | Commerce | GMV % / listing | payments, KYC | Liability, PMA claims | Medium | 4–5 |
| OEM integration | OEMs / operators | Connected data | connection + seat | real OEM APIs | Fake connectivity | High | 5+ |
| API access | IT | Automation | calls / OAuth client | scopes | Data exfil | Medium | 2–3 |
| Analytics | Quality/reliability | Insights | org | ops data | Misleading KPIs | Medium | 3 |
| Storage | Records-heavy | Retention | GB | files + class | Cost, malware | Medium | 2 |
| Premium support | All | Human 24/7 | contract | staff | SLA | Medium | 2 |
| Training / Learn | Schools | LMS-lite | seat | not ops | Credential confusion | Medium | 4 |
| Implementation | Enterprise | Onboarding | SOW | professional services | Scope creep | Medium | 2 |
| Custom integration | Enterprise | Connectors | SOW | APIs | Support burden | Medium | 3 |

**Do not implement every stream.** Sequence follows [AVIOPEC_ROADMAP.md](AVIOPEC_ROADMAP.md).

---

## 5. Pricing principles

- Operations pricing should reflect **duty of care**, not race-to-bottom seats.
- Student plans cannot buy inspection accept.
- Authority plans cannot be “Enterprise Operator with a badge.”
- Advertising never discounts safety controls.
