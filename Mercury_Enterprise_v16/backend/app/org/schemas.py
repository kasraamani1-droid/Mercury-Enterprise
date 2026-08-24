from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class CompanyCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    code: str = Field(min_length=2, max_length=40)


class CompanyOut(BaseModel):
    id: str
    name: str
    code: str
    status: str
    created_at: datetime | None = None


class OrganizationCreate(BaseModel):
    company_id: str
    organization_id: str = Field(min_length=2, max_length=80)
    name: str = Field(min_length=2, max_length=200)
    code: str = Field(min_length=2, max_length=40)
    legal_name: str = ""
    display_name: str = ""
    organization_type: str = "other"
    country: str = ""


class OrganizationOut(BaseModel):
    organization_id: str
    company_id: str
    name: str
    code: str
    status: str
    legal_name: str = ""
    display_name: str = ""
    organization_type: str = "other"
    country: str = ""


class SiteCreate(BaseModel):
    organization_id: str
    site_id: str = Field(min_length=2, max_length=80)
    name: str = Field(min_length=2, max_length=200)
    code: str = Field(min_length=2, max_length=40)
    timezone: str = "UTC"
    airport_code: str = ""
    city: str = ""
    country: str = ""


class SiteOut(BaseModel):
    site_id: str
    organization_id: str
    name: str
    code: str
    status: str
    timezone: str = "UTC"
    airport_code: str = ""
    city: str = ""
    country: str = ""


class DepartmentCreate(BaseModel):
    organization_id: str
    name: str = Field(min_length=2, max_length=200)
    code: str = Field(min_length=2, max_length=40)
    site_id: str | None = None


class DepartmentOut(BaseModel):
    id: str
    organization_id: str
    site_id: str | None
    name: str
    code: str
    status: str


class TeamCreate(BaseModel):
    organization_id: str
    department_id: str
    name: str = Field(min_length=2, max_length=200)
    code: str = Field(min_length=2, max_length=40)


class TeamOut(BaseModel):
    id: str
    organization_id: str
    department_id: str
    name: str
    code: str
    status: str


class UserCreate(BaseModel):
    username: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=12, max_length=200)
    display_name: str = ""
    email: str = ""
    oidc_issuer: str = ""
    oidc_subject: str = ""
    first_name: str = ""
    last_name: str = ""
    employee_number: str = ""
    job_title: str = ""
    primary_facility_id: str | None = None


class UserOut(BaseModel):
    id: str
    username: str
    display_name: str
    email: str
    status: str
    oidc_issuer: str = ""
    oidc_subject: str = ""
    oidc_bound: bool = False
    first_name: str = ""
    last_name: str = ""
    employee_number: str = ""
    job_title: str = ""
    primary_facility_id: str | None = None


class OidcBind(BaseModel):
    oidc_issuer: str = Field(min_length=8, max_length=400)
    oidc_subject: str = Field(min_length=1, max_length=255)


class MembershipCreate(BaseModel):
    username: str
    organization_id: str
    role: str = "Viewer"
    site_id: str | None = None
    department_id: str | None = None
    team_id: str | None = None
    notes: str = ""
    membership_type: str = "COMPANY_EMPLOYEE"
    workspace_kind: str = "ORGANIZATION"
    status: str = "ACTIVE"
    effective_at: datetime | None = None
    expires_at: datetime | None = None


class MembershipOut(BaseModel):
    id: str
    username: str
    organization_id: str
    role: str
    site_id: str | None = None
    department_id: str | None = None
    team_id: str | None = None
    status: str
    membership_type: str = "COMPANY_EMPLOYEE"
    workspace_kind: str = "ORGANIZATION"
    effective_at: datetime | None = None
    expires_at: datetime | None = None
    invited_by: str | None = None
    approved_by: str | None = None
