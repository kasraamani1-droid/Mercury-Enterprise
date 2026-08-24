# AVIOPEC AI Architecture

**Status:** Design only — not authorized for implementation  
**Current code:** Command `copilot.js` is **simulated incident** text. AVIOPEC nav includes “AI Assistant” as advisory. Maintenance has AI-ready stubs. Publications explicitly exclude RAG/OCR of OEM manuals.

Access envelope: [AVIOPEC_ACCESS_CONTROL_ARCHITECTURE.md](AVIOPEC_ACCESS_CONTROL_ARCHITECTURE.md) §10. AI must use the same `can_access` result as HTTP GET.

AI is a **product surface with hard safety boundaries**, not an auto-certifying mechanic.

---

## 1. Three levels

### Level 1 — General support AI (24/7)

Helps with:

- login and MFA
- navigation (“where is Inspection?”)
- subscription / billing questions (no card data in prompts)
- common platform troubleshooting

**Data:** public help + the caller’s **non-operational** account metadata (plan name, not findings).

**Isolation:** no tenant operational records.

### Level 2 — Product workflow AI

Helps with:

- explaining **authorized** workflow status
- locating a record the user can already `GET`
- summarizing lists the user can already see
- explaining why an action is disabled (permission, eligibility, workflow)

**Data:** only objects `AviopecAuthz` + tenant scope already permit.

**Prohibition:** must not fetch “similar findings” from other orgs. Must not invent a next status.

### Level 3 — Technical aviation AI (future)

Uses **authorized** technical sources (org library locators the user may read, org-approved notes).

Requirements:

- tenant isolation
- document authorization + revision
- citations to approved source material
- confidence / limitation statements
- no invented AMM/CMM steps
- no fabricated AD/SB numbers
- no silent cross-tenant retrieval
- human verification for safety-critical use

---

## 2. Absolute prohibitions (all levels)

AI **must not**:

- certify maintenance
- sign work
- approve or reject inspections
- issue airworthiness releases
- replace licensed personnel
- fabricate procedures or references
- silently make safety-critical decisions
- secretly rank sponsor content in technical answers
- train foundation models on customer operational data without a contractual opt-in (default: **no**)

UI must say **advisory**. Buttons that mutate findings stay human.

---

## 3. Retrieval and tenancy

```
Prompt
  → policy envelope (level, user, org, entitlements)
  → retriever constrained by the same authorization as HTTP GET
  → model
  → citation filter (drop uncited safety instructions)
  → response + audit (prompt id, sources, not raw secrets)
```

If the user cannot open a publication in Technical Library, Level 3 cannot quote it.

---

## 4. Escalation to humans

| Situation | Route |
|-----------|--------|
| Login lockout, billing dispute | Human support (L1) |
| Permission / eligibility confusion | Human support or tenant admin |
| Disagreement with AI technical text | Licensed personnel; optional quality ticket |
| Suspected unsafe AI output | Safety incident + disable tenant AI flag |
| Legal / authority | Not an AI path |

Support tools must not impersonate the customer to call ops APIs with elevated rights.

---

## 5. Entitlement

| Level | Baseline vs paid |
|-------|------------------|
| L1 | Baseline for internet product (cost control via rate limits) |
| L2 | Add-on or Professional+ |
| L3 | Explicit add-on; requires Technical Library rights + contract |

Usage metering is commercial; **safety filters are not a paid upgrade**.

---

## 6. Build / buy

- **Buy/integrate** foundation models (vendor API) with a gateway.
- **Build** the policy envelope, retriever filters, citation UI, audit.
- **Defer** custom aviation foundation models.
- **Do not** embed OEM manual binaries in the repo or in prompts unless licensed and classified.

---

## 7. Existing UI

Keep Workspace Engine AI rail labeled advisory. Do not connect it to Level 3 until the envelope exists. Simulated Command copilot must remain labeled **SIM**.
