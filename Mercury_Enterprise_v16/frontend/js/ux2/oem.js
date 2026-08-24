import { esc, toast } from "../utils.js";
import { getSessionStatus } from "../api.js";
import { listify, softGet, softMutate } from "./api.js";

const OPEN_FINDING = new Set([
  "OPEN",
  "ASSIGNED",
  "IN_WORK",
  "AWAITING_INSPECTION",
  "REJECTED",
  "REWORK",
  "REOPENED",
]);

const CLASSIFICATION_LABEL = {
  aircraft: "Aircraft",
  rotorcraft: "Rotorcraft",
  engine: "Engines",
  avionics: "Avionics",
  systems: "Systems & Components",
};

const MANUFACTURER_TYPE_FALLBACK = {
  airframe: "Aircraft Manufacturer",
  aircraft: "Aircraft Manufacturer",
  rotorcraft: "Rotorcraft Manufacturer",
  helicopter: "Rotorcraft Manufacturer",
  engine: "Engine Manufacturer",
  engines: "Engine Manufacturer",
  avionics: "Avionics Manufacturer",
  components: "Aerospace Systems Manufacturer",
  systems: "Aerospace Systems Manufacturer",
  other: "Manufacturer",
};

const CATALOG_FILTERS = [
  { id: "all", label: "All Manufacturers" },
  { id: "aircraft", label: "Aircraft" },
  { id: "rotorcraft", label: "Rotorcraft" },
  { id: "engines", label: "Engines" },
  { id: "avionics", label: "Avionics" },
  { id: "systems", label: "Systems & Components" },
];

const FILTER_CLASSIFICATION = {
  aircraft: "aircraft",
  airframe: "aircraft",
  rotorcraft: "rotorcraft",
  helicopter: "rotorcraft",
  engines: "engine",
  engine: "engine",
  avionics: "avionics",
  systems: "systems",
  components: "systems",
};

const STATUS_LABEL = {
  NOT_CONFIGURED: "Not configured",
  CATALOG_ONLY: "Catalog only",
  INTERNAL_REFERENCES: "Internal references",
  MANUAL_SUPPORT: "Manual support",
  API_READY: "API ready",
  CONNECTED: "Connected",
};

let catalogCache = [];
let catalogQuery = "";
let catalogFilter = "all";
let boundCatalog = false;

export function oemCodeFromHash() {
  const hash = (location.hash || "").replace(/^#\/?/, "");
  const match = hash.match(/^oem\/([^/?#]+)/i);
  return match ? decodeURIComponent(match[1]).toLowerCase() : "";
}

function setHtml(id, html) {
  const node = document.getElementById(id);
  if (node) node.innerHTML = html;
}

function empty(message) {
  return `<div class="mx-empty">${esc(message)}</div>`;
}

function classificationsOf(row) {
  if (Array.isArray(row.classifications) && row.classifications.length) {
    return row.classifications.map((item) => String(item || "").toLowerCase()).filter(Boolean);
  }
  const domain = String(row.supported_domain || row.category || "").toLowerCase();
  if (domain === "airframe") return ["aircraft"];
  if (domain === "helicopter") return ["rotorcraft"];
  if (domain === "components" || domain === "systems") return ["systems"];
  return domain ? [domain] : [];
}

function manufacturerType(row) {
  const typed = String(row.manufacturer_type || "").trim();
  if (typed) return typed;
  const key = String(row.supported_domain || row.category || "").toLowerCase();
  return MANUFACTURER_TYPE_FALLBACK[key] || "Manufacturer";
}

function productFocus(row) {
  return String(row.product_focus || "").trim();
}

function classificationLabels(row) {
  return classificationsOf(row)
    .map((item) => CLASSIFICATION_LABEL[item] || item)
    .join(" · ");
}

function statusLabel(row) {
  const key = String(row.integration_status || "CATALOG_ONLY").toUpperCase();
  if (key === "CONNECTED") return STATUS_LABEL.CATALOG_ONLY;
  return STATUS_LABEL[key] || key.replaceAll("_", " ");
}

function canManageOem() {
  const granted = window.__aviopecGranted;
  if (!Array.isArray(granted)) return false;
  if (granted.includes("*")) return true;
  return granted.includes("oem.manage");
}

function canLinkReferences() {
  const granted = window.__aviopecGranted;
  if (!Array.isArray(granted)) return false;
  if (granted.includes("*")) return true;
  return granted.includes("oem.manage") || granted.includes("technical_reference.link") || granted.includes("publication.manage");
}

async function resolveManage() {
  if (canManageOem()) return true;
  try {
    const session = await getSessionStatus();
    if (session?.role === "Administrator") return true;
  } catch {
    /* session probe is best-effort for UI only */
  }
  return canManageOem();
}

async function resolveLink() {
  if (canLinkReferences()) return true;
  return resolveManage();
}

function bindCatalogControls() {
  if (boundCatalog) return;
  boundCatalog = true;
  const search = document.getElementById("oemSearch");
  search?.addEventListener("input", () => {
    catalogQuery = search.value || "";
    renderCatalog();
  });
  document.getElementById("oemFilters")?.addEventListener("click", (event) => {
    const btn = event.target?.closest?.("[data-oem-filter]");
    if (!btn) return;
    catalogFilter = btn.getAttribute("data-oem-filter") || "all";
    renderCatalog();
  });
}

function availableFilters() {
  return CATALOG_FILTERS;
}

function matchesCatalog(row) {
  const query = catalogQuery.trim().toLowerCase();
  if (query) {
    const products = Array.isArray(row.products)
      ? row.products.map((p) => [p.name || "", p.kind || "", p.group || ""].join(" ")).join(" ")
      : "";
    const hay = [
      row.name,
      row.code,
      row.slug,
      row.category,
      row.supported_domain,
      row.description,
      products,
      manufacturerType(row),
      productFocus(row),
      classificationsOf(row).join(" "),
      classificationLabels(row),
    ]
      .map((v) => String(v || "").toLowerCase())
      .join(" ");
    if (!hay.includes(query)) return false;
  }
  if (catalogFilter === "all") return true;
  const wanted = FILTER_CLASSIFICATION[catalogFilter];
  if (!wanted) return true;
  return classificationsOf(row).includes(wanted);
}

function renderCatalog() {
  const header = document.getElementById("oemWorkspaceHeader");
  if (header) {
    header.innerHTML = `<div><div class="mx-label">OEM Portal</div><h1>Manufacturer Catalog</h1><p>Internal AVIOPEC manufacturer workspace. Cards open a manufacturer record — this is not a live OEM integration.</p></div>`;
  }
  document.getElementById("oemCatalogPanel")?.classList.remove("hidden");
  document.getElementById("oemDetailPanel")?.classList.add("hidden");
  const filters = availableFilters();
  const filterHost = document.getElementById("oemFilters");
  if (filterHost) {
    filterHost.innerHTML = filters
      .map(
        (filter) =>
          `<button type="button" class="mx-chip${catalogFilter === filter.id ? " oem-filter-active" : ""}" data-oem-filter="${esc(filter.id)}">${esc(filter.label)}</button>`
      )
      .join("");
  }
  const visible = catalogCache.filter(matchesCatalog);
  const search = document.getElementById("oemSearch");
  if (search && search.value !== catalogQuery) search.value = catalogQuery;
  setHtml(
    "oemBoard",
    visible.length
      ? visible
          .map((row) => {
            const code = String(row.code || row.slug || "").toLowerCase();
            const type = manufacturerType(row);
            const focus = productFocus(row);
            const subtitle = focus || row.description || "Internal manufacturer catalog entry.";
            return `<button type="button" class="mx-card oem-card" data-ux2-goto="oem/${esc(code)}" aria-label="Open ${esc(row.name || code)} manufacturer workspace">
              <div class="mx-title" style="font-size:16px">${esc(row.name || code)}</div>
              <div class="mx-label">${esc(type)}</div>
              <p class="mx-subtitle">${esc(subtitle)}</p>
              <div class="oem-card-meta">
                <span class="mx-chip">${esc(statusLabel(row))}</span>
                <span class="mx-mono">${esc(code)}</span>
              </div>
            </button>`;
          })
          .join("")
      : empty(catalogCache.length ? "No manufacturers match this search." : "No manufacturers seeded.")
  );
}

function kv(label, value) {
  const text = value == null || String(value).trim() === "" ? "Not on file" : String(value);
  return `<div class="oem-kv"><span class="mx-label">${esc(label)}</span><div>${esc(text)}</div></div>`;
}

function section(title, body) {
  return `<article class="mx-card oem-section"><div class="mx-card-header"><h3>${esc(title)}</h3></div>${body}</article>`;
}

function listOrEmpty(items, mapFn, message) {
  if (!items.length) return empty(message);
  return `<div class="mx-stack">${items.map(mapFn).join("")}</div>`;
}

async function loadJson(path, fallback) {
  const res = await softGet(path);
  if (!res.ok) return fallback;
  return res.data;
}

function renderDetailShell(name) {
  const header = document.getElementById("oemWorkspaceHeader");
  if (header) {
    header.innerHTML = `<div>
      <div class="mx-label">OEM Portal</div>
      <h1>${esc(name)}</h1>
      <p>Internal manufacturer workspace. No live OEM API connection.</p>
    </div>
    <button type="button" class="mx-btn mx-btn-ghost" data-ux2-goto="oem">Back to Manufacturer Catalog</button>`;
  }
  document.getElementById("oemCatalogPanel")?.classList.add("hidden");
  const detail = document.getElementById("oemDetailPanel");
  if (detail) {
    detail.classList.remove("hidden");
    detail.innerHTML = empty("Loading manufacturer workspace…");
  }
}

function renderMissing(code) {
  const detail = document.getElementById("oemDetailPanel");
  if (!detail) return;
  detail.innerHTML = `${empty(`Manufacturer “${code}” was not found.`)}
    <button type="button" class="mx-btn mx-btn-ghost" data-ux2-goto="oem">Back to Manufacturer Catalog</button>`;
}

async function renderDetail(code) {
  renderDetailShell(code);
  const manufacturerRes = await softGet(`/oem/manufacturers/${encodeURIComponent(code)}`);
  if (!manufacturerRes.ok) {
    renderMissing(code);
    return;
  }
  const oem = manufacturerRes.data || {};
  const name = oem.name || code;
  renderDetailShell(name);
  const canManage = await resolveManage();
  const canLink = await resolveLink();
  const [aircraftRes, findingsRes, refsRes, supportRes, workRes, ordersRes, pubsRes] = await Promise.all([
    loadJson(`/oem/manufacturers/${encodeURIComponent(code)}/aircraft`, []),
    loadJson(`/oem/manufacturers/${encodeURIComponent(code)}/findings`, []),
    loadJson(`/oem/manufacturers/${encodeURIComponent(code)}/references`, { publications: [], operational_citations: [] }),
    loadJson(`/oem/manufacturers/${encodeURIComponent(code)}/support`, []),
    loadJson(`/oem/manufacturers/${encodeURIComponent(code)}/work-items`, []),
    loadJson(`/oem/manufacturers/${encodeURIComponent(code)}/work-orders`, []),
    canLink ? loadJson("/publications?limit=80", []) : Promise.resolve([]),
  ]);
  const aircraft = listify(aircraftRes);
  const findings = listify(findingsRes);
  const support = listify(supportRes);
  const workItems = listify(workRes);
  const workOrders = listify(ordersRes);
  const publications = listify(refsRes?.publications);
  const citations = listify(refsRes?.operational_citations);
  const openFindings = findings.filter((row) => OPEN_FINDING.has(String(row.status || "").toUpperCase()));
  const products = Array.isArray(oem.products) ? oem.products : [];
  const website = String(oem.website_url || "").trim();
  const websiteBlock = website.startsWith("http://") || website.startsWith("https://")
    ? `<a href="${esc(website)}" rel="noopener noreferrer" target="_blank">${esc(website)}</a>`
    : esc("No website on file.");
  const linkable = listify(pubsRes).filter((pub) => pub && pub.id && pub.status !== "archived");

  const focus = productFocus(oem);
  const overview = `<div class="oem-kv-grid">
      ${kv("Manufacturer", name)}
      ${kv("Manufacturer type", manufacturerType(oem))}
      ${kv("Classifications", classificationLabels(oem))}
      ${focus ? kv("Product focus", focus) : ""}
      ${kv("Region / country", oem.country || oem.country_code || "")}
      ${kv("AVIOPEC integration status", statusLabel(oem))}
      ${kv("Internal OEM identifier", oem.id || "")}
      ${kv("Catalog code", oem.code || code)}
      <div class="oem-kv"><span class="mx-label">Website / reference</span><div>${websiteBlock}</div></div>
    </div>
    <p class="mx-subtitle" style="margin-top:12px">${esc(oem.description || "Internal manufacturer catalog entry.")}</p>`;

  const productsBody = listOrEmpty(
    products,
    (item) =>
      `<div class="oem-row"><strong>${esc(item.name || "")}</strong><div class="mx-subtitle">${esc(item.group || item.kind || "")}</div></div>`,
    "No product or system families listed yet."
  );

  const techRows = [
    ...publications.map(
      (row) =>
        `<div class="oem-row">
          <strong>${esc(row.title || row.document_number || "Publication")}</strong>
          <div class="mx-subtitle">${esc(row.category || "Reference")} · ${esc(row.document_number || "")}</div>
          ${row.publication_id ? `<button type="button" class="mx-btn mx-btn-ghost mx-btn-sm" data-we-open="publication:${esc(row.publication_id)}" data-we-label="${esc(row.title || row.document_number || row.id)}">Open</button>` : ""}
        </div>`
    ),
    ...citations.map(
      (row) =>
        `<div class="oem-row">
          <strong>${esc(row.title || row.document_number || "Operational citation")}</strong>
          <div class="mx-subtitle">${esc(row.category || "Citation")} · ${esc(row.document_number || "")}${row.finding_id ? ` · Finding ${esc(row.finding_id)}` : ""}</div>
        </div>`
    ),
  ];
  const linkUi = canLink
    ? `<div class="oem-link-box">
        <div class="mx-label">Link existing reference</div>
        <p class="mx-subtitle">Attach an existing tenant publication. This does not create manuals or import OEM data.</p>
        ${
          linkable.length
            ? `<div class="oem-link-row">
                <select id="oemLinkPublication" class="mx-input" aria-label="Existing publication">
                  ${linkable.map((pub) => `<option value="${esc(pub.id)}">${esc(pub.publication_code || "PUB")} · ${esc(pub.title || pub.publication_number || pub.id)}</option>`).join("")}
                </select>
                <button type="button" class="mx-btn" id="oemLinkBtn">Link existing reference</button>
              </div>`
            : empty("No existing publications are available to link.")
        }
      </div>`
    : "";
  const techBody = `${techRows.length ? `<div class="mx-stack">${techRows.join("")}</div>` : empty("No technical resources linked yet.")}${linkUi}`;

  const supportBody = `${listOrEmpty(
    support,
    (row) =>
      `<div class="oem-row">
        <strong>${esc(row.contact_label || row.support_type || "Internal support")}</strong>
        <div class="mx-subtitle">${esc(row.support_type || "")}${row.account_ref ? ` · ${esc(row.account_ref)}` : ""} · ${esc(row.status || "")}</div>
        ${row.notes ? `<p class="mx-subtitle">${esc(row.notes)}</p>` : ""}
        ${row.internal_url && (String(row.internal_url).startsWith("http://") || String(row.internal_url).startsWith("https://")) ? `<a href="${esc(row.internal_url)}" rel="noopener noreferrer" target="_blank">Internal URL</a>` : ""}
      </div>`,
    "No support resources configured."
  )}${
    canManage
      ? `<form id="oemSupportForm" class="oem-support-form">
          <div class="mx-label">Add internal support resource</div>
          <input class="mx-input" name="support_type" placeholder="Support type" maxlength="80" />
          <input class="mx-input" name="contact_label" placeholder="Contact label (not a personal email)" maxlength="200" />
          <input class="mx-input" name="account_ref" placeholder="Internal account / reference id" maxlength="120" />
          <input class="mx-input" name="internal_url" placeholder="Internal https URL (optional)" maxlength="500" />
          <textarea class="mx-textarea" name="notes" placeholder="Notes" maxlength="4000"></textarea>
          <button type="submit" class="mx-btn">Save support resource</button>
        </form>`
      : ""
  }`;

  const records = `<div class="oem-kv-grid">
      ${kv("Related aircraft", String(aircraft.length))}
      ${kv("Open findings", String(openFindings.length))}
      ${kv("Technical references", String(publications.length + citations.length))}
      ${kv("Work items", String(workItems.length))}
    </div>
    <h4 class="oem-subhead">Related aircraft</h4>
    ${listOrEmpty(
      aircraft,
      (row) =>
        `<div class="oem-row">
          <strong>${esc(row.registration || row.id)}</strong>
          <div class="mx-subtitle">${esc(row.model || "")} · ${esc(row.status_code || "")}</div>
          <button type="button" class="mx-btn mx-btn-ghost mx-btn-sm" data-we-open="aircraft:${esc(row.id)}" data-we-label="${esc(row.registration || row.id)}">${esc(row.registration || row.id)}</button>
        </div>`,
      "No aircraft linked."
    )}
    <h4 class="oem-subhead">Related findings</h4>
    ${listOrEmpty(
      openFindings.length ? openFindings : findings.slice(0, 20),
      (row) =>
        `<div class="oem-row">
          <strong>${esc(row.finding_number || row.id)}</strong>
          <div class="mx-subtitle">${esc(row.title || "")} · ${esc(row.status || "")}${row.registration ? ` · ${esc(row.registration)}` : ""}</div>
          <button type="button" class="mx-btn mx-btn-ghost mx-btn-sm" data-we-open="opsFinding:${esc(row.id)}" data-we-label="${esc(row.finding_number || row.id)}">Open finding</button>
        </div>`,
      "No active findings."
    )}
    <h4 class="oem-subhead">Work items</h4>
    ${listOrEmpty(
      workItems,
      (row) =>
        `<div class="oem-row"><strong>${esc(row.title || row.id)}</strong><div class="mx-subtitle">${esc(row.status || "")} · ${esc(row.finding_number || row.finding_id || "")}</div></div>`,
      "No work items linked."
    )}
    <h4 class="oem-subhead">Work orders</h4>
    ${listOrEmpty(
      workOrders,
      (row) =>
        `<div class="oem-row">
          <strong>${esc(row.wo_number || row.id)}</strong>
          <div class="mx-subtitle">${esc(row.title || "")} · ${esc(row.status || "")}</div>
          <button type="button" class="mx-btn mx-btn-ghost mx-btn-sm" data-we-open="workOrder:${esc(row.id)}" data-we-label="${esc(row.wo_number || row.id)}">Open</button>
        </div>`,
      "No work orders linked."
    )}`;

  const integrations = `<p>Status: <strong>${esc(statusLabel(oem))}</strong></p>
    <p class="mx-subtitle">No live OEM API connection is configured. External Airbus, Bombardier, Boeing, Honeywell, Collins, Garmin, and other OEM connectors are out of scope for this workspace.</p>
    ${kv("Portal readiness", oem.portal_status || "catalog")}`;

  const detail = document.getElementById("oemDetailPanel");
  if (!detail) return;
  detail.innerHTML = `<div class="oem-detail-grid">
    ${section("Overview", overview)}
    ${section("Products / Systems", productsBody)}
    ${section("Technical Resources", techBody)}
    ${section("Support", supportBody)}
    ${section("Active Records", records)}
    ${section("Integrations", integrations)}
  </div>`;

  document.getElementById("oemLinkBtn")?.addEventListener("click", async () => {
    const select = document.getElementById("oemLinkPublication");
    const publicationId = select?.value;
    if (!publicationId) {
      toast("Select a publication");
      return;
    }
    const out = await softMutate(`/oem/manufacturers/${encodeURIComponent(code)}/references`, {
      body: { publication_id: publicationId },
    });
    toast(out.ok ? "Reference linked" : out.error || "Link failed");
    if (out.ok) renderDetail(code);
  });

  document.getElementById("oemSupportForm")?.addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const out = await softMutate(`/oem/manufacturers/${encodeURIComponent(code)}/support`, {
      body: {
        support_type: String(data.get("support_type") || "internal"),
        contact_label: String(data.get("contact_label") || ""),
        account_ref: String(data.get("account_ref") || ""),
        notes: String(data.get("notes") || ""),
        internal_url: String(data.get("internal_url") || ""),
        status: "active",
      },
    });
    toast(out.ok ? "Support resource saved" : out.error || "Save failed");
    if (out.ok) renderDetail(code);
  });
}

export async function refreshOemWorkspace(forcedCode) {
  bindCatalogControls();
  const code = String(forcedCode || oemCodeFromHash() || "").trim().toLowerCase();
  if (code) {
    await renderDetail(code);
    return;
  }
  const res = await softGet("/oem/manufacturers?limit=200");
  catalogCache = res.ok ? listify(res.data) : [];
  if (!res.ok) {
    document.getElementById("oemCatalogPanel")?.classList.remove("hidden");
    document.getElementById("oemDetailPanel")?.classList.add("hidden");
    setHtml("oemBoard", empty(res.error || "OEM API unavailable"));
    return;
  }
  renderCatalog();
}
