"""AVIOPEC foundation — org_users profile fields and append-only domain events.

Column extensions for organizations/org_sites/aircraft live in 20260821_0024.
This revision adds login-identity profile fields and aviopec_events.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20260821_0025"
down_revision = "20260821_0024"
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

    user_cols = _cols(inspector, "org_users")
    if user_cols:
        if "first_name" not in user_cols:
            op.add_column("org_users", sa.Column("first_name", sa.String(length=120), server_default="", nullable=False))
        if "last_name" not in user_cols:
            op.add_column("org_users", sa.Column("last_name", sa.String(length=120), server_default="", nullable=False))
        if "employee_number" not in user_cols:
            op.add_column("org_users", sa.Column("employee_number", sa.String(length=80), server_default="", nullable=False))
        if "job_title" not in user_cols:
            op.add_column("org_users", sa.Column("job_title", sa.String(length=200), server_default="", nullable=False))
        if "primary_facility_id" not in user_cols:
            op.add_column("org_users", sa.Column("primary_facility_id", sa.String(length=80), nullable=True))
        indexes = _indexes(inspector, "org_users")
        if "ix_org_users_primary_facility_id" not in indexes:
            op.create_index("ix_org_users_primary_facility_id", "org_users", ["primary_facility_id"])

    org_indexes = _indexes(inspector, "organizations")
    if _has_table(inspector, "organizations") and "ix_organizations_organization_type" not in org_indexes:
        op.create_index("ix_organizations_organization_type", "organizations", ["organization_type"])

    site_indexes = _indexes(inspector, "org_sites")
    if _has_table(inspector, "org_sites") and "ix_org_sites_airport_code" not in site_indexes:
        op.create_index("ix_org_sites_airport_code", "org_sites", ["airport_code"])

    if not _has_table(inspector, "aviopec_events"):
        op.create_table(
            "aviopec_events",
            sa.Column("id", sa.String(length=80), primary_key=True),
            sa.Column("organization_id", sa.String(length=80), nullable=False),
            sa.Column("facility_id", sa.String(length=80), nullable=True),
            sa.Column("actor_user_id", sa.String(length=80), nullable=True),
            sa.Column("actor_username", sa.String(length=120), nullable=False, server_default=""),
            sa.Column("event_type", sa.String(length=80), nullable=False),
            sa.Column("entity_type", sa.String(length=80), nullable=False),
            sa.Column("entity_id", sa.String(length=80), nullable=False),
            sa.Column("occurred_at", sa.DateTime(), nullable=False),
            sa.Column("metadata_json", sa.Text(), nullable=False, server_default="{}"),
            sa.Column("source", sa.String(length=40), nullable=False, server_default="api"),
        )
        op.create_index("ix_aviopec_events_organization_id", "aviopec_events", ["organization_id"])
        op.create_index("ix_aviopec_events_facility_id", "aviopec_events", ["facility_id"])
        op.create_index("ix_aviopec_events_actor_user_id", "aviopec_events", ["actor_user_id"])
        op.create_index("ix_aviopec_events_event_type", "aviopec_events", ["event_type"])
        op.create_index("ix_aviopec_events_entity_type", "aviopec_events", ["entity_type"])
        op.create_index("ix_aviopec_events_entity_id", "aviopec_events", ["entity_id"])
        op.create_index("ix_aviopec_events_occurred_at", "aviopec_events", ["occurred_at"])
        op.create_index("ix_aviopec_events_org_occurred", "aviopec_events", ["organization_id", "occurred_at"])
        op.create_index(
            "ix_aviopec_events_org_entity", "aviopec_events", ["organization_id", "entity_type", "entity_id"]
        )
        op.create_index("ix_aviopec_events_org_type", "aviopec_events", ["organization_id", "event_type"])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if _has_table(inspector, "aviopec_events"):
        op.drop_table("aviopec_events")
    if _has_table(inspector, "org_users"):
        indexes = _indexes(inspector, "org_users")
        if "ix_org_users_primary_facility_id" in indexes:
            op.drop_index("ix_org_users_primary_facility_id", table_name="org_users")
        cols = _cols(inspector, "org_users")
        for name in ("primary_facility_id", "job_title", "employee_number", "last_name", "first_name"):
            if name in cols:
                op.drop_column("org_users", name)
    if _has_table(inspector, "organizations"):
        indexes = _indexes(inspector, "organizations")
        if "ix_organizations_organization_type" in indexes:
            op.drop_index("ix_organizations_organization_type", table_name="organizations")
    if _has_table(inspector, "org_sites"):
        indexes = _indexes(inspector, "org_sites")
        if "ix_org_sites_airport_code" in indexes:
            op.drop_index("ix_org_sites_airport_code", table_name="org_sites")
