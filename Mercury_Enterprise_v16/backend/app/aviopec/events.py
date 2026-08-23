"""Append-only AVIOPEC event recorder.

Canonical operational store is ``ops_events``. This overlay table remains for
``/api/v1/aviopec/events`` compatibility and dual-writes into ``ops_events``.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from ..audit import record_audit
from ..models import uid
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
        aircraft_id: str | None = None,
        finding_id: str | None = None,
        summary: str = "",
    ) -> AviopecEvent:
        actor_user_id = None
        username = (actor_username or "").strip()
        if username:
            user = self.org.repo.get_user_by_username(username)
            if user is not None:
                actor_user_id = user.id
        payload = dict(metadata or {})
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
        self._dual_write_ops_event(
            organization_id=organization_id,
            facility_id=facility_id or "",
            actor_user_id=actor_user_id or username,
            actor_username=username,
            event_type=event_type,
            entity_type=entity_type,
            entity_id=entity_id,
            aircraft_id=aircraft_id or payload.get("aircraft_id") or (entity_id if entity_type == "aircraft" else None),
            finding_id=finding_id or payload.get("finding_id"),
            metadata=payload,
            source=source,
            summary=summary,
        )
        return event

    def _dual_write_ops_event(
        self,
        *,
        organization_id: str,
        facility_id: str,
        actor_user_id: str,
        actor_username: str,
        event_type: str,
        entity_type: str,
        entity_id: str,
        aircraft_id: str | None,
        finding_id: str | None,
        metadata: dict[str, Any],
        source: str,
        summary: str,
    ) -> None:
        from ..findings.constants import EVENT_LABELS, TIMELINE_CATEGORIES
        from ..findings.models import OperationalEvent

        label = summary or EVENT_LABELS.get(event_type, event_type)
        row = OperationalEvent(
            id=uid(),
            organization_id=organization_id,
            facility_id=facility_id or "",
            actor_user_id=str(actor_user_id or ""),
            actor_username=actor_username,
            event_type=event_type,
            entity_type=entity_type,
            entity_id=entity_id,
            aircraft_id=aircraft_id,
            finding_id=finding_id,
            category=TIMELINE_CATEGORIES.get(event_type, "maintenance"),
            occurred_at=_utcnow(),
            metadata_json=json.dumps(metadata, default=str),
            source=source,
            summary=label[:400],
        )
        self.db.add(row)
