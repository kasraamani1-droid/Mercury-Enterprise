from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from ..audit import record_audit
from ..models import uid
from .constants import EVENT_LABELS, TIMELINE_CATEGORIES
from .models import OperationalEvent
from .repository import FindingsRepository


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def dumps(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    return json.dumps(value, default=str, separators=(",", ":"))


class EventRecorder:
    """Writes immutable ops_events (canonical AVIOPEC store) + Mercury audit.

    Application code never updates or deletes rows. Overlay tenant events
    dual-write into this table via AviopecEventRecorder.
    """

    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = FindingsRepository(db)

    def _actor_user_id(self, username: str) -> str:
        if not username:
            return ""
        from ..org.repository import OrgRepository

        user = OrgRepository(self.db).get_user_by_username(username)
        return user.id if user is not None else username

    def emit(
        self,
        *,
        session: dict[str, Any],
        event_type: str,
        entity_type: str,
        entity_id: str,
        summary: str,
        aircraft_id: str | None = None,
        finding_id: str | None = None,
        before: Any = None,
        after: Any = None,
        metadata: dict[str, Any] | None = None,
        source: str = "api",
    ) -> OperationalEvent:
        if not (entity_id or "").strip():
            raise ValueError("ops_events.entity_id is required")
        org_id = str(session.get("organization_id") or "")
        facility_id = str(session.get("site_id") or "")
        username = str(session.get("operator") or "")
        payload = dict(metadata or {})
        if finding_id and "finding_id" not in payload:
            payload["finding_id"] = finding_id
        if aircraft_id and "aircraft_id" not in payload:
            payload["aircraft_id"] = aircraft_id
        event = OperationalEvent(
            id=uid(),
            organization_id=org_id,
            facility_id=facility_id,
            actor_user_id=self._actor_user_id(username),
            actor_username=username,
            event_type=event_type,
            entity_type=entity_type,
            entity_id=entity_id,
            aircraft_id=aircraft_id,
            finding_id=finding_id,
            category=TIMELINE_CATEGORIES.get(event_type, "maintenance"),
            occurred_at=_utcnow(),
            before_state=dumps(before),
            after_state=dumps(after),
            metadata_json=dumps(payload),
            source=source,
            summary=(summary or EVENT_LABELS.get(event_type, event_type))[:400],
        )
        self.repo.add(event)
        record_audit(
            self.db,
            action=f"aviopec.{event_type.lower()}",
            actor=username,
            actor_role=str(session.get("role") or ""),
            organization_id=org_id,
            site_id=facility_id,
            target_type=entity_type,
            target_id=entity_id,
            source=source,
            outcome="success",
            origin="operator",
            details=summary[:500],
        )
        try:
            from ..platform.event_framework import event_framework

            event_framework.publish_sync(
                event_type=f"aviopec.{event_type.lower()}",
                payload={
                    "entity_type": entity_type,
                    "entity_id": entity_id,
                    "finding_id": finding_id,
                    "aircraft_id": aircraft_id,
                    "summary": summary,
                },
                organization_id=org_id,
                actor=username,
                source="aviopec",
            )
        except Exception:
            pass
        return event
