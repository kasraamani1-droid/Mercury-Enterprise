from __future__ import annotations

from fastapi import HTTPException

from .constants import FINDING_TRANSITIONS, WORK_ITEM_TRANSITIONS


def assert_finding_transition(current: str, target: str, *, via: str = "workflow") -> None:
    allowed = FINDING_TRANSITIONS.get(current, frozenset())
    if target == current:
        return
    if target not in allowed:
        raise HTTPException(
            status_code=409,
            detail=f"Illegal finding transition {current} → {target} ({via})",
        )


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
    if current != "AWAITING_INSPECTION":
        # Rework resubmit already moved to AWAITING_INSPECTION.
        if accepted and current in {"AWAITING_INSPECTION"}:
            return "CLOSED"
        if not accepted and current in {"AWAITING_INSPECTION"}:
            return "REJECTED"
        raise HTTPException(status_code=409, detail="Finding is not awaiting inspection")
    return "CLOSED" if accepted else "REJECTED"
