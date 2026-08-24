"""Best-effort domain Event Framework → Enterprise Event Fabric dual-write.

Selected dotted bus events (see BUS_TO_CATALOG) are mirrored into the durable
enterprise event store. Failures are logged and never break the domain mutation.
"""

from __future__ import annotations

import logging
import os
from typing import Any

from .catalog import BUS_TO_CATALOG

logger = logging.getLogger("mercury.event_fabric.dual_write")


def _dual_write_enabled() -> bool:
    raw = (os.getenv("MERCURY_EVENT_FABRIC_DUAL_WRITE") or "1").strip().lower()
    return raw not in {"0", "false", "no", "off"}


def maybe_dual_write_to_fabric(
    *,
    bus_event_type: str,
    payload: dict[str, Any],
    organization_id: str,
    source: str = "mercury",
) -> None:
    """Ingest a mapped bus event into Event Fabric when org + catalog mapping exist."""
    if not _dual_write_enabled():
        return
    if not organization_id or bus_event_type not in BUS_TO_CATALOG:
        return
    from ..database import SessionLocal, is_sqlite_url

    # SQLite holds a RESERVED lock for the open domain transaction. Opening a
    # second SessionLocal here waits until busy_timeout, then fails — and the
    # caller is still waiting, so Create/Assign appear to hang. PostgreSQL MVCC
    # does not have this nested-session writer stall. Skip on SQLite only.
    if is_sqlite_url():
        logger.debug(
            "skip event fabric dual-write on sqlite bus_event_type=%s org=%s",
            bus_event_type,
            organization_id,
        )
        return
    try:
        from .service import EventFabricService

        db = SessionLocal()
        try:
            EventFabricService(db).ingest_bus_event(
                organization_id=organization_id,
                bus_event_type=bus_event_type,
                payload=payload,
                source=source,
            )
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()
    except Exception:
        logger.exception(
            "event fabric dual-write failed bus_event_type=%s org=%s",
            bus_event_type,
            organization_id,
        )
