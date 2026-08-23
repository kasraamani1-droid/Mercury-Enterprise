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
    default_timezone: str = "UTC"
    independent_inspection_required: bool = True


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


class OrganizationPatchIn(BaseModel):
    legal_name: str | None = Field(default=None, max_length=200)
    display_name: str | None = Field(default=None, max_length=200)
    organization_type: str | None = None
    country: str | None = Field(default=None, max_length=80)
    status: str | None = None
    default_timezone: str | None = Field(default=None, max_length=64)
    change_reason: str = ""


class FacilityPatchIn(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    airport_code: str | None = Field(default=None, max_length=16)
    city: str | None = Field(default=None, max_length=120)
    country: str | None = Field(default=None, max_length=80)
    timezone: str | None = Field(default=None, max_length=64)
    status: str | None = None
    change_reason: str = ""


class NumberingRuleOut(BaseModel):
    organization_id: str
    entity_type: str
    prefix: str
    pattern: str
    sequence: int
    sequence_length: int
    include_facility: bool
    include_year: bool
    include_type: bool
    separator: str
    type_token_mode: str
    facility_token: str
    active: bool
    preview: str
    updated_at: datetime | None = None


class NumberingRulePatchIn(BaseModel):
    prefix: str | None = Field(default=None, max_length=12)
    sequence_length: int | None = Field(default=None, ge=3, le=12)
    include_facility: bool | None = None
    include_year: bool | None = None
    include_type: bool | None = None
    separator: str | None = Field(default=None, max_length=4)
    type_token_mode: str | None = None
    facility_token: str | None = Field(default=None, max_length=8)
    active: bool | None = None
    change_reason: str = ""


class NumberingPreviewIn(BaseModel):
    prefix: str = "AVP"
    type_token: str = "CL35"
    year: int | None = Field(default=None, ge=2000, le=2100)
    sequence: int | None = Field(default=1284, ge=1)
    sequence_length: int = Field(default=6, ge=3, le=12)
    include_facility: bool = False
    include_year: bool = True
    include_type: bool = True
    separator: str = "-"
    facility_token: str = ""


class NumberingPreviewOut(BaseModel):
    preview: str
    consumes_sequence: bool = False


class InspectionPolicyOut(BaseModel):
    organization_id: str
    policy_code: str
    scope_type: str
    scope_value: str
    independent_inspection_required: bool
    enabled: bool
    notes: str = ""
    updated_by: str = ""
    updated_at: datetime | None = None
    future_scope_types: list[str] = Field(
        default_factory=lambda: [
            "organization",
            "work_type",
            "ata",
            "aircraft",
            "customer",
            "regulatory",
            "task_classification",
        ]
    )


class InspectionPolicyPatchIn(BaseModel):
    independent_inspection_required: bool
    notes: str = ""
    change_reason: str = Field(min_length=3, max_length=2000)
    scope_type: str = "organization"
    scope_value: str = ""


class PersonnelAdminOut(BaseModel):
    username: str
    display_name: str
    employee_number: str
    email: str
    facility_id: str | None
    facility_name: str = ""
    job_title: str
    aviopec_role: str
    status: str
    personnel_status: str
    authorization_status: str
    authorization_expiry: datetime | None = None
    user_id: str = ""
    personnel_id: str | None = None


class PersonnelStatusPatchIn(BaseModel):
    status: str
    change_reason: str = ""


class AuthorizationIn(BaseModel):
    auth_type: str = Field(min_length=2, max_length=40)
    status: str = "active"
    issued_at: datetime | None = None
    expires_at: datetime | None = None
    facility_id: str | None = None
    scope: str = ""
    notes: str = ""


class AuthorizationPatchIn(BaseModel):
    auth_type: str | None = Field(default=None, min_length=2, max_length=40)
    status: str | None = None
    issued_at: datetime | None = None
    expires_at: datetime | None = None
    facility_id: str | None = None
    scope: str | None = None
    notes: str | None = None


class AuthorizationOut(BaseModel):
    id: str
    personnel_id: str
    username: str = ""
    auth_type: str
    status: str
    issued_at: datetime | None
    expires_at: datetime | None
    facility_id: str | None
    scope: str
    notes: str
    granted_by_username: str
    granted_at: datetime | None
    licence_disclaimer: str = (
        "Alpha authorization records are company operational authorizations, "
        "not regulatory licences unless licence data is stored separately."
    )


class RoleCatalogOut(BaseModel):
    role: str
    label: str
    session_role: str
    permissions: list[str]
    groups: dict[str, list[str]]
    editable: bool = False


class FindingTransitionIn(BaseModel):
    current: str
    target: str
    inspection_accepted: bool = False


class FindingTransitionOut(BaseModel):
    from_status: str
    to_status: str
    event_type: str
    allowed_from: list[str] = Field(default_factory=lambda: sorted(FINDING_STATUSES))
