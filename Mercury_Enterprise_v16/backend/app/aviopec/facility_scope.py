"""Transitional facility identity adapter.

Canonical operational facility/site for AVIOPEC is ``org_sites``.
``platform_facilities`` is the AEOS/platform building register and may
optionally reference ``org_sites`` via ``site_id``.

This checkpoint does not unify the tables. Callers that receive a
facility id should resolve it to an ``org_sites.id`` when possible.
Full consolidation remains future work.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from ..org.models import OrgSite
from ..platform.models import PlatformFacility


def resolve_org_site_id(db: Session, organization_id: str, facility_id: str | None) -> str | None:
    target = str(facility_id or "").strip()
    org_id = str(organization_id or "").strip()
    if not target:
        return None
    site = db.get(OrgSite, target)
    if site is not None and (not org_id or site.organization_id == org_id):
        return site.id
    facility = db.get(PlatformFacility, target)
    if facility is None:
        return target
    if org_id and facility.organization_id != org_id:
        return target
    mapped = str(facility.site_id or "").strip()
    if not mapped:
        return target
    linked = db.get(OrgSite, mapped)
    if linked is None:
        return mapped
    if org_id and linked.organization_id != org_id:
        return target
    return linked.id
