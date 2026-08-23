"""AVIOPEC administration and controlled records.

Adds organization timezone, numbering configuration, inspection policy table,
personnel authorization metadata, finding reopen history, technical-record
revisions, and record amendments.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20260822_0027"
down_revision = "20260821_0026"
branch_labels = None
depends_on = None


def _has_table(inspector, name: str) -> bool:
    return name in inspector.get_table_names()


def _cols(inspector, table: str) -> set[str]:
    if not _has_table(inspector, table):
        return set()
    return {c["name"] for c in inspector.get_columns(table)}


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    org_cols = _cols(inspector, "organizations")
    if org_cols and "default_timezone" not in org_cols:
        op.add_column(
            "organizations",
            sa.Column("default_timezone", sa.String(length=64), server_default="UTC", nullable=False),
        )

    numbering_cols = _cols(inspector, "aviopec_numbering_rules")
    if numbering_cols:
        if "include_year" not in numbering_cols:
            op.add_column(
                "aviopec_numbering_rules",
                sa.Column("include_year", sa.String(length=10), server_default="true", nullable=False),
            )
        if "include_type" not in numbering_cols:
            op.add_column(
                "aviopec_numbering_rules",
                sa.Column("include_type", sa.String(length=10), server_default="true", nullable=False),
            )
        if "separator" not in numbering_cols:
            op.add_column(
                "aviopec_numbering_rules",
                sa.Column("separator", sa.String(length=4), server_default="-", nullable=False),
            )
        if "type_token_mode" not in numbering_cols:
            op.add_column(
                "aviopec_numbering_rules",
                sa.Column("type_token_mode", sa.String(length=20), server_default="model", nullable=False),
            )
        if "active" not in numbering_cols:
            op.add_column(
                "aviopec_numbering_rules",
                sa.Column("active", sa.String(length=10), server_default="true", nullable=False),
            )

    finding_cols = _cols(inspector, "ops_findings")
    if finding_cols:
        if "original_closed_at" not in finding_cols:
            op.add_column("ops_findings", sa.Column("original_closed_at", sa.DateTime(), nullable=True))
        if "original_closed_by" not in finding_cols:
            op.add_column(
                "ops_findings",
                sa.Column("original_closed_by", sa.String(length=120), server_default="", nullable=False),
            )
        if "original_closure_statement" not in finding_cols:
            op.add_column(
                "ops_findings",
                sa.Column("original_closure_statement", sa.Text(), server_default="", nullable=False),
            )
        if "reopen_count" not in finding_cols:
            op.add_column("ops_findings", sa.Column("reopen_count", sa.Integer(), server_default="0", nullable=False))
        if "reopen_reason" not in finding_cols:
            op.add_column("ops_findings", sa.Column("reopen_reason", sa.Text(), server_default="", nullable=False))
        if "reopened_at" not in finding_cols:
            op.add_column("ops_findings", sa.Column("reopened_at", sa.DateTime(), nullable=True))
        if "reopened_by" not in finding_cols:
            op.add_column(
                "ops_findings",
                sa.Column("reopened_by", sa.String(length=120), server_default="", nullable=False),
            )

    auth_cols = _cols(inspector, "personnel_authorizations")
    if auth_cols:
        if "notes" not in auth_cols:
            op.add_column("personnel_authorizations", sa.Column("notes", sa.Text(), server_default="", nullable=False))
        if "granted_by_username" not in auth_cols:
            op.add_column(
                "personnel_authorizations",
                sa.Column("granted_by_username", sa.String(length=120), server_default="", nullable=False),
            )
        if "facility_id" not in auth_cols:
            op.add_column("personnel_authorizations", sa.Column("facility_id", sa.String(length=80), nullable=True))

    if not _has_table(inspector, "aviopec_inspection_policies"):
        op.create_table(
            "aviopec_inspection_policies",
            sa.Column("id", sa.String(length=80), primary_key=True),
            sa.Column("organization_id", sa.String(length=80), nullable=False),
            sa.Column("policy_code", sa.String(length=80), nullable=False, server_default="independent_inspection"),
            sa.Column("scope_type", sa.String(length=40), nullable=False, server_default="organization"),
            sa.Column("scope_value", sa.String(length=80), nullable=False, server_default=""),
            sa.Column("enabled", sa.String(length=10), nullable=False, server_default="true"),
            sa.Column("notes", sa.Text(), nullable=False, server_default=""),
            sa.Column("updated_by", sa.String(length=120), nullable=False, server_default=""),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
            sa.UniqueConstraint(
                "organization_id",
                "policy_code",
                "scope_type",
                "scope_value",
                name="uq_aviopec_inspection_policy_scope",
            ),
        )
        op.create_index("ix_aviopec_inspection_policies_organization_id", "aviopec_inspection_policies", ["organization_id"])
        op.create_index("ix_aviopec_inspection_policies_policy_code", "aviopec_inspection_policies", ["policy_code"])

    inspector = sa.inspect(bind)
    if not _has_table(inspector, "ops_technical_record_revisions"):
        op.create_table(
            "ops_technical_record_revisions",
            sa.Column("id", sa.String(length=80), primary_key=True),
            sa.Column("organization_id", sa.String(length=80), nullable=False),
            sa.Column("finding_id", sa.String(length=80), nullable=False),
            sa.Column("technical_record_id", sa.String(length=80), nullable=False),
            sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("record_number", sa.String(length=80), nullable=False, server_default=""),
            sa.Column("snapshot_json", sa.Text(), nullable=False, server_default="{}"),
            sa.Column("closed_by", sa.String(length=120), nullable=False, server_default=""),
            sa.Column("closed_at", sa.DateTime(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.UniqueConstraint("finding_id", "revision", name="uq_ops_tech_record_finding_rev"),
        )
        op.create_index("ix_ops_technical_record_revisions_organization_id", "ops_technical_record_revisions", ["organization_id"])
        op.create_index("ix_ops_technical_record_revisions_finding_id", "ops_technical_record_revisions", ["finding_id"])
        op.create_index("ix_ops_technical_record_revisions_technical_record_id", "ops_technical_record_revisions", ["technical_record_id"])
        op.create_index("ix_ops_tech_rev_org_finding", "ops_technical_record_revisions", ["organization_id", "finding_id"])

    inspector = sa.inspect(bind)
    if not _has_table(inspector, "ops_record_amendments"):
        op.create_table(
            "ops_record_amendments",
            sa.Column("id", sa.String(length=80), primary_key=True),
            sa.Column("organization_id", sa.String(length=80), nullable=False),
            sa.Column("technical_record_id", sa.String(length=80), nullable=False),
            sa.Column("finding_id", sa.String(length=80), nullable=False),
            sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("field_path", sa.String(length=200), nullable=False, server_default="notes"),
            sa.Column("original_value", sa.Text(), nullable=False, server_default=""),
            sa.Column("amended_value", sa.Text(), nullable=False, server_default=""),
            sa.Column("reason", sa.Text(), nullable=False, server_default=""),
            sa.Column("actor_username", sa.String(length=120), nullable=False, server_default=""),
            sa.Column("actor_user_id", sa.String(length=80), nullable=False, server_default=""),
            sa.Column("occurred_at", sa.DateTime(), nullable=True),
        )
        op.create_index("ix_ops_record_amendments_organization_id", "ops_record_amendments", ["organization_id"])
        op.create_index("ix_ops_record_amendments_technical_record_id", "ops_record_amendments", ["technical_record_id"])
        op.create_index("ix_ops_record_amendments_finding_id", "ops_record_amendments", ["finding_id"])
        op.create_index("ix_ops_amendments_record", "ops_record_amendments", ["technical_record_id", "occurred_at"])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if _has_table(inspector, "ops_record_amendments"):
        op.drop_table("ops_record_amendments")
    inspector = sa.inspect(bind)
    if _has_table(inspector, "ops_technical_record_revisions"):
        op.drop_table("ops_technical_record_revisions")
    inspector = sa.inspect(bind)
    if _has_table(inspector, "aviopec_inspection_policies"):
        op.drop_table("aviopec_inspection_policies")
    auth_cols = _cols(inspector, "personnel_authorizations")
    if "facility_id" in auth_cols:
        op.drop_column("personnel_authorizations", "facility_id")
    if "granted_by_username" in _cols(sa.inspect(bind), "personnel_authorizations"):
        op.drop_column("personnel_authorizations", "granted_by_username")
    if "notes" in _cols(sa.inspect(bind), "personnel_authorizations"):
        op.drop_column("personnel_authorizations", "notes")
    finding_cols = _cols(sa.inspect(bind), "ops_findings")
    for col in (
        "reopened_by",
        "reopened_at",
        "reopen_reason",
        "reopen_count",
        "original_closure_statement",
        "original_closed_by",
        "original_closed_at",
    ):
        if col in finding_cols:
            op.drop_column("ops_findings", col)
            finding_cols = _cols(sa.inspect(bind), "ops_findings")
    numbering_cols = _cols(sa.inspect(bind), "aviopec_numbering_rules")
    for col in ("active", "type_token_mode", "separator", "include_type", "include_year"):
        if col in numbering_cols:
            op.drop_column("aviopec_numbering_rules", col)
            numbering_cols = _cols(sa.inspect(bind), "aviopec_numbering_rules")
    if "default_timezone" in _cols(sa.inspect(bind), "organizations"):
        op.drop_column("organizations", "default_timezone")
