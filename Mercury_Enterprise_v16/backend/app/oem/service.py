"""OEM manufacturer registry and tenant-scoped workspace relationships."""

from __future__ import annotations

import json
from datetime import datetime
from urllib.parse import urlparse

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..findings.models import Finding, TechnicalReference, WorkItem
from ..fleet.models import Aircraft, AircraftModel, Manufacturer, Registration
from ..fleet.repository import FleetRepository
from ..platform.audit_engine import AuditEngine
from ..publications.models import Publication
from ..publications.repository import PublicationRepository
from ..publications.schemas import PublicationUpdate
from ..publications.service import PublicationService
from ..shared import clamp_page
from .models import OemManufacturer, OemSupportResource
from .schemas import (
    LinkReferenceIn,
    ManufacturerOut,
    OemProductOut,
    OemReferenceOut,
    OemReferencesOut,
    OemRelatedAircraftOut,
    OemRelatedFindingOut,
    OemWorkItemOut,
    OemWorkOrderOut,
    SupportResourceCreate,
    SupportResourceOut,
)

INTEGRATION_STATUSES = frozenset(
    {
        "NOT_CONFIGURED",
        "CATALOG_ONLY",
        "INTERNAL_REFERENCES",
        "MANUAL_SUPPORT",
        "API_READY",
        "CONNECTED",
    }
)
OPEN_FINDING_STATUSES = frozenset(
    {"OPEN", "ASSIGNED", "IN_WORK", "AWAITING_INSPECTION", "REJECTED", "REWORK", "REOPENED"}
)
DOMAIN_BY_CATEGORY = {
    "airframe": "airframe",
    "rotorcraft": "rotorcraft",
    "helicopter": "rotorcraft",
    "engine": "engine",
    "avionics": "avionics",
    "systems": "components",
    "components": "components",
    "other": "other",
}
# Catalog filters classify what a manufacturer produces. Stored `category` stays a primary bucket.
FILTER_TO_CLASSIFICATION = {
    "aircraft": "aircraft",
    "airframe": "aircraft",  # legacy query alias; does not include rotorcraft
    "rotorcraft": "rotorcraft",
    "helicopter": "rotorcraft",
    "engine": "engine",
    "engines": "engine",
    "avionics": "avionics",
    "components": "systems",
    "systems": "systems",
    "systems_components": "systems",
}
CLASSIFICATION_LABELS = {
    "aircraft": "Aircraft",
    "rotorcraft": "Rotorcraft",
    "engine": "Engines",
    "avionics": "Avionics",
    "systems": "Systems & Components",
}
CLASSIFICATIONS_BY_CODE: dict[str, tuple[str, ...]] = {
    "bombardier": ("aircraft",),
    "airbus": ("aircraft",),
    "boeing": ("aircraft",),
    "embraer": ("aircraft",),
    "atr": ("aircraft",),
    "textron": ("aircraft",),
    "gulfstream": ("aircraft",),
    "bell": ("rotorcraft",),
    "pratt_whitney": ("engine",),
    "rolls_royce": ("engine",),
    "ge_aerospace": ("engine", "systems"),
    "honeywell": ("avionics", "engine", "systems"),
    "collins": ("avionics", "systems"),
    "garmin": ("avionics",),
    "thales": ("avionics",),
    "safran": ("engine", "systems"),
}
MANUFACTURER_TYPE_BY_CODE = {
    "bombardier": "Aircraft Manufacturer",
    "airbus": "Aircraft Manufacturer",
    "boeing": "Aircraft Manufacturer",
    "embraer": "Aircraft Manufacturer",
    "atr": "Aircraft Manufacturer",
    "textron": "Aircraft Manufacturer",
    "gulfstream": "Aircraft Manufacturer",
    "bell": "Rotorcraft Manufacturer",
    "pratt_whitney": "Engine Manufacturer",
    "rolls_royce": "Engine Manufacturer",
    "ge_aerospace": "Engine / Aerospace Systems Manufacturer",
    "honeywell": "Aerospace Systems Manufacturer",
    "collins": "Aerospace Systems Manufacturer",
    "garmin": "Avionics Manufacturer",
    "thales": "Avionics Manufacturer",
    "safran": "Aerospace Systems Manufacturer",
}
PRODUCT_FOCUS_BY_CODE = {
    "bombardier": "Business Aircraft",
    "gulfstream": "Business Aircraft",
    "bell": "Helicopters / Rotorcraft",
    "honeywell": "Avionics / Engines / Systems",
    "collins": "Avionics / Systems",
    "safran": "Engines / Equipment / Systems",
}
FLEET_HINTS = {
    "bombardier": ("mfr-bombardier", "BBD", "Bombardier"),
    "airbus": ("mfr-airbus", "AIRBUS", "Airbus"),
    "boeing": ("mfr-boeing", "BOEING", "Boeing"),
    "embraer": ("Embraer",),
    "atr": ("ATR",),
    "bell": ("Bell", "BELL"),
    "gulfstream": ("Gulfstream", "Gulfstream Aerospace", "GAC"),
    "honeywell": ("Honeywell",),
    "collins": ("Collins Aerospace", "Collins"),
    "garmin": ("Garmin",),
    "safran": ("Safran",),
    "ge_aerospace": ("GE Aerospace", "GE"),
    "pratt_whitney": ("Pratt & Whitney",),
    "rolls_royce": ("Rolls-Royce",),
}

# Public product-family names only. Not manuals or proprietary technical data.
PRODUCTS_BY_CODE: dict[str, list[dict[str, str]]] = {
    "bombardier": [
        {"kind": "aircraft", "name": "Challenger", "group": "Aircraft"},
        {"kind": "aircraft", "name": "Global", "group": "Aircraft"},
        {"kind": "aircraft", "name": "CRJ", "group": "Aircraft"},
    ],
    "airbus": [
        {"kind": "aircraft", "name": "A220", "group": "Aircraft"},
        {"kind": "aircraft", "name": "A320 Family", "group": "Aircraft"},
        {"kind": "aircraft", "name": "A330", "group": "Aircraft"},
    ],
    "boeing": [
        {"kind": "aircraft", "name": "737", "group": "Aircraft"},
        {"kind": "aircraft", "name": "777", "group": "Aircraft"},
        {"kind": "aircraft", "name": "787", "group": "Aircraft"},
    ],
    "embraer": [
        {"kind": "aircraft", "name": "E-Jet", "group": "Aircraft"},
        {"kind": "aircraft", "name": "Phenom", "group": "Aircraft"},
    ],
    "atr": [{"kind": "aircraft", "name": "ATR 42/72", "group": "Aircraft"}],
    "textron": [
        {"kind": "aircraft", "name": "Citation", "group": "Aircraft"},
        {"kind": "aircraft", "name": "King Air", "group": "Aircraft"},
    ],
    "bell": [
        {"kind": "rotorcraft", "name": "Bell 407", "group": "Helicopter"},
        {"kind": "rotorcraft", "name": "Bell 412", "group": "Helicopter"},
        {"kind": "rotorcraft", "name": "Bell 429", "group": "Helicopter"},
        {"kind": "rotorcraft", "name": "Bell 505", "group": "Helicopter"},
    ],
    "gulfstream": [
        {"kind": "aircraft", "name": "G280", "group": "Business aircraft"},
        {"kind": "aircraft", "name": "G500 / G600", "group": "Business aircraft"},
        {"kind": "aircraft", "name": "G650 / G700", "group": "Business aircraft"},
    ],
    "pratt_whitney": [{"kind": "engine", "name": "PW800 family", "group": "Engines"}],
    "ge_aerospace": [
        {"kind": "engine", "name": "CFM / GE turbofan families", "group": "Engines"},
        {"kind": "systems", "name": "Aerospace systems", "group": "Systems"},
    ],
    "rolls_royce": [{"kind": "engine", "name": "Pearl / BR700 families", "group": "Engines"}],
    "honeywell": [
        {"kind": "avionics", "name": "Primus Epic", "group": "Avionics"},
        {"kind": "avionics", "name": "IntuVue radar family", "group": "Avionics"},
        {"kind": "engine", "name": "TFE731 / HTF families", "group": "Engines"},
        {"kind": "systems", "name": "Aircraft systems", "group": "Systems"},
    ],
    "collins": [
        {"kind": "avionics", "name": "Pro Line Fusion", "group": "Avionics"},
        {"kind": "avionics", "name": "Pro Line 21", "group": "Avionics"},
        {"kind": "systems", "name": "Cabin and aircraft systems", "group": "Systems"},
    ],
    "garmin": [{"kind": "avionics", "name": "G3000 / G5000 families", "group": "Avionics"}],
    "safran": [
        {"kind": "engine", "name": "CFM / powerplant families", "group": "Engines"},
        {"kind": "systems", "name": "Landing gear / nacelle systems", "group": "Equipment"},
        {"kind": "systems", "name": "Aircraft equipment and systems", "group": "Systems"},
    ],
    "thales": [{"kind": "avionics", "name": "Integrated avionics suites", "group": "Avionics"}],
}

DESCRIPTIONS = {
    "bombardier": "Aircraft manufacturer of business and regional aircraft families.",
    "airbus": "Aircraft manufacturer of commercial aircraft families.",
    "boeing": "Aircraft manufacturer of commercial aircraft families.",
    "embraer": "Aircraft manufacturer of commercial and executive aircraft families.",
    "atr": "Aircraft manufacturer of regional turboprop aircraft.",
    "textron": "Aircraft manufacturer of business and utility aircraft.",
    "bell": "Rotorcraft manufacturer of helicopter families.",
    "gulfstream": "Aircraft manufacturer of business aircraft families.",
    "pratt_whitney": "Engine manufacturer.",
    "ge_aerospace": "Engine and aerospace systems manufacturer.",
    "rolls_royce": "Engine manufacturer.",
    "honeywell": "Aerospace systems manufacturer covering avionics, engines, and systems.",
    "collins": "Aerospace systems manufacturer covering avionics and systems.",
    "garmin": "Avionics manufacturer.",
    "safran": "Aerospace systems manufacturer covering engines, equipment, and systems.",
    "thales": "Avionics manufacturer.",
}

SEED_OEMS = [
    # Stored category is a primary bucket. Catalog chips filter by classifications.
    ("bombardier", "Bombardier", "airframe", "CA"),
    ("airbus", "Airbus", "airframe", "EU"),
    ("boeing", "Boeing", "airframe", "US"),
    ("embraer", "Embraer", "airframe", "BR"),
    ("atr", "ATR", "airframe", "FR"),
    ("textron", "Textron Aviation", "airframe", "US"),
    ("bell", "Bell", "rotorcraft", "US"),
    ("gulfstream", "Gulfstream Aerospace", "airframe", "US"),
    ("pratt_whitney", "Pratt & Whitney", "engine", "US"),
    ("ge_aerospace", "GE Aerospace", "engine", "US"),
    ("rolls_royce", "Rolls-Royce", "engine", "UK"),
    ("honeywell", "Honeywell", "avionics", "US"),
    ("safran", "Safran", "systems", "FR"),
    ("collins", "Collins Aerospace", "avionics", "US"),
    ("thales", "Thales", "avionics", "FR"),
    ("garmin", "Garmin", "avionics", "US"),
]


def _utcnow() -> datetime:
    return datetime.utcnow()


def _org_id(session: dict) -> str:
    return str(session.get("organization_id") or "").strip()


def supported_domain(category: str) -> str:
    return DOMAIN_BY_CATEGORY.get((category or "").strip().lower(), "other")


def classifications_for(code: str, category: str | None = None) -> list[str]:
    mapped = CLASSIFICATIONS_BY_CODE.get((code or "").strip().lower())
    if mapped:
        return list(mapped)
    domain = supported_domain(category or "")
    if domain == "airframe":
        return ["aircraft"]
    if domain in {"components", "systems"}:
        return ["systems"]
    if domain == "helicopter":
        return ["rotorcraft"]
    if domain in {"rotorcraft", "engine", "avionics"}:
        return [domain]
    return []


def manufacturer_type_for(code: str, classifications: list[str] | None = None) -> str:
    mapped = MANUFACTURER_TYPE_BY_CODE.get((code or "").strip().lower())
    if mapped:
        return mapped
    classes = list(classifications or [])
    if classes == ["aircraft"]:
        return "Aircraft Manufacturer"
    if classes == ["rotorcraft"]:
        return "Rotorcraft Manufacturer"
    if classes == ["engine"]:
        return "Engine Manufacturer"
    if classes == ["avionics"]:
        return "Avionics Manufacturer"
    if "engine" in classes and "systems" in classes:
        return "Engine / Aerospace Systems Manufacturer"
    if "systems" in classes:
        return "Aerospace Systems Manufacturer"
    return "Manufacturer"


def product_focus_for(code: str) -> str:
    return PRODUCT_FOCUS_BY_CODE.get((code or "").strip().lower(), "")


def manufacturer_search_hay(row: OemManufacturer, classifications: list[str]) -> str:
    labels = " ".join(CLASSIFICATION_LABELS.get(item, item) for item in classifications)
    return " ".join(
        [
            row.name or "",
            row.code or "",
            row.category or "",
            getattr(row, "description", "") or "",
            getattr(row, "products_json", "") or "",
            getattr(row, "integration_status", "") or "",
            manufacturer_type_for(row.code, classifications),
            product_focus_for(row.code),
            " ".join(classifications),
            labels,
        ]
    )


def normalize_integration_status(value: str | None) -> str:
    raw = (value or "CATALOG_ONLY").strip().upper() or "CATALOG_ONLY"
    if raw == "CONNECTED":
        # Never advertise a live OEM API unless a real connector exists.
        return "CATALOG_ONLY"
    if raw not in INTEGRATION_STATUSES:
        return "CATALOG_ONLY"
    return raw


def sanitize_http_url(value: str) -> str:
    raw = (value or "").strip()
    if not raw:
        return ""
    parsed = urlparse(raw)
    if parsed.scheme not in {"http", "https"}:
        raise HTTPException(status_code=400, detail="Only http(s) URLs are allowed")
    if parsed.username or parsed.password:
        raise HTTPException(status_code=400, detail="Credentials in URLs are not allowed")
    if not parsed.netloc:
        raise HTTPException(status_code=400, detail="URL host is required")
    return raw


def parse_products(raw: str | None) -> list[OemProductOut]:
    try:
        data = json.loads(raw or "[]")
    except json.JSONDecodeError:
        return []
    if not isinstance(data, list):
        return []
    out: list[OemProductOut] = []
    for item in data:
        if isinstance(item, str) and item.strip():
            out.append(OemProductOut(kind="other", name=item.strip(), group=""))
            continue
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        if not name:
            continue
        out.append(
            OemProductOut(
                kind=str(item.get("kind") or "other").strip() or "other",
                name=name,
                group=str(item.get("group") or "").strip(),
            )
        )
    return out


class OemService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.audit = AuditEngine(db)
        self.fleet = FleetRepository(db)
        self.publications = PublicationRepository(db)

    def seed(self) -> int:
        created = 0
        changed = False
        for code, name, category, country in SEED_OEMS:
            row = self.db.scalars(select(OemManufacturer).where(OemManufacturer.code == code)).first()
            fleet_id = self._resolve_fleet_manufacturer(code, name)
            integration = "INTERNAL_REFERENCES" if fleet_id else "CATALOG_ONLY"
            products = json.dumps(PRODUCTS_BY_CODE.get(code, []))
            description = DESCRIPTIONS.get(code, "Manufacturer catalog entry for AVIOPEC internal use.")
            if row is None:
                self.db.add(
                    OemManufacturer(
                        code=code,
                        name=name,
                        category=category,
                        country_code=country,
                        portal_status="catalog",
                        capabilities_json=json.dumps(
                            ["products", "publications", "service_bulletins", "training", "marketplace", "support"]
                        ),
                        ai_metadata_json=json.dumps(
                            {"domain": "oem", "manufacturer": code, "searchable": True, "embedding_ready": False}
                        ),
                        description=description,
                        integration_status=integration,
                        website_url="",
                        fleet_manufacturer_id=fleet_id,
                        products_json=products,
                    )
                )
                created += 1
                changed = True
                continue
            row.name = name
            row.category = category
            row.country_code = country or row.country_code
            row.portal_status = "catalog"
            row.description = description
            row.products_json = products
            current_status = normalize_integration_status(getattr(row, "integration_status", None))
            if current_status in {"", "NOT_CONFIGURED", "CATALOG_ONLY"} or current_status == "CONNECTED":
                row.integration_status = integration
            if not getattr(row, "fleet_manufacturer_id", None) and fleet_id:
                row.fleet_manufacturer_id = fleet_id
            row.updated_at = _utcnow()
            changed = True
        if changed:
            self.db.commit()
        return created

    def _resolve_fleet_manufacturer(self, code: str, name: str) -> str | None:
        for hint in FLEET_HINTS.get(code, ()):
            row = self.fleet.get_manufacturer(hint) or self.fleet.get_manufacturer_by_code(hint)
            if row is not None:
                return row.id
        by_name = self.db.scalar(select(Manufacturer).where(Manufacturer.name == name))
        return by_name.id if by_name is not None else None

    def list(
        self,
        *,
        category: str | None = None,
        integration_status: str | None = None,
        q: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[OemManufacturer]:
        lim, off = clamp_page(limit, offset)
        stmt = select(OemManufacturer).where(
            OemManufacturer.deleted_at.is_(None), OemManufacturer.status == "active"
        )
        if integration_status:
            status = (integration_status or "").strip().upper()
            if status == "CONNECTED":
                stmt = stmt.where(OemManufacturer.integration_status == "CONNECTED")
            elif status in INTEGRATION_STATUSES:
                stmt = stmt.where(OemManufacturer.integration_status == status)
        rows = list(self.db.scalars(stmt.order_by(OemManufacturer.name)).all())
        class_key = FILTER_TO_CLASSIFICATION.get((category or "").strip().lower())
        needle = (q or "").strip().lower()
        matched: list[OemManufacturer] = []
        for row in rows:
            classes = classifications_for(row.code, row.category)
            if class_key and class_key not in classes:
                continue
            if needle and needle not in manufacturer_search_hay(row, classes).lower():
                continue
            matched.append(row)
        return matched[off : off + lim]

    def get(self, code: str) -> OemManufacturer:
        key = (code or "").strip().lower()
        row = self.db.scalars(
            select(OemManufacturer).where(
                OemManufacturer.code == key, OemManufacturer.deleted_at.is_(None)
            )
        ).first()
        if row is None:
            raise HTTPException(status_code=404, detail="Manufacturer not found")
        return row

    def manufacturer_out(self, row: OemManufacturer) -> ManufacturerOut:
        integration = normalize_integration_status(getattr(row, "integration_status", None))
        classes = classifications_for(row.code, row.category)
        return ManufacturerOut(
            id=row.id,
            code=row.code,
            slug=row.code,
            name=row.name,
            category=row.category,
            country_code=row.country_code or "",
            country=row.country_code or "",
            supported_domain=supported_domain(row.category),
            portal_status=row.portal_status or "catalog",
            capabilities_json=row.capabilities_json or "[]",
            ai_metadata_json=row.ai_metadata_json or "{}",
            description=getattr(row, "description", "") or "",
            integration_status=integration,
            website_url=getattr(row, "website_url", "") or "",
            fleet_manufacturer_id=getattr(row, "fleet_manufacturer_id", None),
            products=parse_products(getattr(row, "products_json", None)),
            classifications=classes,
            manufacturer_type=manufacturer_type_for(row.code, classes),
            product_focus=product_focus_for(row.code),
            status=row.status,
            created_at=row.created_at,
            updated_at=getattr(row, "updated_at", None),
        )

    def related_aircraft(self, code: str, session: dict) -> list[OemRelatedAircraftOut]:
        oem = self.get(code)
        org_id = _org_id(session)
        fleet_id = getattr(oem, "fleet_manufacturer_id", None)
        if not org_id or not fleet_id:
            return []
        rows = list(
            self.db.scalars(
                select(Aircraft)
                .join(AircraftModel, Aircraft.model_id == AircraftModel.id)
                .where(Aircraft.organization_id == org_id, AircraftModel.manufacturer_id == fleet_id)
                .order_by(Aircraft.serial_number)
                .limit(200)
            ).all()
        )
        return [self._aircraft_out(row) for row in rows]

    def related_findings(self, code: str, session: dict) -> list[OemRelatedFindingOut]:
        org_id = _org_id(session)
        aircraft = self.related_aircraft(code, session)
        ids = [row.id for row in aircraft]
        if not org_id or not ids:
            return []
        rows = list(
            self.db.scalars(
                select(Finding)
                .where(Finding.organization_id == org_id, Finding.aircraft_id.in_(ids))
                .order_by(Finding.created_at.desc())
                .limit(200)
            ).all()
        )
        registration_by_ac = {row.id: row.registration for row in aircraft}
        out: list[OemRelatedFindingOut] = []
        for row in rows:
            number = getattr(row, "finding_number", None) or getattr(row, "finding_number", "") or row.id
            ata = getattr(row, "ata_chapter", None) or getattr(row, "ata_chapter", "") or ""
            out.append(
                OemRelatedFindingOut(
                    id=row.id,
                    finding_number=str(number),
                    title=row.title or "",
                    status=row.status or "",
                    aircraft_id=row.aircraft_id,
                    registration=registration_by_ac.get(row.aircraft_id, ""),
                    ata_chapter=str(ata),
                    priority=getattr(row, "priority", "") or "",
                )
            )
        return out

    def related_work_items(self, code: str, session: dict) -> list[OemWorkItemOut]:
        org_id = _org_id(session)
        findings = self.related_findings(code, session)
        finding_ids = [row.id for row in findings]
        if not org_id or not finding_ids:
            return []
        rows = list(
            self.db.scalars(
                select(WorkItem)
                .where(WorkItem.organization_id == org_id, WorkItem.finding_id.in_(finding_ids))
                .order_by(WorkItem.created_at.desc())
                .limit(200)
            ).all()
        )
        finding_by_id = {row.id: row for row in findings}
        return [
            OemWorkItemOut(
                id=row.id,
                title=row.title or "",
                status=row.status or "",
                finding_id=row.finding_id,
                finding_number=finding_by_id.get(row.finding_id).finding_number if finding_by_id.get(row.finding_id) else "",
                aircraft_id=finding_by_id.get(row.finding_id).aircraft_id if finding_by_id.get(row.finding_id) else "",
            )
            for row in rows
        ]

    def related_work_orders(self, code: str, session: dict) -> list[OemWorkOrderOut]:
        org_id = _org_id(session)
        aircraft = self.related_aircraft(code, session)
        ids = [row.id for row in aircraft]
        if not org_id or not ids:
            return []
        try:
            from ..work_orders.models import WorkOrder
        except Exception:
            return []
        rows = list(
            self.db.scalars(
                select(WorkOrder)
                .where(
                    WorkOrder.organization_id == org_id,
                    WorkOrder.aircraft_id.in_(ids),
                )
                .order_by(WorkOrder.created_at.desc())
                .limit(100)
            ).all()
        )
        registration_by_ac = {row.id: row.registration for row in aircraft}
        return [
            OemWorkOrderOut(
                id=row.id,
                wo_number=getattr(row, "wo_number", "") or row.id,
                title=row.title or "",
                status=row.status or "",
                aircraft_id=row.aircraft_id,
                registration=registration_by_ac.get(row.aircraft_id, ""),
            )
            for row in rows
        ]

    def related_references(self, code: str, session: dict) -> OemReferencesOut:
        oem = self.get(code)
        org_id = _org_id(session)
        publications: list[OemReferenceOut] = []
        citations: list[OemReferenceOut] = []
        fleet_id = getattr(oem, "fleet_manufacturer_id", None)
        if org_id and fleet_id:
            pubs = self.publications.list_publications(
                organization_id=org_id,
                manufacturer_id=fleet_id,
                active_only=True,
                limit=100,
            )
            for pub in pubs:
                publications.append(
                    OemReferenceOut(
                        id=pub.id,
                        source="publication",
                        category=pub.publication_code or "",
                        title=pub.title or "",
                        document_number=pub.publication_number or "",
                        revision="",
                        publication_id=pub.id,
                    )
                )
        findings = self.related_findings(code, session)
        finding_ids = [row.id for row in findings]
        if org_id and finding_ids:
            refs = list(
                self.db.scalars(
                    select(TechnicalReference).where(
                        TechnicalReference.organization_id == org_id,
                        TechnicalReference.finding_id.in_(finding_ids),
                    )
                ).all()
            )
            finding_by_id = {row.id: row for row in findings}
            for ref in refs:
                linked = finding_by_id.get(ref.finding_id or "")
                citations.append(
                    OemReferenceOut(
                        id=ref.id,
                        source="operational_citation",
                        category=ref.reference_type or "",
                        title=ref.title or ref.document_number or "Citation",
                        document_number=ref.document_number or "",
                        revision=ref.revision or "",
                        finding_id=ref.finding_id,
                        aircraft_id=linked.aircraft_id if linked else None,
                    )
                )
        return OemReferencesOut(publications=publications, operational_citations=citations)

    def link_publication(self, code: str, payload: LinkReferenceIn, session: dict) -> OemReferenceOut:
        oem = self.get(code)
        fleet_id = getattr(oem, "fleet_manufacturer_id", None)
        if not fleet_id:
            raise HTTPException(
                status_code=400,
                detail="Manufacturer is not linked to a fleet catalog entry",
            )
        org_id = _org_id(session)
        publication_id = (payload.publication_id or "").strip()
        if not publication_id:
            raise HTTPException(status_code=400, detail="publication_id is required")
        pub = self.db.get(Publication, publication_id)
        if pub is None or pub.organization_id != org_id:
            raise HTTPException(status_code=404, detail="Publication not found")
        if pub.manufacturer_id and pub.manufacturer_id != fleet_id:
            raise HTTPException(status_code=409, detail="Publication is already linked to another manufacturer")
        updated = PublicationService(self.db).update_publication(
            publication_id,
            PublicationUpdate(manufacturer_id=fleet_id),
            username=str(session.get("operator") or ""),
            session_role=str(session.get("role") or ""),
            session_org_id=org_id,
        )
        return OemReferenceOut(
            id=updated.id,
            source="publication",
            category=updated.publication_code or "",
            title=updated.title or "",
            document_number=updated.publication_number or "",
            revision=updated.current_revision_number or "",
            publication_id=updated.id,
        )

    def list_support(self, code: str, session: dict) -> list[SupportResourceOut]:
        self.get(code)
        org_id = _org_id(session)
        if not org_id:
            return []
        rows = list(
            self.db.scalars(
                select(OemSupportResource)
                .where(
                    OemSupportResource.organization_id == org_id,
                    OemSupportResource.oem_code == code.strip().lower(),
                    OemSupportResource.status != "deleted",
                )
                .order_by(OemSupportResource.created_at.desc())
            ).all()
        )
        return [SupportResourceOut.model_validate(row) for row in rows]

    def create_support(self, code: str, payload: SupportResourceCreate, session: dict) -> SupportResourceOut:
        oem = self.get(code)
        org_id = _org_id(session)
        if not org_id:
            raise HTTPException(status_code=400, detail="Organization context is required")
        url = sanitize_http_url(payload.internal_url)
        row = OemSupportResource(
            organization_id=org_id,
            oem_code=oem.code,
            support_type=(payload.support_type or "internal").strip() or "internal",
            contact_label=(payload.contact_label or "").strip(),
            account_ref=(payload.account_ref or "").strip(),
            notes=(payload.notes or "").strip(),
            internal_url=url,
            status=(payload.status or "active").strip() or "active",
            created_by=str(session.get("operator") or ""),
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return SupportResourceOut.model_validate(row)

    def _aircraft_out(self, row: Aircraft) -> OemRelatedAircraftOut:
        current = self.fleet.get_current_registration(row.id)
        mark = ""
        if current is not None:
            mark = getattr(current, "registration_mark", None) or getattr(current, "registration_mark", "") or ""
        model = self.fleet.get_model(row.model_id) if row.model_id else None
        manufacturer = self.fleet.get_manufacturer(model.manufacturer_id) if model else None
        serial = getattr(row, "serial_number", None) or getattr(row, "serial_number", "") or ""
        status_code = getattr(row, "status_code", None) or getattr(row, "status_code", "") or row.status
        return OemRelatedAircraftOut(
            id=row.id,
            registration=str(mark) or row.id,
            model=model.name if model else "",
            manufacturer=manufacturer.name if manufacturer else "",
            status_code=str(status_code),
            serial_number=str(serial),
        )
