# AVIOPEC roadmap

Alpha is the finding / snag maintenance and quality workflow on Mercury Enterprise. Later modules must remain additive.

## Alpha (this release)

Organization → facility → users → aircraft → finding → assignment → work → maintenance action → references → technician sign-off → inspection → reject/rework → accept → closure → technical record → aircraft timeline → audit → tenant isolation.

AI is an advisory interface only (no LLM certification, no invented references).

## Next

- Configurable numbering rules in Administration UI
- Cloud object storage for attachments (metadata already exists)
- Regulatory-quality PDF of technical records
- MFA / SSO already architected in Mercury; enforce for aviation customers
- Org-customizable permission maps (templates exist)
- Recurring-defect analytics from structured ATA / action fields
- Optional LLM behind the same `/ops/ai/assist` contract with citation enforcement

## Later product modules (do not start in Alpha)

AVIOPEC Engineering, Planning, Inventory, Workforce, Compliance, Fleet analytics, full LMS, procurement, billing.

Do not let those delay the maintenance workflow.

## Safety

Software never:

- releases an aircraft by itself
- signs or inspects as a licensed person
- certifies airworthiness
- invents AMM/FTP/AD numbers
