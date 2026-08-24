# AVIOPEC Entitlement Architecture

**Status:** Design only — not authorized for implementation  
**Do not** start subscriptions, billing, or payment providers from this document.  
**Do not** gate baseline security behind a paid plan.

Entitlement is **separate** from user authorization.

- **Entitlement:** has this organization or individual account been granted this *product capability*?
- **Permission:** may *this user* use that capability in the active workspace?
- **Aviation authorization:** may this person perform a *controlled aviation act*?

Both entitlement and permission must be satisfied. Aviation authorization is additional for certifying actions.

---

## 1. Runtime equation

```
ALLOW capability C for user U in context X
  = authenticated + MFA/session OK
  + active membership in X
  + EntitlementService.allows(account_of(X), C)
  + AviopecAuthz.allows(U, permission_for(C))
  + (if controlled aviation act) eligibility OK
  + resource in scope
  + geo/risk policy not DENY
```

Never:

```
if plan_name == "ENTERPRISE":
    return True
```

Plans are catalogs that **emit** entitlements, features, limits, and add-ons. Routers check **feature keys** and **limit keys**.

---

## 2. Plan → entitlement → feature → limit → add-on → usage policy

```
PLAN (catalog SKU, renameable)
  → ENTITLEMENTS (boolean capabilities, e.g. OPERATIONS=true)
    → FEATURES (UI/API flags, e.g. findings.workflow, oem.catalog)
      → LIMITS (max_users, max_aircraft, storage_gb, ai_tokens, api_calls, pub_seats, recruiter_seats, retention_days)
    → ADD-ONS (optional extra entitlements)
    → USAGE POLICY (fair use, overage, grace)
```

A customer can be moved between plans without code changes if the entitlement rows change.

### Example

| Layer | Example |
|-------|---------|
| Plan | “MRO Standard” (marketing name — irrelevant to code) |
| Entitlements | `OPERATIONS`, `MAINTENANCE`, `TECHNICAL_RECORDS`, `MANUFACTURERS` |
| Features | `findings.lifecycle`, `inspection.independent`, `oem.catalog.read` |
| Limits | `max_users=50`, `max_aircraft=40`, `retention_days=2555` |
| Add-on | `AI_TECHNICAL`, `E_PUBLICATIONS` |
| Not included | `JOBS`, `AUTHORITY_PORTAL`, `ADVANCED_SECURITY` |

A technician in that org:

- Entitlement `OPERATIONS` = true
- Permission `work.sign` = true (role overlay)
- Aviation authorization for sign-off = required separately
- Entitlement `ADVANCED_SECURITY` = false → cannot open security-policy admin even if someone clones a permission string

A security administrator in the same org **after** add-on `ADVANCED_SECURITY`:

- Entitlement true
- Permission `security.policy.manage` = true
- Technician still denied that permission

---

## 3. Capability catalog (keys — not SKUs)

Use stable keys in code. Marketing names may change.

| Key | Meaning |
|-----|---------|
| `OPERATIONS` | Findings / work / inspection Product UX |
| `MAINTENANCE` | MRO execution lane (sibling; not a second snag system) |
| `TECHNICAL_RECORDS` | Records, amendments, exports |
| `MANUFACTURERS` | Manufacturer catalog / workspace |
| `E_PUBLICATIONS` | Licensed / subscriber technical or editorial content |
| `AI_SUPPORT` | L1 authenticated help |
| `AI_TECHNICAL` | L2/L3 with authorized sources |
| `ADVANCED_SECURITY` | Customer-configurable geo, IP allowlists, SIEM, etc. |
| `AUTHORITY_PORTAL` | Mandate/case portal (authority tenants only) |
| `JOBS` / `RECRUITING` | Talent products |
| `MARKETPLACE` | Commercial market |
| `API_ACCESS` | Tenant API / OAuth clients |
| `ANALYTICS` | Aggregated insights |
| `MOBILE_WORKFORCE` | Native/PWA workforce features beyond responsive web |

Baseline security (`MFA`, tenant isolation, audit) is **not** in this catalog as a sellable off-switch.

---

## 4. Who holds the entitlement?

| Holder | Use |
|--------|-----|
| Organization (or billing account spanning orgs) | Operations, records, manufacturer, API, security packs |
| Individual account | Personal publications, job search, personal AI, training |
| Authority organization | Authority portal seats |
| Training organization | Learn; **not** production certifying |

**Effective set** for a session:

```
org_entitlements(active org)
  ∪ individual_entitlements(user)
  − org_policy_denies   # org can disable L3 AI even if the person bought it personally
  − context_denies      # STUDENT context cannot activate OPERATIONS certifying features
```

Personal `E_PUBLICATIONS` must not open employer `ops_findings`.

---

## 5. Limits must not weaken security

Limits are **capacity**, not authorization bypasses.

| Limit | Correct behavior | Forbidden |
|-------|------------------|-----------|
| max_users | Refuse new invites at cap | Share one login |
| max_aircraft | Refuse new aircraft | Hide other tenants’ aircraft as a “limit” |
| storage | Refuse upload | Disable malware scan on cheap plans |
| AI tokens | Degrade to “quota exceeded” | Skip authz envelope |
| API calls | 429 | Wider scopes after quota |
| retention | Legal/policy retention floor remains | Delete audit because plan is cheap |
| publication seats | Seat check | Leak OEM PDF without seat |

If a plan is downgraded **while a session is active**, the next request must re-evaluate entitlements (session is not a cache of paid features). Same for role changes.

---

## 6. Relationship to `platform_feature_flags`

Tables `platform_feature_flags` and `platform_org_feature_flags` **exist** and are **not** currently used as AVIOPEC product gates. Seed includes `platform.mfa_required` (must **never** disable production MFA — MFA is baseline, not a flag customers turn off).

**Recommendation:** keep platform flags for engineering kill-switches. Put **commercial** entitlements in dedicated `entitlement` / `organization_entitlement` rows so a support engineer toggling a debug flag cannot be confused with a paid SKU.

---

## 7. Document / publication entitlements

Document access = entitlement + classification + licence/seat + applicability + permission + geo.

| Source | Entitlement / licence |
|--------|------------------------|
| Public help / marketing | none or PUBLIC |
| Subscriber editorial | individual or org `E_PUBLICATIONS` |
| Customer-owned procedures | org membership + INTERNAL class |
| OEM-licensed AMM/CMM | org licence + seat + aircraft applicability |
| Regulatory correspondence | authority grant or org REGULATORY class |

Revision and effective date already matter for publications and technical records — keep immutable locators. See [AVIOPEC_DATA_GOVERNANCE.md](AVIOPEC_DATA_GOVERNANCE.md).

---

## 8. Security / commercial boundary (repeat for implementers)

| Always on | Paid extra |
|-----------|------------|
| MFA, TLS, RBAC, isolation, audit, rate limit, CLOSED immutability, eligibility, step-up for wired controlled actions | SSO/SAML at scale, SCIM, custom geo packs, IP allowlists, MDM, SIEM, extra retention, CMEK, dedicated env |

`ADVANCED_SECURITY` adds **customer-configurable** policy packs. It does not sell “optional MFA.”

---

## 9. Suggested entities (no migrations now)

- `entitlement_catalog` (key, description, baseline vs commercial)
- `plan_catalog` + `plan_entitlement` + `plan_limit`
- `organization_entitlement` / `individual_entitlement` (granted_at, source=`plan|addon|comp|trial`, expires_at)
- `usage_counter` (period, key, quantity) — later
- Billing account / subscription — **later**, provider-independent ([AVIOPEC_COMMERCIAL_MODEL.md](AVIOPEC_COMMERCIAL_MODEL.md))

---

## 10. Evaluation placement in the pipeline

Entitlement runs **after** membership and **before** fine-grained permission so a user without Operations cannot even reach `finding.view` on live records (except public/individual surfaces). Missing entitlement → 403 `entitlement_required` (authenticated) rather than 404, unless the resource is cross-tenant (still 404).
