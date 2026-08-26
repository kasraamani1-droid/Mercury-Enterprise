"""Add pin_hash for digital-stamp PIN credentials.

Existing stamp_code values may still hold legacy plaintext PINs. Application
code hashes them after successful verification and clears stamp_code. This
migration only adds the hash column; it does not copy or log PIN material.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20260825_0031"
down_revision = "20260825_0030"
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
    cols = _cols(inspector, "digital_stamp_profiles")
    if not cols:
        return
    if "pin_hash" not in cols:
        op.add_column(
            "digital_stamp_profiles",
            sa.Column("pin_hash", sa.Text(), server_default="", nullable=False),
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    cols = _cols(inspector, "digital_stamp_profiles")
    if "pin_hash" in cols:
        op.drop_column("digital_stamp_profiles", "pin_hash")
