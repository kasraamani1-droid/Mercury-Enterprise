# AVIOPEC facility model — checkpoint decision

**Date:** 2026-08-24  
**Checkpoint:** Access-control hardening (active workspace + facility-scope resolver)

## Decision: do not migrate or unify tables in this checkpoint

Immediate unification of `org_sites` and `platform_facilities` would require a
risky data migration (backfill, dual-write, cutover, and rollback of every
finding, membership, eligibility, and admin facility row). That is deferred.

Do **not** introduce a third facility table.

| Store | Role |
| --- | --- |
| `org_sites` | **Authoritative** operational facility/site for AVIOPEC. Findings `facility_id`, membership `site_id`, admin facility APIs, personnel eligibility scope. |
| `platform_facilities` | AEOS/platform building register. Optional `site_id` link to `org_sites`. |

## Authoritative resolver (mandatory for authorization)

All authorization and tenant-owned operational writes that accept a facility id
must go through `backend/app/aviopec/facility_scope.py` → `resolve_org_site_id`.

1. If the id is an `org_sites.id` in the active organization, use it.
2. Else if it is a `platform_facilities.id` whose `organization_id` matches and
   `site_id` points at an `org_sites` row in that organization, map to that site.
3. Otherwise return `None`. Foreign-organization and unknown ids fail closed.
   Callers must deny (404/eligibility) rather than treating the original id as
   a second authorization root.

Callers must not treat an unresolved `platform_facilities` id as a second
authorization root. Duplicate models must not create an access-control bypass.

## Safe consolidation path (future)

1. Backfill `platform_facilities.site_id` for every AEOS facility that maps to
   an operational site.
2. Dual-write: new AVIOPEC facilities create `org_sites` first, then an optional
   `platform_facilities` row with `site_id` set.
3. Keep `resolve_org_site_id` as the only public identity adapter until all
   readers store `org_sites.id`.
4. Only then drop unused `platform_facilities` columns or table usage.

This checkpoint does not perform that migration. Existing `org_sites` and
`platform_facilities` rows remain compatible.
