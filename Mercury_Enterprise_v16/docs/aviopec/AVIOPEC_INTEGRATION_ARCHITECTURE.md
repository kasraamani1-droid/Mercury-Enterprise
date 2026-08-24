# AVIOPEC Integration and API Architecture

**Status:** Design only — not authorized for implementation  
**Reuse:** `/api/v1` FastAPI, OpenAPI enrichment, platform API keys/PATs, OIDC, connectors router, event fabric, webhook-shaped `platform_notifications.channel`

---

## 1. API principles

- Version in path (`/api/v1`); additive fields; breaking changes → `/api/v2` for that resource family only.
- Same authorization as interactive users for user-delegated tokens; narrower scopes for services.
- Tenant isolation identical to cookies (404 IDOR).
- Idempotency-Key on creates and controlled mutations (already used on several findings paths — **extend, don’t invent a second scheme**).
- Rate limits per principal + per org.
- Audit every privileged integration call.

---

## 2. Future integration families

| Family | Direction | Notes |
|--------|-----------|-------|
| Operator / MRO systems | both | Map later to findings — do not dual-write a second snag |
| ERP / finance | out | POs, invoices — commercial |
| HR | in | identities/memberships; not stamps |
| Training LMS | in | qualifications with TRAINING_ORG_VERIFIED |
| Inventory | both | logistics; not configuration until install API |
| OEM | in/out | only when `CONNECTED` |
| Regulatory | out | mandate packages |
| IdP | in | OIDC/SAML/SCIM |
| SIEM | out | security events |
| Notifications | out | email, push, Teams |
| Billing | out | provider adapter |
| Analytics | out | warehouse, not ops OLTP |

---

## 3. Service accounts

- OAuth2 client credentials **or** existing PAT model evolved with **scopes** (`findings.read`, `records.read`, `marketplace.quote`, never `*`).
- Bound to one organization.
- Cannot switch context (already true for API keys).
- Secret rotation with overlap window; old secret audit.

---

## 4. Webhooks

- Signed payloads (HMAC), timeout, retries with backoff, idempotent consumers.
- Event types from catalog (prefer existing event fabric names where they match).
- No finding description in webhook query strings.
- Disable on repeated failure; health endpoint.

---

## 5. OEM health

`CATALOG` → `AVAILABLE` → `CONFIGURED` → `CONNECTED` / `DEGRADED` / `SUSPENDED`

Health checks never run as the technician user. Failures do not invent data.

---

## 6. Build / buy / integrate / defer

| Capability | Recommendation | Why |
|------------|----------------|-----|
| Identity provider (OIDC) | **Integrate** (already) | Do not replace cookie sessions |
| SAML / SCIM | **Buy/integrate** broker | Do not write SAML |
| Payments | **Buy** adapter later | Domain stays internal |
| Email delivery | **Buy** (SES/Postmark) | Deliverability |
| Mobile push | **Buy** (FCM/APNs) | |
| Malware scanning | **Buy** (ClamAV cloud / vendor) | |
| SIEM | **Integrate** export | Don’t build a SIEM |
| Observability | **Integrate** (metrics exist; APM buy) | Prometheus already |
| Search | **Extend then buy** | `platform` search exists; OpenSearch later if needed |
| AI models | **Buy** + **build** envelope | |
| Document storage | **Integrate** S3-compatible | Locators already |
| Analytics warehouse | **Defer** | |
| IP geolocation | **Buy** MaxMind-class | Signal only |
| Sanctions / export lists | **Buy** licensed data | Legal risk if homemade |
| Passkeys | **Build** on WebAuthn libs | |
| Editorial CMS | **Build** modest or **buy** headless | Don’t overload `publications/` |
| Job board | **Build** on identity | Privacy-sensitive |
| Ad server | **Defer / buy** | Trust rules first |

**Do not reinvent** SMTP, card vaults, malware engines, or NAA systems of record.

---

## 7. Connector honesty

Existing `connectors` / ecosystem / connect routers are Mercury platform surfaces. AVIOPEC must not present them as certified OEM or authority pipes. Label SIM vs production.
