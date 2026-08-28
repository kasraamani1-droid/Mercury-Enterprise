from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .core.config import settings


def is_sqlite_url(url: str | None = None) -> bool:
    candidate = (url or settings.database_url).strip().lower()
    return candidate.startswith("sqlite")


def engine_connect_args(url: str | None = None) -> dict:
    if is_sqlite_url(url):
        # sqlite3 timeout is busy_timeout in seconds. Nested writers used to wait the
        # full 30s; WAL + skipping nested Event Fabric dual-write removes that hang.
        return {"check_same_thread": False, "timeout": 8.0}
    return {}


def engine_kwargs(url: str | None = None) -> dict:
    """create_engine options. Postgres uses QueuePool with recycle; SQLite stays simple."""
    kwargs: dict = {
        "connect_args": engine_connect_args(url),
        "pool_pre_ping": True,
    }
    if not is_sqlite_url(url):
        kwargs.update(
            pool_size=settings.db_pool_size,
            max_overflow=settings.db_max_overflow,
            pool_recycle=settings.db_pool_recycle,
        )
    return kwargs


engine = create_engine(settings.database_url, **engine_kwargs(settings.database_url))
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


@event.listens_for(engine, "connect")
def _configure_sqlite(dbapi_connection, _connection_record) -> None:
    """WAL lets dashboard readers proceed while a workflow write is open.

    PostgreSQL connections never hit this path. This is a SQLite file-mode
    pragma, not a production architecture change.
    """
    if not is_sqlite_url():
        return
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.execute("PRAGMA busy_timeout=8000")
    finally:
        cursor.close()


class Base(DeclarativeBase):
    pass


def import_orm_models() -> None:
    """Register every SQLAlchemy model on Base.metadata (startup + Alembic autogenerate)."""
    from . import models  # noqa: F401
    from .org import models as org_models  # noqa: F401
    from .fleet import models as fleet_models  # noqa: F401
    from .components import models as component_models  # noqa: F401
    from .publications import models as publication_models  # noqa: F401
    from .personnel import models as personnel_models  # noqa: F401
    from .maintenance import models as maintenance_models  # noqa: F401
    from .work_orders import models as work_order_models  # noqa: F401
    from .planning import models as planning_models  # noqa: F401
    from .logistics import models as logistics_models  # noqa: F401
    from .platform import models as platform_models  # noqa: F401
    from .marketplace import models as marketplace_models  # noqa: F401
    from .oem import models as oem_models  # noqa: F401
    from .authority import models as authority_models  # noqa: F401
    from .fabric import models as fabric_models  # noqa: F401
    from .ecosystem import models as ecosystem_models  # noqa: F401
    from .connect import models as connect_models  # noqa: F401
    from .network import models as network_models  # noqa: F401
    from .twin import models as twin_models  # noqa: F401
    from .plugins import models as plugin_models  # noqa: F401
    from .event_fabric import models as event_fabric_models  # noqa: F401
    from .aviopec import models as aviopec_models  # noqa: F401
    from .findings import models as findings_models  # noqa: F401


def get_db():
    db = SessionLocal()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def ensure_schema() -> None:
    """Create missing tables and apply minimal SQLite ALTERs for Task 16/17 columns.

    Production Postgres upgrades should run Alembic (`alembic upgrade head`) before or
    beside application start (Compose backend entrypoint does this automatically).
    `create_all` remains for empty SQLite/dev databases.
    """
    import_orm_models()

    Base.metadata.create_all(bind=engine)

    if not is_sqlite_url():
        return

    with engine.begin() as connection:
        audit_columns = {row[1] for row in connection.execute(text("PRAGMA table_info(audit_events)")).fetchall()}
        if "previous_hash" not in audit_columns:
            connection.execute(text("ALTER TABLE audit_events ADD COLUMN previous_hash VARCHAR(64) NOT NULL DEFAULT ''"))
        if "event_hash" not in audit_columns:
            connection.execute(text("ALTER TABLE audit_events ADD COLUMN event_hash VARCHAR(64) NOT NULL DEFAULT ''"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_audit_events_previous_hash ON audit_events (previous_hash)"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_audit_events_event_hash ON audit_events (event_hash)"))

        evidence_columns = {row[1] for row in connection.execute(text("PRAGMA table_info(evidence)")).fetchall()}
        evidence_alterations: list[str] = []
        if "provenance" not in evidence_columns:
            evidence_alterations.append(
                "ALTER TABLE evidence ADD COLUMN provenance VARCHAR(40) NOT NULL DEFAULT 'operator_entered'"
            )
        if "created_by" not in evidence_columns:
            evidence_alterations.append(
                "ALTER TABLE evidence ADD COLUMN created_by VARCHAR(120) NOT NULL DEFAULT ''"
            )
        if "organization_id" not in evidence_columns:
            evidence_alterations.append("ALTER TABLE evidence ADD COLUMN organization_id VARCHAR(80)")
        if "site_id" not in evidence_columns:
            evidence_alterations.append("ALTER TABLE evidence ADD COLUMN site_id VARCHAR(80)")
        for statement in evidence_alterations:
            connection.execute(text(statement))

        connection.execute(
            text("CREATE INDEX IF NOT EXISTS ix_evidence_organization_id ON evidence (organization_id)")
        )
        connection.execute(
            text("CREATE INDEX IF NOT EXISTS ix_evidence_site_id ON evidence (site_id)")
        )

        incident_columns = {row[1] for row in connection.execute(text("PRAGMA table_info(incidents)")).fetchall()}
        incident_alterations: list[str] = []
        if "organization_id" not in incident_columns:
            incident_alterations.append("ALTER TABLE incidents ADD COLUMN organization_id VARCHAR(80)")
        if "site_id" not in incident_columns:
            incident_alterations.append("ALTER TABLE incidents ADD COLUMN site_id VARCHAR(80)")
        for statement in incident_alterations:
            connection.execute(text(statement))

        connection.execute(
            text("CREATE INDEX IF NOT EXISTS ix_incidents_organization_id ON incidents (organization_id)")
        )
        connection.execute(
            text("CREATE INDEX IF NOT EXISTS ix_incidents_site_id ON incidents (site_id)")
        )

        # Org hierarchy indexes (additive for long-lived SQLite files).
        membership_columns = {
            row[1] for row in connection.execute(text("PRAGMA table_info(memberships)")).fetchall()
        }
        if membership_columns:
            membership_alters: list[tuple[str, str]] = [
                (
                    "membership_type",
                    "ALTER TABLE memberships ADD COLUMN membership_type VARCHAR(40) NOT NULL DEFAULT 'COMPANY_EMPLOYEE'",
                ),
                (
                    "workspace_kind",
                    "ALTER TABLE memberships ADD COLUMN workspace_kind VARCHAR(40) NOT NULL DEFAULT 'ORGANIZATION'",
                ),
                ("effective_at", "ALTER TABLE memberships ADD COLUMN effective_at DATETIME"),
                ("expires_at", "ALTER TABLE memberships ADD COLUMN expires_at DATETIME"),
                ("invited_by", "ALTER TABLE memberships ADD COLUMN invited_by VARCHAR(80)"),
                ("approved_by", "ALTER TABLE memberships ADD COLUMN approved_by VARCHAR(80)"),
            ]
            for column, statement in membership_alters:
                if column not in membership_columns:
                    connection.execute(text(statement))

        for statement in (
            "CREATE INDEX IF NOT EXISTS ix_memberships_user_org ON memberships (user_id, organization_id)",
            "CREATE INDEX IF NOT EXISTS ix_memberships_org_status ON memberships (organization_id, status)",
            "CREATE INDEX IF NOT EXISTS ix_memberships_status ON memberships (status)",
            "CREATE INDEX IF NOT EXISTS ix_memberships_membership_type ON memberships (membership_type)",
            "CREATE INDEX IF NOT EXISTS ix_organizations_status ON organizations (status)",
            "CREATE INDEX IF NOT EXISTS ix_org_sites_status ON org_sites (status)",
        ):
            try:
                connection.execute(text(statement))
            except Exception:
                # Tables may not exist yet on first boot before create_all races; ignore.
                pass

        # Sprint 7b: aircraft family link on existing SQLite model rows.
        model_columns = {
            row[1] for row in connection.execute(text("PRAGMA table_info(aircraft_models)")).fetchall()
        }
        if model_columns and "family_id" not in model_columns:
            connection.execute(text("ALTER TABLE aircraft_models ADD COLUMN family_id VARCHAR(80)"))
            connection.execute(
                text("CREATE INDEX IF NOT EXISTS ix_aircraft_models_family_id ON aircraft_models (family_id)")
            )

        # Sprint 7 task engine: additive columns on long-lived SQLite maintenance_tasks.
        task_columns = {
            row[1] for row in connection.execute(text("PRAGMA table_info(maintenance_tasks)")).fetchall()
        }
        if task_columns:
            task_alters: list[tuple[str, str]] = [
                ("task_number", "ALTER TABLE maintenance_tasks ADD COLUMN task_number VARCHAR(80) NOT NULL DEFAULT ''"),
                ("task_type", "ALTER TABLE maintenance_tasks ADD COLUMN task_type VARCHAR(40) NOT NULL DEFAULT 'corrective'"),
                ("fleet_id", "ALTER TABLE maintenance_tasks ADD COLUMN fleet_id VARCHAR(80)"),
                ("priority", "ALTER TABLE maintenance_tasks ADD COLUMN priority VARCHAR(40) NOT NULL DEFAULT 'normal'"),
                ("due_date", "ALTER TABLE maintenance_tasks ADD COLUMN due_date DATETIME"),
                ("estimated_hours", "ALTER TABLE maintenance_tasks ADD COLUMN estimated_hours NUMERIC(12, 2) NOT NULL DEFAULT 0"),
                ("actual_hours", "ALTER TABLE maintenance_tasks ADD COLUMN actual_hours NUMERIC(12, 2) NOT NULL DEFAULT 0"),
                ("required_parts", "ALTER TABLE maintenance_tasks ADD COLUMN required_parts TEXT NOT NULL DEFAULT ''"),
                ("required_tools", "ALTER TABLE maintenance_tasks ADD COLUMN required_tools TEXT NOT NULL DEFAULT ''"),
                ("required_skills", "ALTER TABLE maintenance_tasks ADD COLUMN required_skills TEXT NOT NULL DEFAULT ''"),
                ("required_certification", "ALTER TABLE maintenance_tasks ADD COLUMN required_certification VARCHAR(200) NOT NULL DEFAULT ''"),
                ("requires_inspector", "ALTER TABLE maintenance_tasks ADD COLUMN requires_inspector VARCHAR(10) NOT NULL DEFAULT 'true'"),
                (
                    "independent_inspection_required",
                    "ALTER TABLE maintenance_tasks ADD COLUMN independent_inspection_required VARCHAR(10) NOT NULL DEFAULT 'false'",
                ),
                ("aca_required", "ALTER TABLE maintenance_tasks ADD COLUMN aca_required VARCHAR(10) NOT NULL DEFAULT 'false'"),
                (
                    "release_status",
                    "ALTER TABLE maintenance_tasks ADD COLUMN release_status VARCHAR(40) NOT NULL DEFAULT 'not_released'",
                ),
            ]
            for col, statement in task_alters:
                if col not in task_columns:
                    connection.execute(text(statement))
            connection.execute(
                text(
                    "UPDATE maintenance_tasks SET task_number = 'MT-' || UPPER(SUBSTR(id, 1, 12)) "
                    "WHERE task_number IS NULL OR task_number = ''"
                )
            )
            for col, statement in (
                (
                    "assigned_to_employee_id",
                    "ALTER TABLE maintenance_tasks ADD COLUMN assigned_to_employee_id VARCHAR(80)",
                ),
                ("version", "ALTER TABLE maintenance_tasks ADD COLUMN version INTEGER NOT NULL DEFAULT 1"),
            ):
                if col not in task_columns:
                    try:
                        connection.execute(text(statement))
                    except Exception:
                        pass
            for statement in (
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_maintenance_task_org_number "
                "ON maintenance_tasks (organization_id, task_number)",
                "CREATE INDEX IF NOT EXISTS ix_maintenance_tasks_task_number ON maintenance_tasks (task_number)",
                "CREATE INDEX IF NOT EXISTS ix_maintenance_tasks_task_type ON maintenance_tasks (task_type)",
                "CREATE INDEX IF NOT EXISTS ix_maintenance_tasks_fleet_id ON maintenance_tasks (fleet_id)",
                "CREATE INDEX IF NOT EXISTS ix_maintenance_tasks_priority ON maintenance_tasks (priority)",
                "CREATE INDEX IF NOT EXISTS ix_maintenance_tasks_release_status ON maintenance_tasks (release_status)",
                "CREATE INDEX IF NOT EXISTS ix_maintenance_tasks_org_type ON maintenance_tasks (organization_id, task_type)",
                "CREATE INDEX IF NOT EXISTS ix_maintenance_tasks_org_priority ON maintenance_tasks (organization_id, priority)",
                "CREATE INDEX IF NOT EXISTS ix_maintenance_tasks_org_fleet ON maintenance_tasks (organization_id, fleet_id)",
                "CREATE INDEX IF NOT EXISTS ix_maintenance_tasks_org_pub ON maintenance_tasks (organization_id, publication_id)",
                "CREATE INDEX IF NOT EXISTS ix_maintenance_tasks_assigned_to_employee_id "
                "ON maintenance_tasks (assigned_to_employee_id)",
            ):
                try:
                    connection.execute(text(statement))
                except Exception:
                    pass

        log_columns = {
            row[1] for row in connection.execute(text("PRAGMA table_info(technical_log_entries)")).fetchall()
        }
        if log_columns and "independent_inspector_employee_id" not in log_columns:
            connection.execute(
                text(
                    "ALTER TABLE technical_log_entries "
                    "ADD COLUMN independent_inspector_employee_id VARCHAR(80)"
                )
            )

        # Program A AEOS: AI metadata on search documents for long-lived SQLite.
        search_columns = {
            row[1]
            for row in connection.execute(text("PRAGMA table_info(platform_search_documents)")).fetchall()
        }
        if search_columns and "ai_metadata_json" not in search_columns:
            connection.execute(
                text(
                    "ALTER TABLE platform_search_documents "
                    "ADD COLUMN ai_metadata_json TEXT NOT NULL DEFAULT '{}'"
                )
            )

        org_user_columns = {
            row[1] for row in connection.execute(text("PRAGMA table_info(org_users)")).fetchall()
        }
        if org_user_columns and "platform_role" not in org_user_columns:
            connection.execute(
                text("ALTER TABLE org_users ADD COLUMN platform_role VARCHAR(40) NOT NULL DEFAULT ''")
            )
        if org_user_columns and "oidc_issuer" not in org_user_columns:
            connection.execute(text("ALTER TABLE org_users ADD COLUMN oidc_issuer VARCHAR(400)"))
        if org_user_columns and "oidc_subject" not in org_user_columns:
            connection.execute(text("ALTER TABLE org_users ADD COLUMN oidc_subject VARCHAR(255)"))
        if org_user_columns:
            connection.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS ix_org_users_oidc_issuer_subject "
                    "ON org_users (oidc_issuer, oidc_subject)"
                )
            )

        # AVIOPEC foundation columns on long-lived SQLite files.
        org_columns = {row[1] for row in connection.execute(text("PRAGMA table_info(organizations)")).fetchall()}
        for col, stmt in (
            ("legal_name", "ALTER TABLE organizations ADD COLUMN legal_name VARCHAR(200) NOT NULL DEFAULT ''"),
            ("display_name", "ALTER TABLE organizations ADD COLUMN display_name VARCHAR(200) NOT NULL DEFAULT ''"),
            ("organization_type", "ALTER TABLE organizations ADD COLUMN organization_type VARCHAR(40) NOT NULL DEFAULT 'other'"),
            ("country", "ALTER TABLE organizations ADD COLUMN country VARCHAR(80) NOT NULL DEFAULT ''"),
        ):
            if org_columns and col not in org_columns:
                connection.execute(text(stmt))
        if org_columns:
            connection.execute(
                text("CREATE INDEX IF NOT EXISTS ix_organizations_organization_type ON organizations (organization_type)")
            )

        site_columns = {row[1] for row in connection.execute(text("PRAGMA table_info(org_sites)")).fetchall()}
        for col, stmt in (
            ("airport_code", "ALTER TABLE org_sites ADD COLUMN airport_code VARCHAR(16) NOT NULL DEFAULT ''"),
            ("city", "ALTER TABLE org_sites ADD COLUMN city VARCHAR(120) NOT NULL DEFAULT ''"),
            ("country", "ALTER TABLE org_sites ADD COLUMN country VARCHAR(80) NOT NULL DEFAULT ''"),
        ):
            if site_columns and col not in site_columns:
                connection.execute(text(stmt))
        if site_columns:
            connection.execute(text("CREATE INDEX IF NOT EXISTS ix_org_sites_airport_code ON org_sites (airport_code)"))
            connection.execute(
                text(
                    "UPDATE org_sites SET airport_code = code WHERE airport_code IS NULL OR airport_code = ''"
                )
            )

        if org_user_columns:
            for col, stmt in (
                ("first_name", "ALTER TABLE org_users ADD COLUMN first_name VARCHAR(120) NOT NULL DEFAULT ''"),
                ("last_name", "ALTER TABLE org_users ADD COLUMN last_name VARCHAR(120) NOT NULL DEFAULT ''"),
                ("employee_number", "ALTER TABLE org_users ADD COLUMN employee_number VARCHAR(80) NOT NULL DEFAULT ''"),
                ("job_title", "ALTER TABLE org_users ADD COLUMN job_title VARCHAR(200) NOT NULL DEFAULT ''"),
                ("primary_facility_id", "ALTER TABLE org_users ADD COLUMN primary_facility_id VARCHAR(80)"),
            ):
                if col not in org_user_columns:
                    connection.execute(text(stmt))
            connection.execute(
                text("CREATE INDEX IF NOT EXISTS ix_org_users_primary_facility_id ON org_users (primary_facility_id)")
            )

        ac_columns = {row[1] for row in connection.execute(text("PRAGMA table_info(aircraft)")).fetchall()}
        for col, stmt in (
            ("current_location", "ALTER TABLE aircraft ADD COLUMN current_location VARCHAR(200) NOT NULL DEFAULT ''"),
            ("total_time", "ALTER TABLE aircraft ADD COLUMN total_time NUMERIC(12, 2) NOT NULL DEFAULT 0"),
            ("total_cycles", "ALTER TABLE aircraft ADD COLUMN total_cycles INTEGER NOT NULL DEFAULT 0"),
        ):
            if ac_columns and col not in ac_columns:
                connection.execute(text(stmt))

        org_columns = {row[1] for row in connection.execute(text("PRAGMA table_info(organizations)")).fetchall()}
        if org_columns:
            for col, stmt in (
                ("legal_name", "ALTER TABLE organizations ADD COLUMN legal_name VARCHAR(200) NOT NULL DEFAULT ''"),
                ("display_name", "ALTER TABLE organizations ADD COLUMN display_name VARCHAR(200) NOT NULL DEFAULT ''"),
                ("organization_type", "ALTER TABLE organizations ADD COLUMN organization_type VARCHAR(40) NOT NULL DEFAULT 'other'"),
                ("country", "ALTER TABLE organizations ADD COLUMN country VARCHAR(80) NOT NULL DEFAULT ''"),
            ):
                if col not in org_columns:
                    connection.execute(text(stmt))

        site_columns = {row[1] for row in connection.execute(text("PRAGMA table_info(org_sites)")).fetchall()}
        if site_columns:
            for col, stmt in (
                ("airport_code", "ALTER TABLE org_sites ADD COLUMN airport_code VARCHAR(16) NOT NULL DEFAULT ''"),
                ("city", "ALTER TABLE org_sites ADD COLUMN city VARCHAR(120) NOT NULL DEFAULT ''"),
                ("country", "ALTER TABLE org_sites ADD COLUMN country VARCHAR(80) NOT NULL DEFAULT ''"),
            ):
                if col not in site_columns:
                    connection.execute(text(stmt))

        ac_columns = {row[1] for row in connection.execute(text("PRAGMA table_info(aircraft)")).fetchall()}
        if ac_columns:
            for col, stmt in (
                ("current_location", "ALTER TABLE aircraft ADD COLUMN current_location VARCHAR(200) NOT NULL DEFAULT ''"),
                ("total_time", "ALTER TABLE aircraft ADD COLUMN total_time NUMERIC(12, 2) NOT NULL DEFAULT 0"),
                ("total_cycles", "ALTER TABLE aircraft ADD COLUMN total_cycles INTEGER NOT NULL DEFAULT 0"),
            ):
                if col not in ac_columns:
                    connection.execute(text(stmt))

        org_columns = {row[1] for row in connection.execute(text("PRAGMA table_info(organizations)")).fetchall()}
        if org_columns and "independent_inspection_required" not in org_columns:
            connection.execute(
                text(
                    "ALTER TABLE organizations ADD COLUMN independent_inspection_required "
                    "VARCHAR(10) NOT NULL DEFAULT 'true'"
                )
            )

        numbering_columns = {
            row[1] for row in connection.execute(text("PRAGMA table_info(aviopec_numbering_rules)")).fetchall()
        }
        if numbering_columns:
            if "sequence_length" not in numbering_columns:
                connection.execute(
                    text("ALTER TABLE aviopec_numbering_rules ADD COLUMN sequence_length INTEGER NOT NULL DEFAULT 6")
                )
            if "include_facility" not in numbering_columns:
                connection.execute(
                    text(
                        "ALTER TABLE aviopec_numbering_rules ADD COLUMN include_facility "
                        "VARCHAR(10) NOT NULL DEFAULT 'false'"
                    )
                )
            if "facility_token" not in numbering_columns:
                connection.execute(
                    text(
                        "ALTER TABLE aviopec_numbering_rules ADD COLUMN facility_token "
                        "VARCHAR(20) NOT NULL DEFAULT ''"
                    )
                )

        sig_columns = {row[1] for row in connection.execute(text("PRAGMA table_info(ops_signatures)")).fetchall()}
        if sig_columns and "authorization_snapshot" not in sig_columns:
            connection.execute(
                text(
                    "ALTER TABLE ops_signatures ADD COLUMN authorization_snapshot VARCHAR(400) NOT NULL DEFAULT ''"
                )
            )

        ops_tables = {
            row[0]
            for row in connection.execute(text("SELECT name FROM sqlite_master WHERE type='table'")).fetchall()
        }
        if "ops_events" in ops_tables:
            connection.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS ix_ops_events_org_aircraft_time "
                    "ON ops_events (organization_id, aircraft_id, occurred_at)"
                )
            )
            connection.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS ix_ops_events_org_type_time "
                    "ON ops_events (organization_id, event_type, occurred_at)"
                )
            )
        if "ops_findings" in ops_tables:
            connection.execute(
                text("CREATE INDEX IF NOT EXISTS ix_ops_findings_org_status ON ops_findings (organization_id, status)")
            )
            connection.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS ix_ops_findings_org_aircraft "
                    "ON ops_findings (organization_id, aircraft_id)"
                )
            )

        org_columns = {row[1] for row in connection.execute(text("PRAGMA table_info(organizations)")).fetchall()}
        if org_columns and "default_timezone" not in org_columns:
            connection.execute(
                text("ALTER TABLE organizations ADD COLUMN default_timezone VARCHAR(64) NOT NULL DEFAULT 'UTC'")
            )

        numbering_columns = {
            row[1] for row in connection.execute(text("PRAGMA table_info(aviopec_numbering_rules)")).fetchall()
        }
        if numbering_columns:
            if "include_year" not in numbering_columns:
                connection.execute(
                    text(
                        "ALTER TABLE aviopec_numbering_rules ADD COLUMN include_year VARCHAR(10) NOT NULL DEFAULT 'true'"
                    )
                )
            if "include_type" not in numbering_columns:
                connection.execute(
                    text(
                        "ALTER TABLE aviopec_numbering_rules ADD COLUMN include_type VARCHAR(10) NOT NULL DEFAULT 'true'"
                    )
                )
            if "separator" not in numbering_columns:
                connection.execute(
                    text("ALTER TABLE aviopec_numbering_rules ADD COLUMN separator VARCHAR(4) NOT NULL DEFAULT '-'")
                )
            if "type_token_mode" not in numbering_columns:
                connection.execute(
                    text(
                        "ALTER TABLE aviopec_numbering_rules ADD COLUMN type_token_mode VARCHAR(20) NOT NULL DEFAULT 'model'"
                    )
                )
            if "active" not in numbering_columns:
                connection.execute(
                    text("ALTER TABLE aviopec_numbering_rules ADD COLUMN active VARCHAR(10) NOT NULL DEFAULT 'true'")
                )

        finding_columns = {row[1] for row in connection.execute(text("PRAGMA table_info(ops_findings)")).fetchall()}
        if finding_columns:
            if "original_closed_at" not in finding_columns:
                connection.execute(text("ALTER TABLE ops_findings ADD COLUMN original_closed_at DATETIME"))
            if "original_closed_by" not in finding_columns:
                connection.execute(
                    text("ALTER TABLE ops_findings ADD COLUMN original_closed_by VARCHAR(120) NOT NULL DEFAULT ''")
                )
            if "original_closure_statement" not in finding_columns:
                connection.execute(
                    text("ALTER TABLE ops_findings ADD COLUMN original_closure_statement TEXT NOT NULL DEFAULT ''")
                )
            if "reopen_count" not in finding_columns:
                connection.execute(text("ALTER TABLE ops_findings ADD COLUMN reopen_count INTEGER NOT NULL DEFAULT 0"))
            if "reopen_reason" not in finding_columns:
                connection.execute(text("ALTER TABLE ops_findings ADD COLUMN reopen_reason TEXT NOT NULL DEFAULT ''"))
            if "reopened_at" not in finding_columns:
                connection.execute(text("ALTER TABLE ops_findings ADD COLUMN reopened_at DATETIME"))
            if "reopened_by" not in finding_columns:
                connection.execute(
                    text("ALTER TABLE ops_findings ADD COLUMN reopened_by VARCHAR(120) NOT NULL DEFAULT ''")
                )

        auth_columns = {
            row[1] for row in connection.execute(text("PRAGMA table_info(personnel_authorizations)")).fetchall()
        }
        if auth_columns:
            if "notes" not in auth_columns:
                connection.execute(text("ALTER TABLE personnel_authorizations ADD COLUMN notes TEXT NOT NULL DEFAULT ''"))
            if "granted_by_username" not in auth_columns:
                connection.execute(
                    text(
                        "ALTER TABLE personnel_authorizations ADD COLUMN granted_by_username VARCHAR(120) NOT NULL DEFAULT ''"
                    )
                )
            if "facility_id" not in auth_columns:
                connection.execute(text("ALTER TABLE personnel_authorizations ADD COLUMN facility_id VARCHAR(80)"))

        stamp_columns = {
            row[1] for row in connection.execute(text("PRAGMA table_info(digital_stamp_profiles)")).fetchall()
        }
        if stamp_columns and "pin_hash" not in stamp_columns:
            connection.execute(text("ALTER TABLE digital_stamp_profiles ADD COLUMN pin_hash TEXT NOT NULL DEFAULT ''"))

        oem_columns = {
            row[1] for row in connection.execute(text("PRAGMA table_info(oem_manufacturers)")).fetchall()
        }
        if oem_columns:
            for col, statement in (
                ("description", "ALTER TABLE oem_manufacturers ADD COLUMN description TEXT NOT NULL DEFAULT ''"),
                (
                    "integration_status",
                    "ALTER TABLE oem_manufacturers ADD COLUMN integration_status VARCHAR(40) NOT NULL DEFAULT 'CATALOG_ONLY'",
                ),
                ("website_url", "ALTER TABLE oem_manufacturers ADD COLUMN website_url VARCHAR(500) NOT NULL DEFAULT ''"),
                ("fleet_manufacturer_id", "ALTER TABLE oem_manufacturers ADD COLUMN fleet_manufacturer_id VARCHAR(80)"),
                ("products_json", "ALTER TABLE oem_manufacturers ADD COLUMN products_json TEXT NOT NULL DEFAULT '[]'"),
            ):
                if col not in oem_columns:
                    connection.execute(text(statement))
            connection.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS ix_oem_manufacturers_integration_status "
                    "ON oem_manufacturers (integration_status)"
                )
            )
            connection.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS ix_oem_manufacturers_fleet_manufacturer_id "
                    "ON oem_manufacturers (fleet_manufacturer_id)"
                )
            )

        mfa_columns = {
            row[1] for row in connection.execute(text("PRAGMA table_info(platform_mfa_enrollments)")).fetchall()
        }
        if mfa_columns:
            if "totp_cipher" not in mfa_columns:
                connection.execute(
                    text("ALTER TABLE platform_mfa_enrollments ADD COLUMN totp_cipher TEXT NOT NULL DEFAULT ''")
                )
            if "otp_counter" not in mfa_columns:
                connection.execute(
                    text("ALTER TABLE platform_mfa_enrollments ADD COLUMN otp_counter INTEGER NOT NULL DEFAULT 0")
                )
            if "step_up_counter" not in mfa_columns:
                connection.execute(
                    text(
                        "ALTER TABLE platform_mfa_enrollments ADD COLUMN step_up_counter INTEGER NOT NULL DEFAULT 0"
                    )
                )

        for statement in (
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_ops_inspection_one_submitted "
            "ON ops_inspection_cycles (work_item_id) WHERE status = 'SUBMITTED'",
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_ops_signature_work_purpose_rev "
            "ON ops_signatures (work_item_id, purpose, record_revision)",
        ):
            try:
                connection.execute(text(statement))
            except Exception:
                pass
