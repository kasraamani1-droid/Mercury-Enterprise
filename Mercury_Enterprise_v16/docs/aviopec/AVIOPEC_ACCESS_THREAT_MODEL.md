# AVIOPEC Access-Control Threat Model and Test Strategy

**Status:** Design only — not authorized for implementation  
**Scope:** authorization, entitlements, context, grants — not full STRIDE of the monolith.

Assume: hostile browser, stolen cookies, curious technicians with DevTools, compromised support laptops, leaked API keys, and honest mis-configuration.

---

## 1. Scenarios

### User guesses another tenant’s aircraft ID

| | |
|--|--|
| **Risk** | Cross-tenant read/write (IDOR) |
| **Current control** | Session `organization_id` predicates; foreign IDs **404** |
| **Required control** | Keep 404; apply to every new table; never leak via error text |
| **Recommended test** | Cross-tenant matrix: org A token + org B ids → 404 on GET/PATCH/sign |

### Technician manually calls inspector API

| | |
|--|--|
| **Risk** | Inspection accept without inspector overlay / independence |
| **Current control** | `AviopecAuthz` deny-closed overlay; eligibility + independent inspection; step-up when MFA on |
| **Required control** | Same; do not trust client role |
| **Recommended test** | Technician session POST `/inspections/{id}/accept` → 403; inspector without independence → 409 |

### Admin attempts maintenance sign-off

| | |
|--|--|
| **Risk** | IT admin certifies aircraft |
| **Current control** | `AviopecAuthz` grants admin all **permissions**; **eligibility** still needs personnel authorization — Alpha sign-off fails without a stamp. Overlay `administrator` is fully privileged. |
| **Required control** | Product-owner split: platform admin ≠ certifying authority |
| **Recommended test** | Administrator **without** `personnel_authorizations` → sign 403; after split, even permission `work.sign` absent |

### Expired contractor retains access

| | |
|--|--|
| **Risk** | Continuing ops after contract end |
| **Current control** | Membership `status` active/inactive; **no** `expires_at` |
| **Required control** | Expiry on membership; request-time deny; context switch refused |
| **Recommended test** | `expires_at` in the past → context POST 403 and findings GET 403/404 |

### Student attempts production endpoint

| | |
|--|--|
| **Risk** | Live records / accidental sign-off |
| **Current control** | **MISSING** (no student type) |
| **Required control** | Training org + `STUDENT` type + entitlement deny + 404 on production ids |
| **Recommended test** | Student membership cannot GET employer finding; cannot `work.sign` |

### Authority user exceeds granted audit scope

| | |
|--|--|
| **Risk** | Fishing across operators |
| **Current control** | Catalog only — no operator data access |
| **Required control** | Mandate × case × room; 404 outside scope |
| **Recommended test** | Grant C-GAVP only; GET other tail 404; expired room 403 |

### Compromised support account

| | |
|--|--|
| **Risk** | Unrestricted customer aviation data |
| **Current control** | Platform Administrator sees all orgs; no impersonation API; env password break-glass is **login**, not records |
| **Required control** | No default record access; support grant + expiry + audit; break-glass dual control |
| **Recommended test** | Support user without grant → 404 on customer findings; grant expired → deny |

### Stolen session

| | |
|--|--|
| **Risk** | Replay cookie until TTL |
| **Current control** | HttpOnly cookie, logout, password-change revoke, MFA on prod/HTTPS, step-up for five actions |
| **Required control** | Device inventory/revoke UI; idle timeout; step-up on more privileged acts; anomaly hints |
| **Recommended test** | Logout / revoke → subsequent API 401; step-up required after MFA for sign |

### API token leaked

| | |
|--|--|
| **Risk** | Machine-wide org access |
| **Current control** | Env `MERCURY_API_KEY` is deployment-wide; cannot switch org; cannot step-up. DB `platform_api_keys` **not** on auth path. |
| **Required control** | Scoped, tenant-bound, rotatable, revocable keys; never `*` |
| **Recommended test** | Key with `findings.read` cannot PATCH numbering; revoked key 401 |

### Employee in two orgs — wrong tenant context

| | |
|--|--|
| **Risk** | Writing Org B work while viewing Org A UI, or unioned lists |
| **Current control** | Single session org; APIs ignore client org unless membership-checked |
| **Required control** | Keep; never union tenants; audit context switches |
| **Recommended test** | Switch A→B; list contains only B; POST finding with A aircraft id → 404 |

### Geographic restriction bypass via VPN

| | |
|--|--|
| **Risk** | Policy evasion |
| **Current control** | **MISSING** geo engine |
| **Required control** | Signal-based policy (step-up/review); honesty that IP is insufficient; MFA + audit + download anomaly |
| **Recommended test** | Policy STEP_UP on country change; DENY only per versioned policy; no homemade list |

### AI retrieves cross-tenant data

| | |
|--|--|
| **Risk** | RAG as IDOR |
| **Current control** | `ops/ai/assist` uses `finding.read` + `organization_id` filter; no LLM |
| **Required control** | Retriever = same `can_access` as GET; entitlements; no pre-login ops data |
| **Recommended test** | Org A user prompt cannot return Org B finding text; L1 pre-login has no ops ids |

### Subscription expires while session continues

| | |
|--|--|
| **Risk** | Paid feature remains until cookie dies |
| **Current control** | **MISSING** entitlements |
| **Required control** | Evaluate entitlements **per request**; grace policy explicit |
| **Recommended test** | Disable `OPERATIONS` mid-session → next findings GET 403 `entitlement_required` |

### Downgraded plan still exposes premium API

| | |
|--|--|
| **Risk** | `ADVANCED_SECURITY` or `AI_TECHNICAL` after downgrade |
| **Current control** | Missing |
| **Required control** | Feature keys on those routers; no plan-name `if` |
| **Recommended test** | Remove add-on → premium route 403; baseline MFA still on |

### Role changed while session remains active

| | |
|--|--|
| **Risk** | Stale `session.role` / overlay |
| **Current control** | Session role set at login/context switch; overlay loaded from DB **per request** in `AviopecAuthz.profile_for` |
| **Required control** | Re-read membership/profile each request (overlay already); refresh session role on sensitive actions or TTL |
| **Recommended test** | Demote overlay technician→readonly; next `work.sign` 403 without re-login |

---

## 2. Additional required tests (authorization suite)

Future `tests/test_aviopec_access_matrix.py` (name TBD) should cover:

- Cross-tenant matrix (read/write/sign)
- Cross-facility (site-limited membership)
- Role/permission matrix (technician vs inspector vs viewer)
- Entitlement denied vs permission denied vs authorization denied (distinct reason codes)
- Inactive / expired / revoked membership
- Wrong active context
- Student isolation
- Authority / Audit Room scope + expiry
- External auditor scope
- Service-account scope + revocation
- Geographic policy version recorded
- Step-up required / valid / expired (exists in `test_aviopec_mfa.py` for five actions)
- Session revocation
- Entitlement downgrade mid-session
- Support-access expiry
- AI authorization inheritance (retriever ⊆ GET)

Keep existing AVIOPEC workflow, integrity, admin, MFA, and tenant tests. Access tests **add** matrices; they do not replace eligibility tests.

---

## 3. Reason codes (for tests and UX)

Stable codes help tests and honest UI (“why is Sign disabled”):

`unauthenticated` · `mfa_required` · `step_up_required` · `membership_inactive` · `membership_expired` · `wrong_context` · `entitlement_required` · `permission_denied` · `aviation_authz_missing` · `independence_conflict` · `resource_not_found` · `workflow_illegal` · `record_immutable` · `geo_denied` · `risk_review` · `grant_expired` · `support_scope`

Cross-tenant remains **404** without a distinct “other org exists” code.
