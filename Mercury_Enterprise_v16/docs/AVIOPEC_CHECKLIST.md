# AVIOPEC Alpha — Master Implementation Checklist

Product layer on Mercury Enterprise. Status values: TODO | IN_PROGRESS | BLOCKED | DONE.

Architectural decisions (locked):

1. Additive module `backend/app/findings/` — do not rewrite Mercury AEOS.
2. Facility maps to `OrgSite` (airport/site). Hangars remain `platform_facilities`.
3. Operational findings are distinct from deferred defects (`finding` workspace) and job cards.
4. Timeline is projected from immutable `ops_events` (not a duplicate timeline table).
5. AVIOPEC roles overlay session RBAC via `aviopec_profiles`; authorization is server-side.
6. Workspace object type `opsFinding` avoids colliding with deferred-defect `finding`.
7. AI is advisory only and never signs, inspects, closes, or invents references.

| ID | Phase | Description | Deps | DB | API | UI | Tests | Status |
|----|-------|-------------|------|----|-----|----|-------|--------|
| AVP-000 | 0 | Repository audit, gap analysis, decisions | — | — | — | — | — | DONE |
| AVP-010 | 0 | Tenant overlay `/api/v1/aviopec` + permissions + `aviopec_events` | AVP-000 | org_users, aviopec_events | /aviopec/* | — | test_aviopec_foundation | DONE |
| AVP-101 | 1 | Tenant/org/site additive fields + numbering | AVP-000 | organizations, org_sites, numbering | existing org APIs | — | schema | DONE |
| AVP-102 | 1 | Aircraft ops fields + CL35 status catalog | AVP-101 | aircraft, aircraft_statuses | fleet (additive) | — | seed | DONE |
| AVP-201 | 2 | Permissions + AVIOPEC role profiles | AVP-101 | aviopec_profiles | /ops/me | nav | authz | DONE |
| AVP-301 | 3 | Aircraft seed C-GAVP / Challenger 3500 | AVP-102 | fleet | — | aircraft list | seed | DONE |
| AVP-401 | 4 | Finding entity, numbering, transitions | AVP-201 | findings, finding_transitions | /findings | Findings | create/assign | DONE |
| AVP-501 | 5 | Work items + maintenance actions | AVP-401 | work_items, maintenance_actions | /work-items | My Work | actions | DONE |
| AVP-601 | 6 | Technical references + attachments | AVP-501 | ops_references, ops_attachments | nested | finding | refs | DONE |
| AVP-701 | 7 | Technician sign-off (immutable) | AVP-601 | ops_signatures | /work-items/{id}/sign | confirm | immutability | DONE |
| AVP-801 | 8 | Inspection accept/reject/rework cycles | AVP-701 | inspection_cycles | /inspections | Quality | reject/accept | DONE |
| AVP-901 | 9 | Closure + technical records | AVP-801 | technical_records | /technical-records | Records | close rules | DONE |
| AVP-1001 | 10 | ops_events + aircraft timeline | AVP-401 | ops_events | /ops/events, timeline | Timeline | events | DONE |
| AVP-1101 | 11 | Role dashboards + filters | AVP-801 | — | /ops/dashboard | dashboards | dashboard | DONE |
| AVP-1201 | 12 | Advisory AI assist (no LLM, no certification) | AVP-401 | — | /ops/ai/assist | AI panel | safety copy | DONE |
| AVP-1401 | 14 | Automated alpha acceptance + isolation tests | AVP-901 | — | — | — | test_aviopec_alpha | DONE |
| AVP-1501 | 15 | Demo seed (YUL, C-GAVP, Graphical WX) | AVP-301 | seed | — | demo login | seed | DONE |
| AVP-1601 | 16 | Documentation | all | — | — | — | — | DONE |
| AVP-1701 | 17 | Alpha hardening: tenant matrix, unified workflow/events, eligibility, numbering, timeline | AVP-1401 | 0026 | nested GETs | — | test_aviopec_hardening | DONE |

Do not mark a row DONE in this file unless implemented and covered by automated tests or seed verification.
