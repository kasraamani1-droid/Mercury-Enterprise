"""CP16 tamper-evident audit hash chain."""

from alembic import op
import sqlalchemy as sa

revision = "20260828_0033"
down_revision = "20260826_0032"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("audit_events", sa.Column("previous_hash", sa.String(64), nullable=False, server_default=""))
    op.add_column("audit_events", sa.Column("event_hash", sa.String(64), nullable=False, server_default=""))
    op.create_index("ix_audit_events_previous_hash", "audit_events", ["previous_hash"])
    op.create_index("ix_audit_events_event_hash", "audit_events", ["event_hash"])


def downgrade() -> None:
    op.drop_index("ix_audit_events_event_hash", table_name="audit_events")
    op.drop_index("ix_audit_events_previous_hash", table_name="audit_events")
    op.drop_column("audit_events", "event_hash")
    op.drop_column("audit_events", "previous_hash")
