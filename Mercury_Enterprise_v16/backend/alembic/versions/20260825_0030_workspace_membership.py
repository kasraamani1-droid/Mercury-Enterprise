"""AVIOPEC workspace membership columns.

Adds membership type, workspace kind, effective/expiry dates, and
invited/approved metadata. Existing rows keep their current status
(typically lowercase 'active'); application code treats ACTIVE/active
as operational when dates allow.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20260825_0030"
down_revision = "20260824_0029"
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
    cols = _cols(inspector, "memberships")
    if not cols:
        return
    if "membership_type" not in cols:
        op.add_column(
            "memberships",
            sa.Column("membership_type", sa.String(length=40), server_default="COMPANY_EMPLOYEE", nullable=False),
        )
    if "workspace_kind" not in cols:
        op.add_column(
            "memberships",
            sa.Column("workspace_kind", sa.String(length=40), server_default="ORGANIZATION", nullable=False),
        )
    if "effective_at" not in cols:
        op.add_column("memberships", sa.Column("effective_at", sa.DateTime(), nullable=True))
    if "expires_at" not in cols:
        op.add_column("memberships", sa.Column("expires_at", sa.DateTime(), nullable=True))
    if "invited_by" not in cols:
        op.add_column("memberships", sa.Column("invited_by", sa.String(length=80), nullable=True))
    if "approved_by" not in cols:
        op.add_column("memberships", sa.Column("approved_by", sa.String(length=80), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    cols = _cols(inspector, "memberships")
    for name in (
        "approved_by",
        "invited_by",
        "expires_at",
        "effective_at",
        "workspace_kind",
        "membership_type",
    ):
        if name in cols:
            op.drop_column("memberships", name)
