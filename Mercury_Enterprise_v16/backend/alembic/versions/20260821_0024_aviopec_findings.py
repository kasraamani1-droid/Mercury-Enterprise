"""AVIOPEC Alpha — operational findings, inspections, technical records."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20260821_0024"
down_revision = "20260819_0023"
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
    if "legal_name" not in org_cols and org_cols:
        op.add_column("organizations", sa.Column("legal_name", sa.String(length=200), server_default="", nullable=False))
    if "display_name" not in org_cols and org_cols:
        op.add_column("organizations", sa.Column("display_name", sa.String(length=200), server_default="", nullable=False))
    if "organization_type" not in org_cols and org_cols:
        op.add_column("organizations", sa.Column("organization_type", sa.String(length=40), server_default="other", nullable=False))
    if "country" not in org_cols and org_cols:
        op.add_column("organizations", sa.Column("country", sa.String(length=80), server_default="", nullable=False))

    site_cols = _cols(inspector, "org_sites")
    if "airport_code" not in site_cols and site_cols:
        op.add_column("org_sites", sa.Column("airport_code", sa.String(length=16), server_default="", nullable=False))
    if "city" not in site_cols and site_cols:
        op.add_column("org_sites", sa.Column("city", sa.String(length=120), server_default="", nullable=False))
    if "country" not in site_cols and site_cols:
        op.add_column("org_sites", sa.Column("country", sa.String(length=80), server_default="", nullable=False))

    ac_cols = _cols(inspector, "aircraft")
    if "current_location" not in ac_cols and ac_cols:
        op.add_column("aircraft", sa.Column("current_location", sa.String(length=200), server_default="", nullable=False))
    if "total_time" not in ac_cols and ac_cols:
        op.add_column("aircraft", sa.Column("total_time", sa.Numeric(12, 2), server_default="0", nullable=False))
    if "total_cycles" not in ac_cols and ac_cols:
        op.add_column("aircraft", sa.Column("total_cycles", sa.Integer(), server_default="0", nullable=False))

    if not _has_table(inspector, "aviopec_numbering_rules"):
        op.create_table(
            "aviopec_numbering_rules",
            sa.Column("id", sa.String(length=80), primary_key=True),
            sa.Column("organization_id", sa.String(length=80), nullable=False),
            sa.Column("entity_type", sa.String(length=40), nullable=False, server_default="finding"),
            sa.Column("prefix", sa.String(length=20), nullable=False, server_default="AVP"),
            sa.Column("pattern", sa.String(length=80), nullable=False, server_default="{prefix}-{type}-{year}-{seq:06d}"),
            sa.Column("sequence", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.UniqueConstraint("organization_id", "entity_type", name="uq_aviopec_numbering_org_entity"),
        )
        op.create_index("ix_aviopec_numbering_rules_organization_id", "aviopec_numbering_rules", ["organization_id"])

    if not _has_table(inspector, "aviopec_profiles"):
        op.create_table(
            "aviopec_profiles",
            sa.Column("id", sa.String(length=80), primary_key=True),
            sa.Column("organization_id", sa.String(length=80), nullable=False),
            sa.Column("user_id", sa.String(length=80), nullable=False),
            sa.Column("username", sa.String(length=120), nullable=False),
            sa.Column("first_name", sa.String(length=120), nullable=False, server_default=""),
            sa.Column("last_name", sa.String(length=120), nullable=False, server_default=""),
            sa.Column("email", sa.String(length=200), nullable=False, server_default=""),
            sa.Column("employee_number", sa.String(length=80), nullable=False, server_default=""),
            sa.Column("primary_facility_id", sa.String(length=80), nullable=True),
            sa.Column("aviopec_role", sa.String(length=40), nullable=False, server_default="technician"),
            sa.Column("job_title", sa.String(length=200), nullable=False, server_default=""),
            sa.Column("personnel_employee_id", sa.String(length=80), nullable=True),
            sa.Column("status", sa.String(length=40), nullable=False, server_default="active"),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.UniqueConstraint("organization_id", "username", name="uq_aviopec_profile_org_user"),
        )

    if not _has_table(inspector, "ops_findings"):
        op.create_table(
            "ops_findings",
            sa.Column("id", sa.String(length=80), primary_key=True),
            sa.Column("organization_id", sa.String(length=80), nullable=False),
            sa.Column("facility_id", sa.String(length=80), nullable=False),
            sa.Column("aircraft_id", sa.String(length=80), nullable=False),
            sa.Column("finding_number", sa.String(length=80), nullable=False),
            sa.Column("title", sa.String(length=300), nullable=False),
            sa.Column("description", sa.Text(), nullable=False, server_default=""),
            sa.Column("ata_chapter", sa.String(length=20), nullable=False, server_default=""),
            sa.Column("aircraft_zone", sa.String(length=80), nullable=False, server_default=""),
            sa.Column("discovered_by", sa.String(length=120), nullable=False, server_default=""),
            sa.Column("discovered_at", sa.DateTime(), nullable=False),
            sa.Column("source", sa.String(length=40), nullable=False, server_default="LINE"),
            sa.Column("priority", sa.String(length=20), nullable=False, server_default="NORMAL"),
            sa.Column("severity", sa.String(length=20), nullable=False, server_default="MINOR"),
            sa.Column("operational_impact", sa.String(length=40), nullable=False, server_default="NONE"),
            sa.Column("status", sa.String(length=40), nullable=False, server_default="OPEN"),
            sa.Column("assigned_team", sa.String(length=120), nullable=False, server_default=""),
            sa.Column("assigned_user", sa.String(length=120), nullable=True),
            sa.Column("due_date", sa.DateTime(), nullable=True),
            sa.Column("closed_at", sa.DateTime(), nullable=True),
            sa.Column("closed_by", sa.String(length=120), nullable=False, server_default=""),
            sa.Column("closure_statement", sa.Text(), nullable=False, server_default=""),
            sa.Column("immutable", sa.String(length=10), nullable=False, server_default="false"),
            sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.UniqueConstraint("organization_id", "finding_number", name="uq_ops_finding_org_number"),
        )
        op.create_index("ix_ops_findings_org_status", "ops_findings", ["organization_id", "status"])
        op.create_index("ix_ops_findings_org_aircraft", "ops_findings", ["organization_id", "aircraft_id"])

    if not _has_table(inspector, "ops_finding_transitions"):
        op.create_table(
            "ops_finding_transitions",
            sa.Column("id", sa.String(length=80), primary_key=True),
            sa.Column("organization_id", sa.String(length=80), nullable=False),
            sa.Column("finding_id", sa.String(length=80), sa.ForeignKey("ops_findings.id"), nullable=False),
            sa.Column("from_status", sa.String(length=40), nullable=False, server_default=""),
            sa.Column("to_status", sa.String(length=40), nullable=False),
            sa.Column("actor_username", sa.String(length=120), nullable=False, server_default=""),
            sa.Column("reason", sa.Text(), nullable=False, server_default=""),
            sa.Column("occurred_at", sa.DateTime(), nullable=False),
        )

    if not _has_table(inspector, "ops_work_items"):
        op.create_table(
            "ops_work_items",
            sa.Column("id", sa.String(length=80), primary_key=True),
            sa.Column("organization_id", sa.String(length=80), nullable=False),
            sa.Column("finding_id", sa.String(length=80), sa.ForeignKey("ops_findings.id"), nullable=False),
            sa.Column("sequence_number", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("title", sa.String(length=300), nullable=False),
            sa.Column("instructions", sa.Text(), nullable=False, server_default=""),
            sa.Column("assigned_user", sa.String(length=120), nullable=True),
            sa.Column("assigned_team", sa.String(length=120), nullable=False, server_default=""),
            sa.Column("status", sa.String(length=40), nullable=False, server_default="OPEN"),
            sa.Column("started_at", sa.DateTime(), nullable=True),
            sa.Column("completed_at", sa.DateTime(), nullable=True),
            sa.Column("estimated_hours", sa.Numeric(12, 2), nullable=False, server_default="0"),
            sa.Column("actual_hours", sa.Numeric(12, 2), nullable=False, server_default="0"),
            sa.Column("sign_revision", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.UniqueConstraint("finding_id", "sequence_number", name="uq_ops_work_item_finding_seq"),
        )

    if not _has_table(inspector, "ops_work_item_dependencies"):
        op.create_table(
            "ops_work_item_dependencies",
            sa.Column("id", sa.String(length=80), primary_key=True),
            sa.Column("organization_id", sa.String(length=80), nullable=False),
            sa.Column("work_item_id", sa.String(length=80), sa.ForeignKey("ops_work_items.id"), nullable=False),
            sa.Column("depends_on_work_item_id", sa.String(length=80), sa.ForeignKey("ops_work_items.id"), nullable=False),
            sa.Column("dependency_type", sa.String(length=40), nullable=False, server_default="finish_to_start"),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.UniqueConstraint("work_item_id", "depends_on_work_item_id", name="uq_ops_work_item_dep"),
        )

    if not _has_table(inspector, "ops_maintenance_actions"):
        op.create_table(
            "ops_maintenance_actions",
            sa.Column("id", sa.String(length=80), primary_key=True),
            sa.Column("organization_id", sa.String(length=80), nullable=False),
            sa.Column("finding_id", sa.String(length=80), nullable=False),
            sa.Column("work_item_id", sa.String(length=80), sa.ForeignKey("ops_work_items.id"), nullable=False),
            sa.Column("action_description", sa.Text(), nullable=False, server_default=""),
            sa.Column("troubleshooting", sa.Text(), nullable=False, server_default=""),
            sa.Column("corrective_action", sa.Text(), nullable=False, server_default=""),
            sa.Column("test_performed", sa.Text(), nullable=False, server_default=""),
            sa.Column("test_result", sa.String(length=80), nullable=False, server_default=""),
            sa.Column("measurement_value", sa.String(length=120), nullable=False, server_default=""),
            sa.Column("notes", sa.Text(), nullable=False, server_default=""),
            sa.Column("performed_at", sa.DateTime(), nullable=False),
            sa.Column("technician_username", sa.String(length=120), nullable=False, server_default=""),
            sa.Column("technician_name", sa.String(length=200), nullable=False, server_default=""),
            sa.Column("technician_employee_number", sa.String(length=80), nullable=False, server_default=""),
            sa.Column("is_corrective", sa.String(length=10), nullable=False, server_default="false"),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )

    if not _has_table(inspector, "ops_technical_references"):
        op.create_table(
            "ops_technical_references",
            sa.Column("id", sa.String(length=80), primary_key=True),
            sa.Column("organization_id", sa.String(length=80), nullable=False),
            sa.Column("finding_id", sa.String(length=80), nullable=True),
            sa.Column("work_item_id", sa.String(length=80), nullable=True),
            sa.Column("maintenance_action_id", sa.String(length=80), nullable=True),
            sa.Column("reference_type", sa.String(length=40), nullable=False),
            sa.Column("document_number", sa.String(length=120), nullable=False, server_default=""),
            sa.Column("title", sa.String(length=300), nullable=False, server_default=""),
            sa.Column("revision", sa.String(length=80), nullable=False, server_default=""),
            sa.Column("section", sa.String(length=80), nullable=False, server_default=""),
            sa.Column("task_number", sa.String(length=80), nullable=False, server_default=""),
            sa.Column("page_paragraph", sa.String(length=80), nullable=False, server_default=""),
            sa.Column("source", sa.String(length=120), nullable=False, server_default=""),
            sa.Column("added_by", sa.String(length=120), nullable=False, server_default=""),
            sa.Column("added_at", sa.DateTime(), nullable=False),
        )

    if not _has_table(inspector, "ops_attachments"):
        op.create_table(
            "ops_attachments",
            sa.Column("id", sa.String(length=80), primary_key=True),
            sa.Column("organization_id", sa.String(length=80), nullable=False),
            sa.Column("entity_type", sa.String(length=40), nullable=False),
            sa.Column("entity_id", sa.String(length=80), nullable=False),
            sa.Column("filename", sa.String(length=300), nullable=False),
            sa.Column("file_type", sa.String(length=80), nullable=False, server_default="other"),
            sa.Column("storage_path", sa.String(length=500), nullable=False, server_default=""),
            sa.Column("uploaded_by", sa.String(length=120), nullable=False, server_default=""),
            sa.Column("uploaded_at", sa.DateTime(), nullable=False),
            sa.Column("description", sa.Text(), nullable=False, server_default=""),
        )

    if not _has_table(inspector, "ops_signatures"):
        op.create_table(
            "ops_signatures",
            sa.Column("id", sa.String(length=80), primary_key=True),
            sa.Column("organization_id", sa.String(length=80), nullable=False),
            sa.Column("user_id", sa.String(length=80), nullable=False, server_default=""),
            sa.Column("username", sa.String(length=120), nullable=False, server_default=""),
            sa.Column("display_name_snapshot", sa.String(length=200), nullable=False, server_default=""),
            sa.Column("employee_number_snapshot", sa.String(length=80), nullable=False, server_default=""),
            sa.Column("role_snapshot", sa.String(length=40), nullable=False, server_default=""),
            sa.Column("statement", sa.Text(), nullable=False, server_default=""),
            sa.Column("purpose", sa.String(length=40), nullable=False, server_default="technician"),
            sa.Column("work_item_id", sa.String(length=80), nullable=True),
            sa.Column("finding_id", sa.String(length=80), nullable=True),
            sa.Column("inspection_cycle_id", sa.String(length=80), nullable=True),
            sa.Column("record_revision", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("signature_hash", sa.String(length=64), nullable=False, server_default=""),
            sa.Column("signed_at", sa.DateTime(), nullable=False),
        )

    if not _has_table(inspector, "ops_inspection_cycles"):
        op.create_table(
            "ops_inspection_cycles",
            sa.Column("id", sa.String(length=80), primary_key=True),
            sa.Column("organization_id", sa.String(length=80), nullable=False),
            sa.Column("finding_id", sa.String(length=80), nullable=False),
            sa.Column("work_item_id", sa.String(length=80), nullable=False),
            sa.Column("cycle_number", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("status", sa.String(length=40), nullable=False, server_default="SUBMITTED"),
            sa.Column("technician_signature_id", sa.String(length=80), nullable=True),
            sa.Column("inspector_username", sa.String(length=120), nullable=False, server_default=""),
            sa.Column("inspector_name_snapshot", sa.String(length=200), nullable=False, server_default=""),
            sa.Column("inspector_employee_number", sa.String(length=80), nullable=False, server_default=""),
            sa.Column("inspector_signature_id", sa.String(length=80), nullable=True),
            sa.Column("rejection_reason", sa.Text(), nullable=False, server_default=""),
            sa.Column("notes", sa.Text(), nullable=False, server_default=""),
            sa.Column("submitted_at", sa.DateTime(), nullable=False),
            sa.Column("decided_at", sa.DateTime(), nullable=True),
            sa.UniqueConstraint("work_item_id", "cycle_number", name="uq_ops_inspection_work_cycle"),
        )

    if not _has_table(inspector, "ops_technical_records"):
        op.create_table(
            "ops_technical_records",
            sa.Column("id", sa.String(length=80), primary_key=True),
            sa.Column("organization_id", sa.String(length=80), nullable=False),
            sa.Column("facility_id", sa.String(length=80), nullable=False, server_default=""),
            sa.Column("aircraft_id", sa.String(length=80), nullable=False),
            sa.Column("finding_id", sa.String(length=80), nullable=False),
            sa.Column("record_number", sa.String(length=80), nullable=False),
            sa.Column("snapshot_json", sa.Text(), nullable=False, server_default="{}"),
            sa.Column("closed_by", sa.String(length=120), nullable=False, server_default=""),
            sa.Column("closed_at", sa.DateTime(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.UniqueConstraint("organization_id", "record_number", name="uq_ops_tech_record_org_number"),
            sa.UniqueConstraint("finding_id", name="uq_ops_tech_record_finding"),
        )

    if not _has_table(inspector, "ops_events"):
        op.create_table(
            "ops_events",
            sa.Column("id", sa.String(length=80), primary_key=True),
            sa.Column("organization_id", sa.String(length=80), nullable=False),
            sa.Column("facility_id", sa.String(length=80), nullable=False, server_default=""),
            sa.Column("actor_user_id", sa.String(length=80), nullable=False, server_default=""),
            sa.Column("actor_username", sa.String(length=120), nullable=False, server_default=""),
            sa.Column("event_type", sa.String(length=80), nullable=False),
            sa.Column("entity_type", sa.String(length=40), nullable=False),
            sa.Column("entity_id", sa.String(length=80), nullable=False),
            sa.Column("aircraft_id", sa.String(length=80), nullable=True),
            sa.Column("finding_id", sa.String(length=80), nullable=True),
            sa.Column("category", sa.String(length=40), nullable=False, server_default="maintenance"),
            sa.Column("occurred_at", sa.DateTime(), nullable=False),
            sa.Column("before_state", sa.Text(), nullable=False, server_default=""),
            sa.Column("after_state", sa.Text(), nullable=False, server_default=""),
            sa.Column("metadata_json", sa.Text(), nullable=False, server_default="{}"),
            sa.Column("source", sa.String(length=40), nullable=False, server_default="api"),
            sa.Column("summary", sa.String(length=400), nullable=False, server_default=""),
        )
        op.create_index("ix_ops_events_org_aircraft_time", "ops_events", ["organization_id", "aircraft_id", "occurred_at"])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    for table in (
        "ops_events",
        "ops_technical_records",
        "ops_inspection_cycles",
        "ops_signatures",
        "ops_attachments",
        "ops_technical_references",
        "ops_maintenance_actions",
        "ops_work_item_dependencies",
        "ops_work_items",
        "ops_finding_transitions",
        "ops_findings",
        "aviopec_profiles",
        "aviopec_numbering_rules",
    ):
        if _has_table(inspector, table):
            op.drop_table(table)
