# AVIOPEC Security Architecture

**Status:** Design only — not authorized for implementation  
**Reuse:** cookie sessions, Argon2id, OIDC+PKCE, CSRF origin check, rate limits, Redis in production, NGINX CSP/HSTS, `record_audit`, tenant 404 IDOR pattern

Public internet exposure is an **eventual** requirement. Design for blast-radius minimization now; do not treat LAN Compose `:3000` as the public posture ([docs/pilot/SECURITY.md](../pilot/SECURITY.md)).

---

## 1. Zero-trust posture

Assume:

- The browser is hostile.
- A stolen session cookie is a serious incident.
- A compromised tenant admin is not a compromised platform.
- A compromised AI prompt is not a data-exfiltration channel.
- IP geolocation is a **signal**, not identity.

Every request is authenticated, authorized, tenant-scoped, rate-limited, and auditable.

---

## 2. Defense in depth (map to current vs future)

| Control | Today | Target |
|---------|-------|--------|
| TLS in transit | Production NGINX + Let's Encrypt | Required on public site |
| Encryption at rest | Postgres volume / host disk; optional backup key | CMEK as **premium**, not baseline hole |
| Password hashing | Argon2id | Keep |
| Session | Opaque HttpOnly cookie, fixation rotate on login | Device inventory, revocation UI, idle timeout policies |
| MFA | TOTP enforced on production / HTTPS (`mfa.py`, Alembic `20260824_0029`) | WebAuthn/passkeys next; no recovery bypass |
| SSO | OIDC auth-code + PKCE | Keep; add SAML as **integrate/buy** for enterprise |
| API auth | Session cookie; optional `MERCURY_API_KEY` / platform PATs | OAuth2 client credentials + scoped service accounts |
| CSRF | SameSite + Origin/Referer check | Keep; never weaken for SPA fashion |
| XSS | `esc()` in UI; CSP | Tighten `script-src` (unpkg is a local-dev exception) |
| Injection | SQLAlchemy bound params | Keep; forbid string-built SQL |
| SSRF | Not a first-class review yet | URL allow-lists for webhooks, OEM fetches, previews |
| Upload | `platform_file_objects` locators | Type/size limits, AV scan, no executable inline |
| Rate limit | Login + API Redis buckets | Keep; add bot/abuse scoring |
| Headers | CSP, HSTS, XFO, nosniff, Referrer-Policy, Permissions-Policy | Keep |
| Secrets | `.env` not in git; production secret gating | Vault/KMS; rotation runbook |
| Tenant isolation | Session org + query predicates + 404 | Keep; add row-level tests for every new table |
| Audit | `audit_events` + `ops_events` | Split cyber vs operational retention |
| Backup | scripts + optional encryption | Tested restore; backup access audited |

---

## 3. Authentication evolution

### Baseline (every customer)

- Unique identities (no shared `operator` password in production — already refused when `MERCURY_SEED_DEMO=true`)
- Argon2id passwords **or** SSO
- MFA for all interactive users on internet-facing deployments
- Session rotation, logout, password-change session revoke (exists)
- Login failure audit + rate limit (exists)

### Step-up authentication

Implemented (generic `require_controlled_action`): technician sign-off, inspection accept/reject, numbering-rule changes, inspection-policy changes.

Future additional actions (same helper, not yet wired): authority evidence download, bulk export, billing admin, MFA disable, release-to-service, reopen CLOSED, security-policy changes.

Step-up may be MFA re-prompt, passkey, or SSO `acr` — **not** “type password again in a hidden field.”

### Passkeys / WebAuthn

Enrollment column already allows `method=webauthn`. Treat as baseline-capable; UX and attestation policy are implementation work.

### SAML

Buy/integrate via the same identity broker as OIDC. Do not write a custom SAML stack.

---

## 4. Session and device

Target session record (Redis JSON or table):

- session id (opaque)
- user id, org context, site context
- created / last seen
- user-agent hash, device label
- IP (for signal), geo country **hint**
- risk score
- MFA completed / step-up timestamp

Users can revoke sessions. Admins can revoke tenant sessions. Privileged actions log session id on `ops_events` / `audit_events`.

---

## 5. Country / jurisdiction / restriction engine

Detailed design: [AVIOPEC_GEOGRAPHIC_COMPLIANCE.md](AVIOPEC_GEOGRAPHIC_COMPLIANCE.md).

### Inputs (signals)

- Login country (declared)
- IP geolocation (hint)
- Account country
- Organization country (`organizations.country` exists)
- Facility country (`org_sites.country` exists)
- Device / session risk
- Aviation jurisdiction (org policy, authority mandate)
- Export-control / sanctions lists (**buy data**, do not scrape ad-hoc)
- Contractual geo rules
- Customer-defined policies

### Actions (configurable, versioned)

`ALLOW` · `STEP_UP` · `LIMIT` · `READ_ONLY` · `REQUIRE_REVIEW` · `TEMPORARY_BLOCK` · `DENY`

### Rules

1. **Do not permanently ban solely because an IP geolocates to a country.**
2. Prefer step-up + review for anomalies (travel, VPN, CDN).
3. Every evaluation stores policy version, inputs (redacted), action, actor.
4. Policies are code+data: versioned rows, not scattered `if country ==`.
5. Operational deny (cannot sign) is distinct from authentication deny (cannot log in).

---

## 6. Security product tiers

**Core security is never intentionally weakened to sell a higher tier.**

### Must exist for every customer (AVIOPEC Secure baseline)

- TLS, hashed credentials, session security, CSRF, CSP, rate limits
- MFA on internet-facing interactive login
- Tenant isolation and 404 IDOR
- RBAC + overlay deny-closed + eligibility for controlled acts
- Audit of authn/authz failures and privileged ops
- Encrypted backups **available**; tested restore runbook
- Vulnerability management (dependabot/CI) and incident response runbook
- Honest security headers

### AVIOPEC Secure+ (premium)

- Conditional access (device, geo policy packs)
- Customer IP allowlists
- Advanced session analytics
- Longer interactive session policies with step-up
- Security webhooks (auth failures, MFA changes)

### AVIOPEC Enterprise Security

- Enterprise SSO (OIDC/SAML) at scale, SCIM later
- Managed device restrictions (MDM signal)
- SIEM export (CEF/OCSF)
- Privileged access workspace (break-glass with dual control)
- Extended audit retention
- Security API

### AVIOPEC Regulated

- Dedicated environment option
- Customer-managed encryption keys
- Enhanced backup locality
- Advanced compliance reporting packs
- Authority-ready evidence export under mandate

Premium is **more control and evidence**, not “we turn off MFA on the cheap plan.”

---

## 7. Application security (web)

- Keep vanilla JS with `esc()`; no `innerHTML` of untrusted API strings.
- CSP: production already tighter than local (unpkg Leaflet). Public site must not use `unsafe-eval`.
- File upload: content-type allow-list, size cap, store outside web root, scan asynchronously, block until clean for CONTROLLED TECHNICAL.
- SSRF: outbound fetch allow-list for OEM/connectors.
- Dependency pinning + CI.

---

## 8. Service authentication

| Principal | Mechanism |
|-----------|-----------|
| Browser operator | Session cookie |
| Mobile app | Same session or bound refresh **only if** equivalent controls; prefer cookie on WebView / BFF |
| Tenant integration | Platform PAT / future OAuth client |
| Internal job | Service identity, not a human Operator role |
| AI worker | Least-privilege token; no `*` |

Machine keys cannot switch org context (already). Keep that invariant.

---

## 9. Secrets, keys, DR

- No secrets in git (already).
- Rotate `MERCURY_SESSION` signing/store secrets, OIDC client secrets, backup keys.
- DR: RPO/RTO defined per tier; Regulated may require regional failover.
- Incident response: isolate tenant, revoke sessions, preserve audit, legal hold.

---

## 10. Anomaly and abuse

Baseline: rate limits + login failure audit.

Later: impossible-travel **hints**, credential stuffing detection, mass download detection, privileged-action baselines. Export to SIEM on Enterprise Security.

---

## 11. Blast-radius rules

- Compromise of one org’s admin ≠ read of another org.
- Compromise of L1 support AI ≠ tenant document store.
- Compromise of marketplace seller ≠ findings database.
- Compromise of one worker ≠ Postgres superuser (least-privilege DB roles — **future hardening**).
