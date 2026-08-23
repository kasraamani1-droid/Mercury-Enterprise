from __future__ import annotations

from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy.orm import Session

from .models import AviopecNumberingRule
from .repository import FindingsRepository


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _alnum_token(value: str | None, *, fallback: str, max_len: int = 8) -> str:
    token = "".join(ch for ch in (value or "").upper() if ch.isalnum())[:max_len]
    return token or fallback


class NumberingService:
    """Organization-aware finding numbers.

    Default Alpha format: ``{prefix}-{type}-{year}-{seq:0Nd}`` e.g. ``AVP-CL35-2026-001284``.
    The type token comes from the aircraft model code (not a hardcoded CL35).
    Organizations can later set prefix, sequence length, and an optional facility token.
    """

    def __init__(self, db: Session) -> None:
        self.repo = FindingsRepository(db)

    def ensure_rule(self, organization_id: str, *, prefix: str = "AVP", entity_type: str = "finding") -> AviopecNumberingRule:
        rule = self.repo.get_numbering(organization_id, entity_type, for_update=True)
        if rule is not None:
            return rule
        rule = AviopecNumberingRule(
            id=f"num-{organization_id[:24]}-{entity_type}"[:80],
            organization_id=organization_id,
            entity_type=entity_type,
            prefix=prefix,
            pattern="{prefix}-{type}-{year}-{seq:06d}",
            sequence=0,
            sequence_length=6,
            include_facility="false",
            facility_token="",
            created_at=_utcnow(),
            updated_at=_utcnow(),
        )
        self.repo.add(rule)
        self.repo.flush()
        return rule

    def format_finding_number(
        self,
        rule: AviopecNumberingRule,
        *,
        type_code: str,
        year: int,
        sequence: int,
        facility_token: str = "",
    ) -> str:
        width = int(rule.sequence_length or 6)
        if width < 3:
            width = 3
        if width > 12:
            width = 12
        code = _alnum_token(type_code, fallback="GEN")
        prefix = _alnum_token(rule.prefix, fallback="AVP", max_len=12)
        seq_text = f"{int(sequence):0{width}d}"
        include_facility = str(getattr(rule, "include_facility", "") or "").lower() in {
            "1",
            "true",
            "yes",
            "on",
        }
        fac = _alnum_token(facility_token or getattr(rule, "facility_token", "") or "", fallback="", max_len=8)
        values = {
            "prefix": prefix,
            "type": code,
            "year": year,
            "seq": sequence,
            "facility": fac,
        }
        try:
            number = rule.pattern.format(**values)
            if "{seq:" not in (rule.pattern or "") and "{seq}" in (rule.pattern or ""):
                number = rule.pattern.format(prefix=prefix, type=code, year=year, seq=seq_text, facility=fac)
        except (KeyError, ValueError):
            number = f"{prefix}-{code}-{year}-{seq_text}"
        if include_facility and fac and fac not in number.split("-"):
            number = f"{prefix}-{fac}-{code}-{year}-{seq_text}"
        return number

    def next_finding_number(
        self,
        organization_id: str,
        *,
        type_code: str = "GEN",
        prefix: str | None = None,
        facility_token: str = "",
    ) -> str:
        rule = self.ensure_rule(organization_id, prefix=prefix or "AVP")
        year = _utcnow().year
        for _ in range(32):
            rule.sequence = int(rule.sequence or 0) + 1
            rule.updated_at = _utcnow()
            number = self.format_finding_number(
                rule,
                type_code=type_code,
                year=year,
                sequence=int(rule.sequence),
                facility_token=facility_token,
            )
            existing = self.repo.get_finding_by_number(organization_id, number)
            if existing is None:
                self.repo.flush()
                return number
        raise HTTPException(status_code=409, detail="Finding number collision")

    def next_record_number(self, organization_id: str, finding_number: str) -> str:
        return f"TR-{finding_number}"
