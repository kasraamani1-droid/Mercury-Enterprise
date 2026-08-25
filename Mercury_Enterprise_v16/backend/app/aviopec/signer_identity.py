"""Bind certifying request payloads to the authenticated session.

Administrative authority is not certifying authority. Callers may repeat
their own personnel id on routes that still accept employee_id; they may
not name another person.
"""

from __future__ import annotations

from typing import Any, ClassVar

from pydantic import BaseModel, model_validator

CLIENT_SIGNER_IDENTITY_FIELDS = frozenset(
    {
        "employee_id",
        "signer_id",
        "signer_username",
        "personnel_id",
        "person_id",
        "technician_id",
        "inspector_id",
        "approved_by",
        "on_behalf_of",
        "actor_username",
        "technician_employee_id",
        "inspector_employee_id",
        "aca_employee_id",
        "independent_inspector_employee_id",
        "performed_by",
        "performed_by_employee_id",
        "username",
        "operator",
        "user_id",
    }
)
CERTIFICATION_IDENTITY_DETAIL = (
    "Certification identity must come from the authenticated session"
)
CERTIFICATION_IDENTITY_MISMATCH = "Certification identity must match the authenticated signer"


def reject_client_signer_identity(data: Any, *, allow: frozenset[str] | None = None) -> Any:
    """Fail closed when a certifying payload tries to name another person."""
    if not isinstance(data, dict):
        return data
    allowed = {str(item).strip().lower() for item in (allow or frozenset())}
    hits = [
        key
        for key in data
        if str(key).strip().lower() in CLIENT_SIGNER_IDENTITY_FIELDS
        and str(key).strip().lower() not in allowed
    ]
    if hits:
        raise ValueError(CERTIFICATION_IDENTITY_DETAIL)
    return data


class SessionBoundCertificationRequest(BaseModel):
    """Pydantic base that rejects client-supplied signer identity overlays."""

    _allow_signer_identity_fields: ClassVar[frozenset[str]] = frozenset()

    @model_validator(mode="before")
    @classmethod
    def _reject_client_signer_identity(cls, data: Any) -> Any:
        return reject_client_signer_identity(data, allow=cls._allow_signer_identity_fields)
