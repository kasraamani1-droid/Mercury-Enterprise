"""OEM / manufacturer portal — global catalog plus tenant-scoped support directory."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ..database import Base
from ..models import uid


def _utcnow() -> datetime:
    return datetime.utcnow()


class OemManufacturer(Base):
    """Canonical manufacturer catalog for the AVIOPEC OEM workspace.

    Global reference metadata (not tenant-scoped). Operational relationships
    (aircraft, findings, publications, support) are queried per session org.
    """

    __tablename__ = "oem_manufacturers"

    id: Mapped[str] = mapped_column(String(80), primary_key=True, default=uid)
    code: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200))
    # Primary stored bucket only. Catalog filters use manufacturer classifications, not this column renamed.
    category: Mapped[str] = mapped_column(String(40), default="airframe")  # airframe|rotorcraft|engine|avionics|systems
    country_code: Mapped[str] = mapped_column(String(8), default="")
    portal_status: Mapped[str] = mapped_column(String(40), default="catalog", index=True)
    capabilities_json: Mapped[str] = mapped_column(Text, default="[]")
    ai_metadata_json: Mapped[str] = mapped_column(Text, default="{}")
    description: Mapped[str] = mapped_column(Text, default="")
    integration_status: Mapped[str] = mapped_column(String(40), default="CATALOG_ONLY", index=True)
    website_url: Mapped[str] = mapped_column(String(500), default="")
    fleet_manufacturer_id: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    products_json: Mapped[str] = mapped_column(Text, default="[]")
    status: Mapped[str] = mapped_column(String(40), default="active", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class OemSupportResource(Base):
    """Organization-managed internal support directory row (not scraped OEM contacts)."""

    __tablename__ = "oem_support_resources"

    id: Mapped[str] = mapped_column(String(80), primary_key=True, default=uid)
    organization_id: Mapped[str] = mapped_column(String(80), index=True)
    oem_code: Mapped[str] = mapped_column(String(40), index=True)
    support_type: Mapped[str] = mapped_column(String(80), default="internal")
    contact_label: Mapped[str] = mapped_column(String(200), default="")
    account_ref: Mapped[str] = mapped_column(String(120), default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    internal_url: Mapped[str] = mapped_column(String(500), default="")
    status: Mapped[str] = mapped_column(String(40), default="active", index=True)
    created_by: Mapped[str] = mapped_column(String(120), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)

    __table_args__ = (Index("ix_oem_support_org_code", "organization_id", "oem_code"),)
