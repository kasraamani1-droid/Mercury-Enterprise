from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import AviopecEvent


class AviopecEventRepository:
    """Insert and list only — no update or delete."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def add(self, event: AviopecEvent) -> AviopecEvent:
        self.db.add(event)
        return event

    def list_for_org(
        self,
        *,
        organization_id: str,
        event_type: str | None = None,
        entity_type: str | None = None,
        entity_id: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[AviopecEvent]:
        stmt = select(AviopecEvent).where(AviopecEvent.organization_id == organization_id)
        if event_type:
            stmt = stmt.where(AviopecEvent.event_type == event_type)
        if entity_type:
            stmt = stmt.where(AviopecEvent.entity_type == entity_type)
        if entity_id:
            stmt = stmt.where(AviopecEvent.entity_id == entity_id)
        stmt = stmt.order_by(AviopecEvent.occurred_at.desc()).limit(max(1, min(limit, 500))).offset(max(0, offset))
        return list(self.db.scalars(stmt).all())
