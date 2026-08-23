# Mercury Enterprise V2.0 (package 16.0.0)

Mercury is a **working, production-oriented source foundation** of the Mercury command platform with simulated operational feeds.

> **Important:** not certified operational aviation/security software. Complete independent validation before real deployment.

## Documentation

| Guide | Description |
|-------|-------------|
| [docs/constitution/MERCURY_AEOS_CONSTITUTION.md](docs/constitution/MERCURY_AEOS_CONSTITUTION.md) | **AEOS Constitution** — master principles for all products |
| [docs/constitution/README.md](docs/constitution/README.md) | Constitution index (engineering, architecture, product, governance) |
| [docs/implementation/MASTER_IMPLEMENTATION_BACKLOG.md](docs/implementation/MASTER_IMPLEMENTATION_BACKLOG.md) | Master epic backlog toward Platform 1.0 RC |
| [docs/engineering/EPIC002_FRONTEND_COMPLETION.md](docs/engineering/EPIC002_FRONTEND_COMPLETION.md) | EPIC-002 Frontend Completion (UX2 + Workspace Engine) |
| [INSTALL.md](INSTALL.md) | Local and container install |
| [DEPLOYMENT.md](DEPLOYMENT.md) | Production Compose / HTTPS deployment |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Runtime topology and modules |
| [DATABASE.md](DATABASE.md) | AVIOPEC operational data model |
| [API.md](API.md) | AVIOPEC REST overlay and finding workflow |
| [PERMISSIONS.md](PERMISSIONS.md) | Aviation role overlay and granular permissions |
| [WORKFLOWS.md](WORKFLOWS.md) | Finding, inspection, sign-off, closure |
| [AVIOPEC_ROADMAP.md](AVIOPEC_ROADMAP.md) | Alpha scope and later modules |
| [docs/PLATFORM_OVERVIEW.md](docs/PLATFORM_OVERVIEW.md) | Program A — shared enterprise platform foundation |
| [docs/architecture/DOMAIN_MODEL.md](docs/architecture/DOMAIN_MODEL.md) | Canonical AEOS domain ownership map |
| [docs/architecture/PRODUCTION_READINESS.md](docs/architecture/PRODUCTION_READINESS.md) | AEOS architecture production readiness report |
| [docs/architecture/UNIVERSAL_DATA_FABRIC.md](docs/architecture/UNIVERSAL_DATA_FABRIC.md) | Program 11 — Universal Data Fabric |
| [docs/architecture/DIGITAL_THREAD.md](docs/architecture/DIGITAL_THREAD.md) | Digital Thread spine |
| [docs/architecture/DIGITAL_PASSPORT.md](docs/architecture/DIGITAL_PASSPORT.md) | Digital Passport model |
| [docs/architecture/AVIATION_DIGITAL_ECOSYSTEM.md](docs/architecture/AVIATION_DIGITAL_ECOSYSTEM.md) | Program 12 — AEOS stakeholder ecosystems |
| [docs/architecture/MERCURY_CONNECT.md](docs/architecture/MERCURY_CONNECT.md) | Mercury Connect integration platform |
| [docs/architecture/MARKETPLACE_ARCHITECTURE.md](docs/architecture/MARKETPLACE_ARCHITECTURE.md) | Program 13 — Digital Marketplace |
| [docs/architecture/NETWORK_ARCHITECTURE.md](docs/architecture/NETWORK_ARCHITECTURE.md) | Program 14 — Aviation Network |
| [docs/architecture/DIGITAL_TWIN_ARCHITECTURE.md](docs/architecture/DIGITAL_TWIN_ARCHITECTURE.md) | Program 15 — Digital Twin |
| [docs/architecture/PLUGINS_ARCHITECTURE.md](docs/architecture/PLUGINS_ARCHITECTURE.md) | Program 16 — Plugin Platform |
| [docs/architecture/EVENT_FABRIC_ARCHITECTURE.md](docs/architecture/EVENT_FABRIC_ARCHITECTURE.md) | Program 17 — Enterprise Event Fabric |
| [docs/ux/UX_REVIEW.md](docs/ux/UX_REVIEW.md) | Task 19 — UX 2.0 review & redesign |
| [docs/ux/DESIGN_SYSTEM.md](docs/ux/DESIGN_SYSTEM.md) | UX 2.0 design system |
| [docs/ux/NAVIGATION.md](docs/ux/NAVIGATION.md) | UX 2.0 navigation & shortcuts |
| [docs/ux/WORKSPACE_ENGINE_ARCHITECTURE.md](docs/ux/WORKSPACE_ENGINE_ARCHITECTURE.md) | Task 27 — object workspace engine |
| [docs/ux/WORKSPACE_ENGINE_NAVIGATION.md](docs/ux/WORKSPACE_ENGINE_NAVIGATION.md) | Object open flows & tab model |
| [SECURITY.md](SECURITY.md) | Authn/z, cookies, headers, secrets |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Branching, tests, PR expectations |
| [ROADMAP.md](ROADMAP.md) | Near-term and deferred work |
| [CHANGELOG.md](CHANGELOG.md) | Release history |
| [docs/OBSERVABILITY.md](docs/OBSERVABILITY.md) | Logs, health, metrics |
| [docs/ORGANIZATIONS.md](docs/ORGANIZATIONS.md) | Multi-tenant org hierarchy & RBAC |
| [docs/FLEET_REGISTRY.md](docs/FLEET_REGISTRY.md) | Aircraft registry & fleet management |
| [docs/AIRCRAFT_CONFIGURATION.md](docs/AIRCRAFT_CONFIGURATION.md) | Components, ATA, install/remove history |
| [docs/PUBLICATIONS.md](docs/PUBLICATIONS.md) | Technical publications metadata & revisions |
| [docs/TECHNICAL_LIBRARY.md](docs/TECHNICAL_LIBRARY.md) | Library browse, search, license-safe storage |
| [docs/PERSONNEL.md](docs/PERSONNEL.md) | Employees, qualifications, authorizations |
| [docs/MAINTENANCE_TASKS.md](docs/MAINTENANCE_TASKS.md) | Maintenance Task Engine (types, lifecycle, library links) |
| [docs/MAINTENANCE_PROGRAM.md](docs/MAINTENANCE_PROGRAM.md) | Maintenance programs & revisions (Sprint 9) |
| [docs/WAREHOUSE.md](docs/WAREHOUSE.md) | Warehouse hierarchy (Program B) |
| [docs/INVENTORY.md](docs/INVENTORY.md) | Stock ledger, FIFO/FEFO, reservations |
| [docs/PART_MASTER.md](docs/PART_MASTER.md) | Logistics part master |
| [docs/SERIALIZED_PARTS.md](docs/SERIALIZED_PARTS.md) | Serialized / lot stock units |
| [docs/ROTABLES.md](docs/ROTABLES.md) | Rotable cycles |
| [docs/TOOLS.md](docs/TOOLS.md) | Tool crib & calibration |
| [docs/PURCHASING.md](docs/PURCHASING.md) | PR → PO → receiving |
| [docs/VENDORS.md](docs/VENDORS.md) | Vendor master |
| [docs/BARCODE_RFID.md](docs/BARCODE_RFID.md) | Scan / identifiers |
| [docs/MATERIAL_PLANNING.md](docs/MATERIAL_PLANNING.md) | Planning ↔ logistics bridge |
| [docs/MPD.md](docs/MPD.md) | Maintenance Planning Document tasks |
| [docs/FORECAST_ENGINE.md](docs/FORECAST_ENGINE.md) | Forecast & due-list engine |
| [docs/PLANNING_DASHBOARD.md](docs/PLANNING_DASHBOARD.md) | Planner dashboard |
| [docs/AD_MANAGEMENT.md](docs/AD_MANAGEMENT.md) | Airworthiness directives |
| [docs/SERVICE_BULLETINS.md](docs/SERVICE_BULLETINS.md) | Service bulletins |
| [docs/ENGINEERING_ORDERS.md](docs/ENGINEERING_ORDERS.md) | Engineering orders |
| [docs/MEL_CDL.md](docs/MEL_CDL.md) | MEL / CDL dispatch items |
| [docs/DEFERRED_DEFECTS.md](docs/DEFERRED_DEFECTS.md) | Deferred defects |
| [docs/AIRCRAFT_STATUS.md](docs/AIRCRAFT_STATUS.md) | Utilization & traffic lights |
| [docs/HANGAR_PLANNING.md](docs/HANGAR_PLANNING.md) | Hangar / bay planning |
| [docs/WORKFORCE_PLANNING.md](docs/WORKFORCE_PLANNING.md) | Workforce planning lines |
| [docs/WORK_PACKAGES.md](docs/WORK_PACKAGES.md) | Work packages (aircraft visit containers) |
| [docs/WORK_ORDERS.md](docs/WORK_ORDERS.md) | Work packages & work orders (Sprint 8) |
| [docs/JOB_CARDS.md](docs/JOB_CARDS.md) | Job cards & validated execution statuses |
| [docs/TECHNICIAN_WORKFLOW.md](docs/TECHNICIAN_WORKFLOW.md) | Technician hangar execution path |
| [docs/ACA_RELEASE.md](docs/ACA_RELEASE.md) | ACA release gates & logbook effects |
| [docs/MAINTENANCE_EXECUTION.md](docs/MAINTENANCE_EXECUTION.md) | End-to-end MRO execution workflow |
| [docs/MAINTENANCE_CERTIFICATION.md](docs/MAINTENANCE_CERTIFICATION.md) | Critical tasks & certification chain |
| [docs/CERTIFICATION.md](docs/CERTIFICATION.md) | Certification index (aliases maintenance certification) |
| [docs/LOGBOOK.md](docs/LOGBOOK.md) | Logbook index (aliases technical logbook) |
| [docs/DIGITAL_SIGNATURES.md](docs/DIGITAL_SIGNATURES.md) | Immutable e-signatures / stamps |
| [docs/TECHNICAL_LOGBOOK.md](docs/TECHNICAL_LOGBOOK.md) | Digital technical logbook |
| [docs/RBAC.md](docs/RBAC.md) | Roles, personas, permissions |
| [docs/security/HTTPS.md](docs/security/HTTPS.md) | TLS / Let's Encrypt |
| [docs/security/EPIC009_RC_NOTES.md](docs/security/EPIC009_RC_NOTES.md) | EPIC-009 sessions, API key, tenant isolation, deferred SSO |
| [docs/engineering/TENANT_ISOLATION.md](docs/engineering/TENANT_ISOLATION.md) | RC1 Blocker 02 — tenant isolation |
| [docs/engineering/APPROVAL_PERSISTENCE.md](docs/engineering/APPROVAL_PERSISTENCE.md) | RC1 Blocker 03 — approval persistence |
| [docs/engineering/API_DOCUMENTATION.md](docs/engineering/API_DOCUMENTATION.md) | RC1 — OpenAPI / Swagger UI / ReDoc |
| [SECURITY.md](SECURITY.md) | Security posture summary |
| [docs/engineering/CI.md](docs/engineering/CI.md) | CI layout (parent git root) |
| [docs/engineering/EPIC001_PLATFORM_HARDENING.md](docs/engineering/EPIC001_PLATFORM_HARDENING.md) | EPIC-001 hardening notes |
| [docs/engineering/EPIC003_BACKEND_COMPLETION.md](docs/engineering/EPIC003_BACKEND_COMPLETION.md) | EPIC-003 authz, CRUD, OpenAPI |
| [docs/architecture/EVENT_OWNERSHIP_MATRIX.md](docs/architecture/EVENT_OWNERSHIP_MATRIX.md) | Framework / Fabric / Thread ownership |

## Fastest Windows start (SQLite development)

1. Copy `.env.example` to `.env` and set `MERCURY_AUTH_PASSWORD` to a unique secret (not a demo/default value).
2. `STOP_MERCURY.bat` if needed, then `CHECK_SYSTEM.bat`, then `START_ALL.bat`.
3. Open `http://localhost:3000` and sign in with your configured operator password.
4. API docs: `http://127.0.0.1:8000/docs` (local dual-process; `config.local.js` points the UI at `:8000`).

### AVIOPEC Alpha demo

Switch organization to **AVIOPEC Demo Aviation** (or sign in as an AVIOPEC operator). Password is `MERCURY_AUTH_PASSWORD`.

| Operator | Job |
|----------|-----|
| `aviopec-supervisor` | Assign / close findings |
| `aviopec-tech` | Work, references, sign-off |
| `aviopec-inspector` | Accept / reject inspection |
| `aviopec-admin` | Platform admin (switch org to `org-aviopec-demo`) |

Aircraft: Challenger 3500 **C-GAVP** / MSN 20999 at YUL Maintenance Centre.

Tests: `cd backend && python -m pytest tests/test_aviopec_alpha.py tests/test_aviopec_foundation.py -q`

## Container start (PostgreSQL)

```powershell
copy .env.example .env
# Set MERCURY_AUTH_PASSWORD (required) and DATABASE_URL
docker compose up --build
```

Open `http://localhost:3000` (NGINX proxies `/api` and WebSocket).

Postgres migrations: Compose backend entrypoint runs `alembic upgrade head` automatically. Manual: `cd backend; alembic upgrade head`. Pooling: `MERCURY_DB_POOL_SIZE` / `MERCURY_DB_MAX_OVERFLOW` / `MERCURY_DB_POOL_RECYCLE` (Postgres only). See [docs/engineering/POSTGRESQL_MIGRATIONS.md](docs/engineering/POSTGRESQL_MIGRATIONS.md).

## Production HTTPS

```bash
# Set DOMAIN, HTTPS_ENABLED, LETSENCRYPT_EMAIL, JWT_SECRET, COOKIE_SECRET, MERCURY_AUTH_PASSWORD
# Internet-facing owner checklist: docs/pilot/OWNER_HANDOFF.md
sh deploy/init-letsencrypt.sh
docker compose --profile production -f docker-compose.yml -f docker-compose.production.yml up --build -d
```

See [docs/pilot/OWNER_HANDOFF.md](docs/pilot/OWNER_HANDOFF.md), [DEPLOYMENT.md](DEPLOYMENT.md), and [docs/security/HTTPS.md](docs/security/HTTPS.md).

## Version identity

| Field | Value |
|-------|--------|
| Product | Mercury Enterprise V2.0 |
| Package / API (`MERCURY_VERSION`) | 16.0.0 |
| Security sprint | v0.9.1 (HTTPS / hardening) |
| Observability sprint | v0.9.2 (logs / metrics / admin / backup) |

See [docs/RELEASE_NOTES_v2.0.md](docs/RELEASE_NOTES_v2.0.md) and [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md).
