# AVIOPEC Geographic and Compliance Policy

**Status:** Design only — not authorized for implementation  
**Country is a risk/compliance signal, not identity proof.**  
**Do not** hardcode a homemade sanctions-country list.

---

## 1. Dedicated policy layer

Geographic / compliance evaluation is stage 13 of the [access-decision pipeline](AVIOPEC_ACCESS_CONTROL_ARCHITECTURE.md). It does not replace MFA, membership, or tenant isolation.

### Inputs (signals)

| Signal | Source today | Notes |
|--------|----------------|-------|
| IP-derived country | Missing | GeoIP **hint**; VPN/CDN common |
| Account country | Missing (extend `org_users`) | Declared |
| Organization country | `organizations.country` | Exists |
| Facility country | `org_sites.country`, `platform_facilities.country_code` | Exists |
| Device / session history | Session store (partial) | Extend |
| Impossible travel | Missing | Hint only |
| Customer policy | Missing | Versioned rows |
| Sanctions / export-control | Missing | **Buy/integrate data** |
| Contractual restrictions | Missing | Customer-configured (premium pack) |

### Outcomes

`ALLOW` · `STEP_UP_MFA` · `RESTRICTED_MODE` · `READ_ONLY` · `MANUAL_REVIEW` · `TEMP_BLOCK` · `DENY`

Policies are **versioned, auditable, configurable, jurisdiction-aware**. Store `policy_id`, `policy_version`, redacted inputs, outcome, actor. Not scattered `if country ==`.

### Rules

1. Do **not** permanently ban solely because an IP geolocates to a country.
2. Prefer step-up + review for travel, VPN, CDN, corporate egress.
3. Operational deny (cannot sign) ≠ authentication deny (cannot log in).
4. Baseline MFA and tenant isolation remain on even when geo policy is `ALLOW`.
5. Customer-configurable geo packs are **premium** (`ADVANCED_SECURITY`). Platform-default “block obviously hostile sessions” may be baseline abuse control — still not a DIY sanctions list.

---

## 2. Sanctions / export-control architecture

AVIOPEC **must not** automatically make legal determinations.

### Integration shape (future)

```
Authoritative source (government / commercial provider / customer system)
  → ingested list/version + effective date
  → matcher (org, person, entity, aircraft, address — as contracted)
  → matching result (hit / no-hit / inconclusive)
  → policy rule (what the customer/deployment configured)
  → decision (REVIEW default for hits)
  → optional manual override (who, why, expiry)
  → audit record
```

| Field | Purpose |
|-------|---------|
| `source` | Provider name |
| `list_version` | Reproducibility |
| `effective_date` | Temporal law |
| `match_result` | hit / none / error |
| `subject` | org / person / entity context |
| `rule` | policy that fired |
| `decision` | REVIEW / DENY / ALLOW-with-override |
| `override` | named, time-limited, audited |
| `reason` | human |

**Default for a positive match:** `MANUAL_REVIEW` or `DENY` per legal-approved policy — never silent ALLOW. Inconclusive / source outage: **fail closed for export-controlled document classes**; do not fail closed the entire login without an approved playbook (availability vs compliance is a product-owner/legal call).

**AVOID:** scraping ad-hoc websites; embedding a static country enum in Python; letting AI “decide” sanctions.

Potential future providers (not selected): government publications, commercial compliance vendors, customer-provided feeds. Architecture is **adapter + versioned snapshot**, same pattern as billing providers.

---

## 3. Export-controlled documents

RESTRICTED / OEM LICENSED technical content may require:

- entitlement + seat
- classification
- geo/policy outcome not DENY
- no Audit Room export if policy forbids
- no L3 AI retrieval if the user cannot `GET` the document

IP country alone must not unlock a manual.

---

## 4. VPN and bypass (honesty)

A determined user can change IP. Geo policy is **defense in depth and contractual control**, not a border. Combine with MFA, device trust (premium), step-up, download anomaly detection, and audit. Threat model: [AVIOPEC_ACCESS_THREAT_MODEL.md](AVIOPEC_ACCESS_THREAT_MODEL.md).

---

## 5. Suggested entities (no migrations)

- `geographic_policy` + `geographic_policy_version` (JSON/YAML rules, not code)
- `policy_evaluation` (or `audit_events` details with policy_id)
- `sanctions_list_snapshot` + `sanctions_match` + `sanctions_override`

Premium SKU `ADVANCED_SECURITY` enables customer-editable policies. Baseline deployments may ship a platform-managed empty/allow policy.
