from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from .workflow import FINDING_STATUSES

ORGANIZATION_TYPES = (
    "oem",
    "mro",
    "amo",
    "airline",
    "business_aviation",
    "charter",
    "maintenance_provider",
    "other",
)


class OrganizationCreateIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    code: str = Field(min_length=2, max_length=40)
    organization_id: str | None = Field(default=None, max_length=80)
    company_id: str | None = None
    legal_name: str = ""
    display_name: str = ""
    organization_type: str = "other"
    country: str = ""


class OrganizationOut(BaseModel):
    organization_id: str
    company_id: str
    name: str
    code: str
    legal_name: str = ""
    display_name: str = ""
    organization_type: str = "other"
    country: str = ""
    status: str


class FacilityCreateIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    code: str = Field(min_length=2, max_length=40)
    organization_id: str | None = None
    facility_id: str | None = Field(default=None, max_length=80)
    airport_code: str = ""
    city: str = ""
    country: str = ""
    timezone: str = "UTC"


class FacilityOut(BaseModel):
    facility_id: str
    organization_id: str
    name: str
    code: str
    airport_code: str = ""
    city: str = ""
    country: str = ""
    timezone: str = "UTC"
    status: str


class UserCreateIn(BaseModel):
    username: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=12, max_length=200)
    email: str = ""
    first_name: str = ""
    last_name: str = ""
    display_name: str = ""
    employee_number: str = ""
    job_title: str = ""
    primary_facility_id: str | None = None
    membership_role: str = "Viewer"
    organization_id: str | None = None


class UserOut(BaseModel):
    id: str
    username: str
    organization_id: str
    membership_role: str
    first_name: str = ""
    last_name: str = ""
    display_name: str = ""
    email: str = ""
    employee_number: str = ""
    job_title: str = ""
    primary_facility_id: str | None = None
    status: str


class AircraftCreateIn(BaseModel):
    model_id: str
    serial_number: str = Field(min_length=1, max_length=120)
    manufacturer_serial: str = ""
    registration_mark: str | None = Field(default=None, max_length=40)
    registration_country: str = ""
    facility_id: str | None = None
    home_base_site_id: str | None = None
    current_location: str = ""
    total_time: float = Field(default=0, ge=0)
    total_cycles: int = Field(default=0, ge=0)
    status_code: str = "active"
    fleet_id: str | None = None
    operator_id: str | None = None
    notes: str = ""
    organization_id: str | None = None
    year_built: int | None = Field(default=None, ge=1900, le=2100)


class AircraftPatchIn(BaseModel):
    current_location: str | None = None
    total_time: float | None = Field(default=None, ge=0)
    total_cycles: int | None = Field(default=None, ge=0)
    status_code: str | None = None
    facility_id: str | None = None
    notes: str | None = None


class AircraftOut(BaseModel):
    id: str
    organization_id: str
    facility_id: str | None = None
    model_id: str
    serial_number: str
    manufacturer_serial: str = ""
    current_registration: str | None = None
    current_location: str = ""
    total_time: float = 0
    total_cycles: int = 0
    status_code: str
    status: str
    notes: str = ""


class EventOut(BaseModel):
    id: str
    organization_id: str
    facility_id: str | None
    actor_user_id: str | None
    actor_username: str
    event_type: str
    entity_type: str
    entity_id: str
    occurred_at: datetime
    metadata: dict = Field(default_factory=dict)
    source: str


class PermissionsOut(BaseModel):
    role: str
    organization_id: str
    permissions: list[str]


class FindingTransitionIn(BaseModel):
    current: str
    target: str
    inspection_accepted: bool = False


class FindingTransitionOut(BaseModel):
    from_status: str
    to_status: str
    event_type: str
    allowed_from: list[str] = Field(default_factory=lambda: sorted(FINDING_STATUSES))
