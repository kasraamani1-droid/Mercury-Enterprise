"""Official AVIOPEC Alpha finding lifecycle.

Callers must persist the returned status and record FINDING_STATUS_CHANGED.
Arbitrary status writes are forbidden.
"""

from __future__ import annotations

from dataclasses import dataclass

OPEN = "OPEN"
ASSIGNED = "ASSIGNED"
IN_WORK = "IN_WORK"
AWAITING_INSPECTION = "AWAITING_INSPECTION"
REJECTED = "REJECTED"
REWORK = "REWORK"
CLOSED = "CLOSED"
CANCELLED = "CANCELLED"

FINDING_STATUSES: frozenset[str] = frozenset(
    {OPEN, ASSIGNED, IN_WORK, AWAITING_INSPECTION, REJECTED, REWORK, CLOSED, CANCELLED}
)

TERMINAL_STATUSES: frozenset[str] = frozenset({CLOSED, CANCELLED})

# Explicit edges only. CLOSED from AWAITING_INSPECTION requires inspection_accepted.
ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    OPEN: frozenset({ASSIGNED, CANCELLED}),
    ASSIGNED: frozenset({IN_WORK, OPEN, CANCELLED}),
    IN_WORK: frozenset({AWAITING_INSPECTION, CANCELLED}),
    AWAITING_INSPECTION: frozenset({REJECTED, CLOSED}),
    REJECTED: frozenset({REWORK, CANCELLED}),
    REWORK: frozenset({AWAITING_INSPECTION, CANCELLED}),
    CLOSED: frozenset(),
    CANCELLED: frozenset(),
}

EVENT_FINDING_STATUS_CHANGED = "FINDING_STATUS_CHANGED"
EVENT_FINDING_ASSIGNED = "FINDING_ASSIGNED"
EVENT_FINDING_CLOSED = "FINDING_CLOSED"
EVENT_FINDING_CANCELLED = "FINDING_CANCELLED"
EVENT_REWORK_STARTED = "REWORK_STARTED"
EVENT_REWORK_COMPLETED = "REWORK_COMPLETED"


class IllegalFindingTransition(ValueError):
    """Raised when a finding status change is not an allowed edge."""


@dataclass(frozen=True, slots=True)
class FindingTransition:
    from_status: str
    to_status: str
    event_type: str
    inspection_accepted: bool


def normalize_finding_status(value: str | None) -> str:
    raw = (value or "").strip().upper().replace(" ", "_").replace("-", "_")
    aliases = {
        "INWORK": IN_WORK,
        "IN_PROGRESS": IN_WORK,
        "AWAITINGINSPECTION": AWAITING_INSPECTION,
        "CANCELED": CANCELLED,
    }
    return aliases.get(raw, raw)


def transition_finding_status(
    current: str,
    target: str,
    *,
    inspection_accepted: bool = False,
) -> FindingTransition:
    """Return the legal transition, or raise IllegalFindingTransition.

    AWAITING_INSPECTION → CLOSED is allowed only after inspection acceptance.
    """
    from_status = normalize_finding_status(current)
    to_status = normalize_finding_status(target)
    if from_status not in FINDING_STATUSES:
        raise IllegalFindingTransition(f"Unknown finding status: {current}")
    if to_status not in FINDING_STATUSES:
        raise IllegalFindingTransition(f"Unknown finding status: {target}")
    allowed = ALLOWED_TRANSITIONS.get(from_status, frozenset())
    if to_status not in allowed:
        raise IllegalFindingTransition(f"Illegal finding transition {from_status} → {to_status}")
    if to_status == CLOSED:
        if from_status != AWAITING_INSPECTION or not inspection_accepted:
            raise IllegalFindingTransition(
                "AWAITING_INSPECTION → CLOSED requires inspection acceptance"
            )
    event_type = EVENT_FINDING_STATUS_CHANGED
    if to_status == ASSIGNED and from_status == OPEN:
        event_type = EVENT_FINDING_ASSIGNED
    elif to_status == REWORK:
        event_type = EVENT_REWORK_STARTED
    elif from_status == REWORK and to_status == AWAITING_INSPECTION:
        event_type = EVENT_REWORK_COMPLETED
    elif to_status == CLOSED:
        event_type = EVENT_FINDING_CLOSED
    elif to_status == CANCELLED:
        event_type = EVENT_FINDING_CANCELLED
    return FindingTransition(
        from_status=from_status,
        to_status=to_status,
        event_type=event_type,
        inspection_accepted=inspection_accepted,
    )
