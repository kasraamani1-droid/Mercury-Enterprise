"""AVIOPEC Alpha hardening — eligibility, numbering config, inspection independence.

Adds organization-level independent-inspection policy, configurable finding
numbering fields, and an authorization snapshot on immutable signatures.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20260821_0026"
down_revision = "20260821_0025"
branch_labels = None
depends_on = None


def _has_table(inspector, name: str) -> bool:
    return name in inspector.get_table_names()


def _cols(inspector, table: str) -> set[str]:
    if not _has_table(inspector, table):
        return set()
    return {c["name"] for c in inspector.get_columns(table)}


def _indexes(inspector, table: str) -> set[str]:
    if not _has_table(inspector, table):
        return set()
    return {idx["name"] for idx in inspector.get_indexes(table)}


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    org_cols = _cols(inspector, "organizations")
    if org_cols and "independent_inspection_required" not in org_cols:
        op.add_column(
            "organizations",
            sa.Column(
                "independent_inspection_required",
                sa.String(length=10),
                server_default="true",
                nullable=False,
            ),
        )

    numbering_cols = _cols(inspector, "aviopec_numbering_rules")
    if numbering_cols:
        if "sequence_length" not in numbering_cols:
            op.add_column(
                "aviopec_numbering_rules",
                sa.Column("sequence_length", sa.Integer(), server_default="6", nullable=False),
            )
        if "include_facility" not in numbering_cols:
            op.add_column(
                "aviopec_numbering_rules",
                sa.Column("include_facility", sa.String(length=10), server_default="false", nullable=False),
            )
        if "facility_token" not in numbering_cols:
            op.add_column(
                "aviopec_numbering_rules",
                sa.Column("facility_token", sa.String(length=20), server_default="", nullable=False),
            )

    sig_cols = _cols(inspector, "ops_signatures")
    if sig_cols and "authorization_snapshot" not in sig_cols:
        op.add_column(
            "ops_signatures",
            sa.Column("authorization_snapshot", sa.String(length=400), server_default="", nullable=False),
        )

    if _has_table(inspector, "ops_events"):
        indexes = _indexes(inspector, "ops_events")
        if "ix_ops_events_org_aircraft_time" not in indexes:
            op.create_index(
                "ix_ops_events_org_aircraft_time",
                "ops_events",
                ["organization_id", "aircraft_id", "occurred_at"],
            )
        if "ix_ops_events_org_type_time" not in indexes:
            op.create_index(
                "ix_ops_events_org_type_time",
                "ops_events",
                ["organization_id", "event_type", "occurred_at"],
            )

    if _has_table(inspector, "ops_findings"):
        finding_indexes = _indexes(inspector, "ops_findings")
        if "ix_ops_findings_org_status" not in finding_indexes:
            op.create_index("ix_ops_findings_org_status", "ops_findings", ["organization_id", "status"])
        if "ix_ops_findings_org_aircraft" not in finding_indexes:
            op.create_index("ix_ops_findings_org_aircraft", "ops_findings", ["organization_id", "aircraft_id"])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "authorization_snapshot" in _cols(inspector, "ops_signatures"):
        op.drop_column("ops_signatures", "authorization_snapshot")
    numbering_cols = _cols(inspector, "aviopec_numbering_rules")
    if "facility_token" in numbering_cols:
        op.drop_column("aviopec_numbering_rules", "facility_token")
    if "include_facility" in numbering_cols:
        op.drop_column("aviopec_numbering_rules", "include_facility")
    if "sequence_length" in numbering_cols:
        op.drop_column("aviopec_numbering_rules", "sequence_length")
    if "independent_inspection_required" in _cols(inspector, "organizations"):
        op.drop_column("organizations", "independent_inspection_required")
