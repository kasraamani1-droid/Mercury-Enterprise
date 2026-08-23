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


def _truthy(value: object) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or "").lower() in {"1", "true", "yes", "on"}


def _separator(value: str | None) -> str:
    sep = (value or "-").strip()
    if sep not in {"-", "/", ".", "_"}:
        return "-"
    return sep


def clamp_sequence_length(value: object) -> int:
    try:
        width = int(value or 6)
    except (TypeError, ValueError):
        width = 6
    return max(3, min(12, width))


class NumberingService:
    """Organization-aware finding numbers.

    Default Alpha format: ``{prefix}-{type}-{year}-{seq:0Nd}`` e.g. ``AVP-CL35-2026-001284``.
    The type token comes from the aircraft model code (not a hardcoded CL35).
    Changing a rule never renumbers existing findings and never rewinds the sequence.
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
            include_year="true",
            include_type="true",
            separator="-",
            type_token_mode="model",
            active="true",
            facility_token="",
            created_at=_utcnow(),
            updated_at=_utcnow(),
        )
        self.repo.add(rule)
        self.repo.flush()
        return rule

    def compose_pattern(self, rule: AviopecNumberingRule) -> str:
        width = clamp_sequence_length(getattr(rule, "sequence_length", 6))
        sep = _separator(getattr(rule, "separator", None))
        parts = ["{prefix}"]
        if _truthy(getattr(rule, "include_facility", False)):
            parts.append("{facility}")
        if _truthy(getattr(rule, "include_type", True)):
            parts.append("{type}")
        if _truthy(getattr(rule, "include_year", True)):
            parts.append("{year}")
        parts.append("{seq:" + f"0{width}d" + "}")
        return sep.join(parts)

    def format_finding_number(
        self,
        rule: AviopecNumberingRule,
        *,
        type_code: str,
        year: int,
        sequence: int,
        facility_token: str = "",
    ) -> str:
        width = clamp_sequence_length(getattr(rule, "sequence_length", 6))
        code = _alnum_token(type_code, fallback="GEN")
        prefix = _alnum_token(rule.prefix, fallback="AVP", max_len=12)
        seq_text = f"{int(sequence):0{width}d}"
        fac = _alnum_token(facility_token or getattr(rule, "facility_token", "") or "", fallback="", max_len=8)
        include_facility = _truthy(getattr(rule, "include_facility", False))
        include_year = _truthy(getattr(rule, "include_year", True))
        include_type = _truthy(getattr(rule, "include_type", True))
        type_mode = (getattr(rule, "type_token_mode", None) or "model").strip().lower()
        if type_mode in {"none", "off", "disabled"}:
            include_type = False
        sep = _separator(getattr(rule, "separator", None))
        parts = [prefix]
        if include_facility and fac:
            parts.append(fac)
        if include_type:
            parts.append(code)
        if include_year:
            parts.append(str(year))
        parts.append(seq_text)
        composed = sep.join(parts)
        pattern = (rule.pattern or "").strip()
        if pattern and "{prefix}" in pattern:
            values = {
                "prefix": prefix,
                "type": code,
                "year": year,
                "seq": sequence,
                "facility": fac,
            }
            try:
                number = pattern.format(**values)
                if "{seq:" not in pattern and "{seq}" in pattern:
                    number = pattern.format(prefix=prefix, type=code, year=year, seq=seq_text, facility=fac)
                return number
            except (KeyError, ValueError):
                return composed
        return composed

    def preview(
        self,
        rule: AviopecNumberingRule,
        *,
        type_code: str = "CL35",
        year: int | None = None,
        sequence: int | None = None,
        facility_token: str = "",
    ) -> str:
        """Illustrative number. Does not increment the stored sequence."""
        sample_seq = int(sequence) if sequence is not None else 1284
        sample_year = int(year) if year is not None else _utcnow().year
        return self.format_finding_number(
            rule,
            type_code=type_code or "CL35",
            year=sample_year,
            sequence=sample_seq,
            facility_token=facility_token,
        )

    def next_finding_number(
        self,
        organization_id: str,
        *,
        type_code: str = "GEN",
        prefix: str | None = None,
        facility_token: str = "",
    ) -> str:
        rule = self.ensure_rule(organization_id, prefix=prefix or "AVP")
        if not _truthy(getattr(rule, "active", "true")):
            raise HTTPException(status_code=409, detail="Finding numbering rule is inactive")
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

    def apply_admin_update(
        self,
        rule: AviopecNumberingRule,
        *,
        prefix: str | None = None,
        sequence_length: int | None = None,
        include_facility: bool | None = None,
        include_year: bool | None = None,
        include_type: bool | None = None,
        separator: str | None = None,
        type_token_mode: str | None = None,
        facility_token: str | None = None,
        active: bool | None = None,
    ) -> AviopecNumberingRule:
        if prefix is not None:
            cleaned = _alnum_token(prefix, fallback="", max_len=12)
            if not cleaned:
                raise HTTPException(status_code=400, detail="Numbering prefix must be alphanumeric")
            rule.prefix = cleaned
        if sequence_length is not None:
            rule.sequence_length = clamp_sequence_length(sequence_length)
        if include_facility is not None:
            rule.include_facility = "true" if include_facility else "false"
        if include_year is not None:
            rule.include_year = "true" if include_year else "false"
        if include_type is not None:
            rule.include_type = "true" if include_type else "false"
        if separator is not None:
            rule.separator = _separator(separator)
        if type_token_mode is not None:
            mode = type_token_mode.strip().lower()
            if mode not in {"model", "none"}:
                raise HTTPException(status_code=400, detail="type_token_mode must be model or none")
            rule.type_token_mode = mode
            if mode == "none":
                rule.include_type = "false"
        if facility_token is not None:
            rule.facility_token = _alnum_token(facility_token, fallback="", max_len=8)
        if active is not None:
            rule.active = "true" if active else "false"
        rule.pattern = self.compose_pattern(rule)
        next_preview = self.format_finding_number(
            rule,
            type_code="GEN",
            year=_utcnow().year,
            sequence=int(rule.sequence or 0) + 1,
            facility_token=rule.facility_token or "",
        )
        existing = self.repo.get_finding_by_number(rule.organization_id, next_preview)
        if existing is not None:
            raise HTTPException(
                status_code=409,
                detail="This numbering configuration would duplicate an existing finding number",
            )
        rule.updated_at = _utcnow()
        return rule
