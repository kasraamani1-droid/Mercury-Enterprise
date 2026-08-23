"""Append-only AVIOPEC domain events."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ..database import Base
from ..models import uid

EVENT_ORGANIZATION_CREATED = "ORGANIZATION_CREATED"
EVENT_FACILITY_CREATED = "FACILITY_CREATED"
EVENT_AIRCRAFT_CREATED = "AIRCRAFT_CREATED"
EVENT_AIRCRAFT_UPDATED = "AIRCRAFT_UPDATED"
EVENT_USER_CREATED = "USER_CREATED"
EVENT_USER_MEMBERSHIP_GRANTED = "USER_MEMBERSHIP_GRANTED"
EVENT_FINDING_CREATED = "FINDING_CREATED"
EVENT_FINDING_ASSIGNED = "FINDING_ASSIGNED"
EVENT_FINDING_STATUS_CHANGED = "FINDING_STATUS_CHANGED"


class AviopecEvent(Base):
    """Immutable domain event. No update/delete API."""

    __tablename__ = "aviopec_events"

    id: Mapped[str] = mapped_column(String(80), primary_key=True, default=uid)
    organization_id: Mapped[str] = mapped_column(String(80), index=True)
    facility_id: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    actor_user_id: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    actor_username: Mapped[str] = mapped_column(String(120), default="")
    event_type: Mapped[str] = mapped_column(String(80), index=True)
    entity_type: Mapped[str] = mapped_column(String(80), index=True)
    entity_id: Mapped[str] = mapped_column(String(80), index=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    metadata_json: Mapped[str] = mapped_column(Text, default="{}")
    source: Mapped[str] = mapped_column(String(40), default="api")

    __table_args__ = (
        Index("ix_aviopec_events_org_occurred", "organization_id", "occurred_at"),
        Index("ix_aviopec_events_org_entity", "organization_id", "entity_type", "entity_id"),
        Index("ix_aviopec_events_org_type", "organization_id", "event_type"),
    )
