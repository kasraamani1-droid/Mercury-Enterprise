from datetime import datetime
from pydantic import BaseModel, Field, ConfigDict

class TimelineEventCreate(BaseModel):
    occurred_at: datetime
    event_type: str
    source: str
    description: str
    confidence: float = Field(ge=0, le=100)

class TimelineEventOut(TimelineEventCreate):
    model_config = ConfigDict(from_attributes=True)
    id: str
    incident_id: str

class EvidenceCreate(BaseModel):
    evidence_type: str
    source: str
    title: str
    content: str
    confidence: float = Field(ge=0, le=100)
    provenance: str | None = None

class EvidenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    incident_id: str
    evidence_type: str
    source: str
    title: str
    content: str
    confidence: float
    created_at: datetime
    provenance: str
    created_by: str
    organization_id: str | None = None
    site_id: str | None = None

class IncidentCreate(BaseModel):
    title: str
    status: str = "open"
    severity: str = "medium"
    summary: str = ""

class IncidentOut(IncidentCreate):
    model_config = ConfigDict(from_attributes=True)
    id: str
    created_at: datetime
    updated_at: datetime
    organization_id: str | None = None
    site_id: str | None = None

class IncidentDetail(IncidentOut):
    events: list[TimelineEventOut]
    evidence: list[EvidenceOut]


class IncidentStatusUpdate(BaseModel):
    status: str
    approval_id: str | None = None


class OrganizationOut(BaseModel):
    organization_id: str
    name: str


class SiteOut(BaseModel):
    site_id: str
    organization_id: str
    name: str


class SessionContextUpdate(BaseModel):
    organization_id: str | None = None
    site_id: str | None = None


class AuditEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    occurred_at: datetime
    action: str
    actor: str
    actor_role: str
    organization_id: str
    site_id: str
    target_type: str | None = None
    target_id: str | None = None
    source: str
    outcome: str
    origin: str
    details: str
    previous_hash: str = ""
    event_hash: str = ""


class AuditIntegrityOut(BaseModel):
    valid: bool
    events_checked: int
    failed_event_id: str | None = None
    head_hash: str = ""


class DecisionEvaluateRequest(BaseModel):
    mission_id: str
    track_id: str
    threat_level: str | None = None
    threat_score: float | None = None
    active_alerts: list[dict] | bool | None = None
    operator_constraints: list[str] | None = None
    response_recommendations: list[str] | None = None


class DecisionReviewRequest(BaseModel):
    state: str
    comment: str | None = None
