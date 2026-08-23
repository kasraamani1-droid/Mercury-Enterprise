from __future__ import annotations

from fastapi import HTTPException

from ..aviopec.workflow import ALLOWED_TRANSITIONS, IllegalFindingTransition, transition_finding_status
from .constants import WORK_ITEM_TRANSITIONS


def assert_finding_transition(current: str, target: str, *, via: str = "workflow") -> None:
    """Validate against the canonical AVIOPEC finding state machine."""
    if target == current:
        return
    try:
        transition_finding_status(current, target)
    except IllegalFindingTransition as exc:
        raise HTTPException(
            status_code=409,
            detail=f"Illegal finding transition {current} → {target} ({via})",
        ) from exc


def assert_work_transition(current: str, target: str, *, via: str = "workflow") -> None:
    allowed = WORK_ITEM_TRANSITIONS.get(current, frozenset())
    if target == current:
        return
    if target not in allowed:
        raise HTTPException(
            status_code=409,
            detail=f"Illegal work-item transition {current} → {target} ({via})",
        )


def apply_inspection_finding_status(current: str, accepted: bool) -> str:
    """Inspection service is the only path out of AWAITING_INSPECTION."""
    target = "CLOSED" if accepted else "REJECTED"
    try:
        result = transition_finding_status(current, target, inspection_accepted=accepted)
    except IllegalFindingTransition as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return result.to_status


# Re-export so callers can inspect the official matrix.
FINDING_TRANSITIONS = ALLOWED_TRANSITIONS
