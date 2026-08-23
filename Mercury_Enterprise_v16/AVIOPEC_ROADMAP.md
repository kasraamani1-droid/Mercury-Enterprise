# AVIOPEC roadmap

Alpha is the finding / snag maintenance and quality workflow on Mercury Enterprise. Later modules must remain additive.

## Alpha (this release)

Organization → facility → users → aircraft → finding → assignment → work → maintenance action → references → technician sign-off (personnel eligibility) → inspection (independent by default) → reject/rework (append-only cycles) → accept → closure → technical record snapshot → aircraft timeline (`ops_events`) → audit → tenant isolation.

AI is an advisory interface only (no LLM certification, no invented references).

## Next (highest value after administration / record control)

1. Production object storage for attachment bytes
2. Technical-record PDF export
3. Org-customizable permission maps in UI (currently read-only catalog)
4. Scoped inspection policies beyond organization
5. Finding/ATA product search and richer timeline grouping

## Later product modules (do not start in Alpha)

AVIOPEC Engineering, Planning, Inventory, Workforce, Compliance, Fleet analytics, full LMS, procurement, billing.

Do not let those delay the maintenance workflow.

## Safety

Software never:

- releases an aircraft by itself
- signs or inspects as a licensed person
- certifies airworthiness
- invents AMM/FTP/AD numbers
