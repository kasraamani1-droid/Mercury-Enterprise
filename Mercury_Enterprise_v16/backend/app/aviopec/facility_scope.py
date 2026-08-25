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
    """Return the canonical ``org_sites.id`` for this organization, or None.

    Foreign-organization and unknown ids fail closed (None). Callers must not
    treat an unresolved ``platform_facilities`` id as a second authorization root.
    """
    target = str(facility_id or "").strip()
    org_id = str(organization_id or "").strip()
    if not target:
        return None
    site = db.get(OrgSite, target)
    if site is not None:
        if org_id and site.organization_id != org_id:
            return None
        return site.id
    facility = db.get(PlatformFacility, target)
    if facility is None:
        return None
    if org_id and facility.organization_id != org_id:
        return None
    mapped = str(facility.site_id or "").strip()
    if not mapped:
        return None
    linked = db.get(OrgSite, mapped)
    if linked is None or (org_id and linked.organization_id != org_id):
        return None
    return linked.id
