"""AVIOPEC OEM manufacturer workspace.

Adds catalog metadata on oem_manufacturers and a tenant-scoped support directory.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20260823_0028"
down_revision = "20260822_0027"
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
    return {ix["name"] for ix in inspector.get_indexes(table) if ix.get("name")}


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    oem_cols = _cols(inspector, "oem_manufacturers")
    if oem_cols:
        if "description" not in oem_cols:
            op.add_column(
                "oem_manufacturers",
                sa.Column("description", sa.Text(), server_default="", nullable=False),
            )
        if "integration_status" not in oem_cols:
            op.add_column(
                "oem_manufacturers",
                sa.Column("integration_status", sa.String(length=40), server_default="CATALOG_ONLY", nullable=False),
            )
        if "website_url" not in oem_cols:
            op.add_column(
                "oem_manufacturers",
                sa.Column("website_url", sa.String(length=500), server_default="", nullable=False),
            )
        if "fleet_manufacturer_id" not in oem_cols:
            op.add_column(
                "oem_manufacturers",
                sa.Column("fleet_manufacturer_id", sa.String(length=80), nullable=True),
            )
        if "products_json" not in oem_cols:
            op.add_column(
                "oem_manufacturers",
                sa.Column("products_json", sa.Text(), server_default="[]", nullable=False),
            )
        inspector = sa.inspect(bind)
        oem_indexes = _indexes(inspector, "oem_manufacturers")
        if "ix_oem_manufacturers_integration_status" not in oem_indexes:
            op.create_index(
                "ix_oem_manufacturers_integration_status",
                "oem_manufacturers",
                ["integration_status"],
            )
        if "ix_oem_manufacturers_fleet_manufacturer_id" not in oem_indexes:
            op.create_index(
                "ix_oem_manufacturers_fleet_manufacturer_id",
                "oem_manufacturers",
                ["fleet_manufacturer_id"],
            )

    if not _has_table(inspector, "oem_support_resources"):
        op.create_table(
            "oem_support_resources",
            sa.Column("id", sa.String(length=80), primary_key=True),
            sa.Column("organization_id", sa.String(length=80), nullable=False),
            sa.Column("oem_code", sa.String(length=40), nullable=False),
            sa.Column("support_type", sa.String(length=80), nullable=False, server_default="internal"),
            sa.Column("contact_label", sa.String(length=200), nullable=False, server_default=""),
            sa.Column("account_ref", sa.String(length=120), nullable=False, server_default=""),
            sa.Column("notes", sa.Text(), nullable=False, server_default=""),
            sa.Column("internal_url", sa.String(length=500), nullable=False, server_default=""),
            sa.Column("status", sa.String(length=40), nullable=False, server_default="active"),
            sa.Column("created_by", sa.String(length=120), nullable=False, server_default=""),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
        )
        op.create_index("ix_oem_support_resources_organization_id", "oem_support_resources", ["organization_id"])
        op.create_index("ix_oem_support_resources_oem_code", "oem_support_resources", ["oem_code"])
        op.create_index("ix_oem_support_org_code", "oem_support_resources", ["organization_id", "oem_code"])
        op.create_index("ix_oem_support_resources_status", "oem_support_resources", ["status"])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if _has_table(inspector, "oem_support_resources"):
        op.drop_table("oem_support_resources")
    inspector = sa.inspect(bind)
    oem_indexes = _indexes(inspector, "oem_manufacturers")
    for index_name in (
        "ix_oem_manufacturers_fleet_manufacturer_id",
        "ix_oem_manufacturers_integration_status",
    ):
        if index_name in oem_indexes:
            op.drop_index(index_name, table_name="oem_manufacturers")
    inspector = sa.inspect(bind)
    oem_cols = _cols(inspector, "oem_manufacturers")
    for name in ("products_json", "fleet_manufacturer_id", "website_url", "integration_status", "description"):
        if name in oem_cols:
            op.drop_column("oem_manufacturers", name)
