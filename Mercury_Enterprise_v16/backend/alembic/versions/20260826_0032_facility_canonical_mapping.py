"""Checkpoint 7 — canonical facility mapping constraints.

``org_sites`` remains the AVIOPEC authorization facility identity.
``platform_facilities.site_id`` is the optional compatibility link into
``org_sites``. This migration:

- does not delete or merge facility/site rows
- does not invent mappings for unmapped platform facilities
- adds a unique partial index so one org cannot map two platform facilities
  to the same org_site (deterministic resolution)
- clears orphaned or ambiguous site_id values (sets site_id NULL) rather
  than deleting facility rows

Unmapped platform facilities continue to fail closed for AVIOPEC authz.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20260826_0032"
down_revision = "20260825_0031"
branch_labels = None
depends_on = None

INDEX_NAME = "uq_plat_fac_org_site_mapped"


def _has_table(inspector, name: str) -> bool:
    return name in inspector.get_table_names()


def _index_names(inspector, table: str) -> set[str]:
    if not _has_table(inspector, table):
        return set()
    return {ix["name"] for ix in inspector.get_indexes(table) if ix.get("name")}


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not _has_table(inspector, "platform_facilities"):
        return

    if _has_table(inspector, "org_sites"):
        # Clear site_id that does not resolve to a same-organization org_sites row.
        bind.execute(
            sa.text(
                """
                UPDATE platform_facilities
                   SET site_id = NULL
                 WHERE site_id IS NOT NULL
                   AND CAST(site_id AS VARCHAR) != ''
                   AND NOT EXISTS (
                        SELECT 1 FROM org_sites s
                         WHERE s.id = platform_facilities.site_id
                           AND s.organization_id = platform_facilities.organization_id
                   )
                """
            )
        )

        # Ambiguous duplicates: keep one mapped row per (org, site_id), clear others.
        rows = bind.execute(
            sa.text(
                """
                SELECT id, organization_id, site_id, created_at
                  FROM platform_facilities
                 WHERE site_id IS NOT NULL AND CAST(site_id AS VARCHAR) != ''
                 ORDER BY organization_id, site_id, created_at ASC, id ASC
                """
            )
        ).fetchall()
        seen: set[tuple[str, str]] = set()
        clear_ids: list[str] = []
        for row in rows:
            key = (str(row[1]), str(row[2]))
            if key in seen:
                clear_ids.append(str(row[0]))
            else:
                seen.add(key)
        for facility_id in clear_ids:
            bind.execute(
                sa.text("UPDATE platform_facilities SET site_id = NULL WHERE id = :id"),
                {"id": facility_id},
            )

    inspector = sa.inspect(bind)
    if INDEX_NAME not in _index_names(inspector, "platform_facilities"):
        dialect = bind.dialect.name
        if dialect == "sqlite":
            op.execute(
                sa.text(
                    f"""
                    CREATE UNIQUE INDEX IF NOT EXISTS {INDEX_NAME}
                        ON platform_facilities (organization_id, site_id)
                     WHERE site_id IS NOT NULL AND site_id != ''
                    """
                )
            )
        else:
            op.create_index(
                INDEX_NAME,
                "platform_facilities",
                ["organization_id", "site_id"],
                unique=True,
                postgresql_where=sa.text("site_id IS NOT NULL AND site_id != ''"),
            )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not _has_table(inspector, "platform_facilities"):
        return
    if INDEX_NAME in _index_names(inspector, "platform_facilities"):
        op.drop_index(INDEX_NAME, table_name="platform_facilities")
