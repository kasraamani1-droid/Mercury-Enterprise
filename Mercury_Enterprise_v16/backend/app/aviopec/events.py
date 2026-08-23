"""Append-only AVIOPEC event recorder. Dual-writes Mercury audit_events."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from ..audit import record_audit
from ..org.service import OrganizationService
from .models import AviopecEvent
from .repository import AviopecEventRepository


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class AviopecEventRecorder:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = AviopecEventRepository(db)
        self.org = OrganizationService(db)

    def record(
        self,
        *,
        organization_id: str,
        event_type: str,
        entity_type: str,
        entity_id: str,
        actor_username: str = "",
        actor_role: str = "",
        facility_id: str | None = None,
        metadata: dict[str, Any] | None = None,
        source: str = "api",
        site_id: str = "",
    ) -> AviopecEvent:
        actor_user_id = None
        username = (actor_username or "").strip()
        if username:
            user = self.org.repo.get_user_by_username(username)
            if user is not None:
                actor_user_id = user.id
        payload = metadata or {}
        event = AviopecEvent(
            organization_id=organization_id,
            facility_id=facility_id,
            actor_user_id=actor_user_id,
            actor_username=username,
            event_type=event_type,
            entity_type=entity_type,
            entity_id=entity_id,
            occurred_at=_utcnow(),
            metadata_json=json.dumps(payload, default=str),
            source=source,
        )
        self.repo.add(event)
        record_audit(
            self.db,
            action=f"aviopec.{event_type.lower()}",
            actor=username or "system",
            actor_role=actor_role,
            organization_id=organization_id,
            site_id=site_id or facility_id or "",
            target_type=entity_type[:40],
            target_id=entity_id[:120],
            source=source,
            outcome="success",
            origin="operator" if username else "system",
            details=json.dumps(payload, default=str)[:2000],
        )
        return event
