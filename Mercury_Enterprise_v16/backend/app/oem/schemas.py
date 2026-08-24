from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

ORM = ConfigDict(from_attributes=True)


class OemProductOut(BaseModel):
    kind: str = "other"
    name: str
    group: str = ""


class ManufacturerOut(BaseModel):
    model_config = ORM

    id: str
    code: str
    slug: str
    name: str
    category: str
    country_code: str
    country: str = ""
    supported_domain: str = ""
    portal_status: str
    capabilities_json: str
    ai_metadata_json: str
    description: str = ""
    integration_status: str = "CATALOG_ONLY"
    website_url: str = ""
    fleet_manufacturer_id: str | None = None
    products: list[OemProductOut] = Field(default_factory=list)
    classifications: list[str] = Field(default_factory=list)
    manufacturer_type: str = ""
    product_focus: str = ""
    status: str
    created_at: datetime
    updated_at: datetime | None = None


class OemRelatedAircraftOut(BaseModel):
    id: str
    registration: str
    model: str
    manufacturer: str
    status_code: str
    serial_number: str = ""


class OemRelatedFindingOut(BaseModel):
    id: str
    finding_number: str
    title: str
    status: str
    aircraft_id: str
    registration: str = ""
    ata_chapter: str = ""
    priority: str = ""


class OemWorkItemOut(BaseModel):
    id: str
    title: str
    status: str
    finding_id: str
    finding_number: str = ""
    aircraft_id: str = ""


class OemWorkOrderOut(BaseModel):
    id: str
    wo_number: str
    title: str
    status: str
    aircraft_id: str
    registration: str = ""


class OemReferenceOut(BaseModel):
    id: str
    source: str
    category: str
    title: str
    document_number: str = ""
    revision: str = ""
    publication_id: str | None = None
    finding_id: str | None = None
    aircraft_id: str | None = None


class OemReferencesOut(BaseModel):
    publications: list[OemReferenceOut] = Field(default_factory=list)
    operational_citations: list[OemReferenceOut] = Field(default_factory=list)


class LinkReferenceIn(BaseModel):
    publication_id: str = Field(min_length=2, max_length=80)


class SupportResourceOut(BaseModel):
    model_config = ORM

    id: str
    organization_id: str
    oem_code: str
    support_type: str
    contact_label: str
    account_ref: str
    notes: str
    internal_url: str
    status: str
    created_by: str
    created_at: datetime


class SupportResourceCreate(BaseModel):
    support_type: str = Field(default="internal", max_length=80)
    contact_label: str = Field(default="", max_length=200)
    account_ref: str = Field(default="", max_length=120)
    notes: str = Field(default="", max_length=4000)
    internal_url: str = Field(default="", max_length=500)
    status: str = Field(default="active", max_length=40)
