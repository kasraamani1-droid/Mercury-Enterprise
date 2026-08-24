"""AVIOPEC interactive TOTP storage on platform MFA enrollments.

Adds ciphertext and replay counters. The existing secret_ref column remains a
vault stub for the separate Mercury platform enroll API.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20260824_0029"
down_revision = "20260823_0028"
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
    cols = _cols(inspector, "platform_mfa_enrollments")
    if not cols:
        return
    if "totp_cipher" not in cols:
        op.add_column(
            "platform_mfa_enrollments",
            sa.Column("totp_cipher", sa.Text(), server_default="", nullable=False),
        )
    if "otp_counter" not in cols:
        op.add_column(
            "platform_mfa_enrollments",
            sa.Column("otp_counter", sa.Integer(), server_default="0", nullable=False),
        )
    if "step_up_counter" not in cols:
        op.add_column(
            "platform_mfa_enrollments",
            sa.Column("step_up_counter", sa.Integer(), server_default="0", nullable=False),
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    cols = _cols(inspector, "platform_mfa_enrollments")
    for name in ("step_up_counter", "otp_counter", "totp_cipher"):
        if name in cols:
            op.drop_column("platform_mfa_enrollments", name)
