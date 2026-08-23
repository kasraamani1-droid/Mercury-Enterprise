from __future__ import annotations

from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy.orm import Session

from .models import AviopecNumberingRule
from .repository import FindingsRepository


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class NumberingService:
    def __init__(self, db: Session) -> None:
        self.repo = FindingsRepository(db)

    def ensure_rule(self, organization_id: str, *, prefix: str = "AVP", entity_type: str = "finding") -> AviopecNumberingRule:
        rule = self.repo.get_numbering(organization_id, entity_type)
        if rule is not None:
            return rule
        rule = AviopecNumberingRule(
            id=f"num-{organization_id[:24]}-{entity_type}"[:80],
            organization_id=organization_id,
            entity_type=entity_type,
            prefix=prefix,
            pattern="{prefix}-{type}-{year}-{seq:06d}",
            sequence=0,
            created_at=_utcnow(),
            updated_at=_utcnow(),
        )
        self.repo.add(rule)
        self.repo.flush()
        return rule

    def next_finding_number(self, organization_id: str, *, type_code: str = "GEN", prefix: str | None = None) -> str:
        rule = self.ensure_rule(organization_id, prefix=prefix or "AVP")
        rule.sequence = int(rule.sequence or 0) + 1
        rule.updated_at = _utcnow()
        year = _utcnow().year
        code = "".join(ch for ch in (type_code or "GEN").upper() if ch.isalnum())[:8] or "GEN"
        try:
            number = rule.pattern.format(
                prefix=rule.prefix,
                type=code,
                year=year,
                seq=rule.sequence,
            )
        except (KeyError, ValueError):
            number = f"{rule.prefix}-{code}-{year}-{rule.sequence:06d}"
        existing = self.repo.get_finding_by_number(organization_id, number)
        if existing is not None:
            raise HTTPException(status_code=409, detail="Finding number collision")
        return number

    def next_record_number(self, organization_id: str, finding_number: str) -> str:
        return f"TR-{finding_number}"
