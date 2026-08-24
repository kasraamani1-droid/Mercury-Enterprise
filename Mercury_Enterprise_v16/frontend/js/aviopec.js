import { esc, toast, isUuidLike } from "./utils.js";
import { API_BASE } from "./config.js";
import { notifyAuthRequired } from "./api.js";
import { promptStepUp } from "./mfa.js";
import { pushRecentObject, relabelObject } from "./workspace-engine/store.js";
import { setOpsFindingOpener } from "./workspace-engine/engine.js";
import { setAviopecProductNav } from "./ux2/registry.js";

let profile = null;
let dashboard = null;
let findings = [];
let selectedId = "";
let personnelCache = [];
let facilityCache = [];

const STATUS_LABEL = {
  OPEN: "Open",
  ASSIGNED: "Assigned",
  IN_WORK: "In work",
  AWAITING_INSPECTION: "Awaiting inspection",
  REJECTED: "Rejected / rework",
  REWORK: "Rework",
  CLOSED: "Closed",
  REOPENED: "Reopened",
  CANCELLED: "Cancelled",
  SUBMITTED: "Awaiting inspection",
  ACCEPTED: "Accepted",
  IN_PROGRESS: "In progress",
  COMPLETED: "Completed",
};

const FINDING_FILTERS = [
  { id: "OPEN", label: "Open" },
  { id: "ASSIGNED", label: "Assigned" },
  { id: "IN_WORK", label: "In Work" },
  { id: "AWAITING_INSPECTION", label: "Awaiting Inspection" },
  { id: "REJECTED_REWORK", label: "Rejected / Rework" },
  { id: "CLOSED", label: "Closed" },
  { id: "REOPENED", label: "Reopened" },
  { id: "ALL", label: "All" },
];

const REFERENCE_TYPES = ["AMM", "FIM", "WDM", "IPC", "SB", "AD", "EI", "OTHER"];

const TIMELINE_KEEP = new Set([
  "FINDING_CREATED",
  "FINDING_ASSIGNED",
  "FINDING_REASSIGNED",
  "WORK_STARTED",
  "WORK_COMPLETED",
  "WORK_ITEM_COMPLETED",
  "TECHNICIAN_SIGNED",
  "INSPECTION_SUBMITTED",
  "INSPECTION_REJECTED",
  "REWORK_STARTED",
  "REWORK_COMPLETED",
  "INSPECTION_ACCEPTED",
  "FINDING_CLOSED",
  "FINDING_RECLOSED",
  "TECHNICAL_RECORD_CREATED",
  "RECORD_AMENDED",
  "FINDING_REOPENED",
]);

const TIMELINE_LABEL = {
  FINDING_CREATED: "Finding created",
  FINDING_ASSIGNED: "Assigned",
  FINDING_REASSIGNED: "Reassigned",
  WORK_STARTED: "Work started",
  WORK_COMPLETED: "Work completed",
  WORK_ITEM_COMPLETED: "Work completed",
  TECHNICIAN_SIGNED: "Technician signed",
  INSPECTION_SUBMITTED: "Submitted for inspection",
  INSPECTION_REJECTED: "Inspection rejected",
  REWORK_STARTED: "Rework started",
  REWORK_COMPLETED: "Technician re-signed",
  INSPECTION_ACCEPTED: "Inspection accepted",
  FINDING_CLOSED: "Finding closed",
  FINDING_RECLOSED: "Finding closed",
  TECHNICAL_RECORD_CREATED: "Technical record created",
  RECORD_AMENDED: "Technical record amended",
  FINDING_REOPENED: "Finding reopened",
};

async function opsRequest(method, path, body, extraHeaders, retried) {
  const options = { credentials: "include", method };
  if (body !== undefined) {
    options.headers = { "Content-Type": "application/json", ...(extraHeaders || {}) };
    options.body = JSON.stringify(body);
  } else if (extraHeaders) {
    options.headers = { ...extraHeaders };
  }
  const response = await fetch(`${API_BASE}${path}`, options);
  if (response.status === 401) notifyAuthRequired();
  let data = null;
  try {
    data = await response.json();
  } catch {
    data = null;
  }
  if (!response.ok) {
    const detail = data?.detail;
    const code = detail && typeof detail === "object" ? detail.code : "";
    if (response.status === 403 && code === "step_up_required" && !retried) {
      await promptStepUp();
      return opsRequest(method, path, body, extraHeaders, true);
    }
    const message = typeof detail === "string" ? detail : (detail?.message || JSON.stringify(detail) || `Request failed (${response.status})`);
    throw new Error(message);
  }
  return data;
}

async function opsGet(path) {
  return opsRequest("GET", path);
}

async function opsPost(path, body, extraHeaders) {
  return opsRequest("POST", path, body || {}, extraHeaders);
}

async function opsPatch(path, body) {
  return opsRequest("PATCH", path, body || {});
}

export { opsGet, opsPost, opsPatch };

function setHtml(id, html) {
  const node = document.getElementById(id);
  if (node) node.innerHTML = html;
}

function countValue(value) {
  const n = Number(value);
  return Number.isFinite(n) ? n : 0;
}

function statusLabel(status) {
  const key = String(status || "").toUpperCase();
  return STATUS_LABEL[key] || key.replaceAll("_", " ") || "Unknown";
}

function statusChip(status) {
  const value = String(status || "").toUpperCase();
  const tone =
    value.includes("CLOSED") || value.includes("ACCEPTED")
      ? "ok"
      : value.includes("REJECT") || value.includes("AOG") || value.includes("CANCEL")
        ? "bad"
        : value.includes("AWAIT") || value.includes("REWORK")
          ? "warn"
          : "info";
  return `<span class="aviopec-status aviopec-status-${tone}">${esc(statusLabel(value))}</span>`;
}

function can(perm) {
  return Boolean(profile?.permissions?.includes(perm) || profile?.session_role === "Administrator");
}

function currentUser() {
  return String(profile?.username || "").trim();
}

function confirmAction(message) {
  return new Promise((resolve) => {
    document.getElementById("aviopecConfirm")?.remove();
    const wrap = document.createElement("div");
    wrap.id = "aviopecConfirm";
    wrap.className = "aviopec-confirm";
    wrap.innerHTML = `<div class="aviopec-confirm-card" role="dialog" aria-modal="true">
      <p>${esc(message)}</p>
      <div class="aviopec-actions">
        <button type="button" class="mx-btn aviopec-action" data-confirm="yes">Confirm</button>
        <button type="button" class="mx-btn" data-confirm="no">Cancel</button>
      </div>
    </div>`;
    document.body.appendChild(wrap);
    wrap.querySelector('[data-confirm="yes"]')?.focus();
    let settled = false;
    const finish = (ok) => {
      if (settled) return;
      settled = true;
      wrap.remove();
      setTimeout(() => resolve(ok), 50);
    };
    wrap.addEventListener("click", (event) => {
      event.preventDefault();
      event.stopPropagation();
      const btn = event.target?.closest?.("[data-confirm]");
      if (!btn) return;
      finish(btn.getAttribute("data-confirm") === "yes");
    });
  });
}

function emptyState(message) {
  return `<div class="mx-empty">${esc(message)}</div>`;
}

function loadingState(message = "Loading…") {
  return `<div class="mx-empty aviopec-loading">${esc(message)}</div>`;
}

function when(value) {
  if (!value) return "";
  return String(value).replace("T", " ").slice(0, 16);
}

function listify(data) {
  if (Array.isArray(data)) return data;
  if (Array.isArray(data?.items)) return data.items;
  if (Array.isArray(data?.results)) return data.results;
  return [];
}

function facilityName(id) {
  if (!id) return "";
  const hit = facilityCache.find((row) => row.id === id || row.facility_id === id);
  if (hit?.name || hit?.code) return hit.name || hit.code;
  const siteSelect = document.getElementById("siteSelect");
  if (siteSelect && siteSelect.value === id) {
    const opt = siteSelect.selectedOptions?.[0];
    if (opt?.text) return opt.text;
  }
  return id;
}

async function loadSupportLists() {
  const [people, facilities] = await Promise.all([
    opsGet("/aviopec/users").catch(() => []),
    opsGet("/aviopec/facilities").catch(() => []),
  ]);
  personnelCache = listify(people).filter((row) => String(row.status || "active").toLowerCase() !== "inactive");
  facilityCache = listify(facilities);
}

function isAssignableTechnician(row, selected) {
  if (selected && row.username === selected) return true;
  const blob = `${row.job_title || ""} ${row.display_name || ""} ${row.username || ""}`.toLowerCase();
  return /\b(tech|technician|ame|engineer)\b/.test(blob);
}

function technicianOptions(selected) {
  const eligible = personnelCache.filter((row) => isAssignableTechnician(row, selected));
  const rows = eligible.length ? eligible : personnelCache;
  if (!rows.length) return `<option value="">No eligible technicians available</option>`;
  return rows
    .map((row) => {
      const value = row.username || "";
      const label = [row.display_name || `${row.first_name || ""} ${row.last_name || ""}`.trim() || value, row.job_title, row.employee_number]
        .filter(Boolean)
        .join(" · ");
      return `<option value="${esc(value)}"${value === selected ? " selected" : ""}>${esc(label)}</option>`;
    })
    .join("");
}

function setBreadcrumb(parts) {
  const host = document.getElementById("aviopecBreadcrumb");
  if (!host) return;
  const items = (parts || []).filter((part) => part && part.label);
  if (!items.length) {
    host.hidden = true;
    host.innerHTML = "";
    return;
  }
  host.hidden = false;
  host.innerHTML = items
    .map((part, index) => {
      const last = index === items.length - 1;
      if (last) return `<span>${esc(part.label)}</span>`;
      if (part.open) {
        return `<button type="button" class="aviopec-crumb-link" data-we-open="${esc(part.open)}" data-we-label="${esc(part.label)}">${esc(part.label)}</button>`;
      }
      if (!part.goto) return `<span>${esc(part.label)}</span>`;
      return `<button type="button" class="aviopec-crumb-link" data-ux2-goto="${esc(part.goto)}">${esc(part.label)}</button>`;
    })
    .join(`<span class="aviopec-crumb-sep">›</span>`);
}

function gotoFindings(opts = {}) {
  const params = new URLSearchParams();
  if (opts.status) params.set("status", opts.status);
  if (opts.aircraft) params.set("aircraft", opts.aircraft);
  const suffix = params.toString();
  location.hash = suffix ? `#/findings?${suffix}` : "#/findings";
}

export function selectFinding(id) {
  selectedId = id || "";
}

function rememberFindingRecent(id, label, registration) {
  const number = String(label || "").trim();
  if (!id || !number || isUuidLike(number) || number === "Finding" || number === "Inspection") return;
  const extra = String(registration || "").trim();
  const text = extra && extra !== number && !isUuidLike(extra) ? `${number} · ${extra}` : number;
  const key = `opsFinding:${id}`;
  pushRecentObject({ key, type: "opsFinding", id, label: text });
  relabelObject(key, text);
  document.querySelectorAll(`[data-we-open="${key}"]`).forEach((node) => {
    node.setAttribute("data-we-label", text);
    const caption = node.querySelector(".label");
    if (caption) caption.textContent = text;
  });
}

export function openFinding(id, label) {
  if (!id) return;
  selectedId = id;
  rememberFindingRecent(id, label);
  if (!/^#\/findings(\?|$)/.test(location.hash || "")) {
    location.hash = "#/findings";
  }
  refreshFindingDetail();
}

function findingRow(row) {
  return `<tr class="we-row-open" data-finding-id="${esc(row.id)}">
    <td class="mx-mono">${esc(row.finding_number)}</td>
    <td>${esc(row.aircraft_registration || row.aircraft_id)}</td>
    <td>${esc(row.title)}</td>
    <td>${esc(row.ata_chapter || "—")}</td>
    <td>${statusChip(row.status)}</td>
    <td>${esc(row.priority)}</td>
    <td>${esc(row.assigned_user || "Unassigned")}</td>
  </tr>`;
}

function table(headers, rows, emptyMessage) {
  if (!rows.length) return emptyState(emptyMessage || "No records.");
  return `<div class="mx-table-wrap"><table class="mx-table"><thead><tr>${headers
    .map((h) => `<th>${h}</th>`)
    .join("")}</tr></thead><tbody>${rows.join("")}</tbody></table></div>`;
}

function kpiCard(label, value, hint, goto) {
  const n = countValue(value);
  const body = `<div class="mx-label">${esc(label)}</div><div class="mx-kpi-value">${esc(String(n))}</div><div class="mx-kpi-hint">${esc(hint || "")}</div>`;
  if (!goto) return `<article class="mx-kpi">${body}</article>`;
  return `<button type="button" class="mx-kpi aviopec-kpi-link" data-ux2-goto="${esc(goto)}">${body}</button>`;
}

function activeFindingFilter() {
  const fromHash = String(window.__aviopecFindingStatus || "").trim();
  if (fromHash) return fromHash;
  return document.querySelector("#aviopecFindingFilters [data-finding-filter].oem-filter-active")?.getAttribute("data-finding-filter") || "ALL";
}

export async function refreshAviopecDashboard(targetId = "aviopecDashBody") {
  setHtml(targetId, loadingState("Loading dashboard…"));
  try {
    profile = await opsGet("/ops/me");
    dashboard = await opsGet("/ops/dashboard");
    applySessionToNav(profile);
  } catch (error) {
    setHtml(targetId, emptyState(error.message || "Dashboard unavailable."));
    return;
  }
  const role = dashboard.role || profile.aviopec_role;
  const summary = dashboard.summary || {};
  const openRows = dashboard.open_findings || [];
  const unassigned = dashboard.unassigned || [];
  const inWork = openRows.filter((row) => String(row.status).toUpperCase() === "IN_WORK");
  const aircraftAttention = new Set(openRows.map((row) => row.aircraft_id).filter(Boolean));
  let kpis = "";
  let queues = "";
  if (role === "inspector") {
    kpis = `${kpiCard("Awaiting inspection", summary.awaiting_inspection, "Ready for independent inspection", "quality")}
      ${kpiCard("Reinspection", (dashboard.reinspection || []).length, "Later inspection cycles", "quality")}
      ${kpiCard("Recently accepted", (dashboard.recently_accepted || []).length, "Closed after inspection")}
      ${kpiCard("Recently rejected", (dashboard.recently_rejected || []).length, "Returned for rework", "findings?status=REJECTED")}`;
    queues = `
      ${section("Awaiting inspection", dashboard.awaiting_inspection, inspectRow, "No findings awaiting inspection.")}
      ${section("Reinspection required", dashboard.reinspection, inspectRow, "No reinspections required.")}
      ${section("Recently accepted", dashboard.recently_accepted, inspectRow, "No recently accepted inspections.")}
      ${section("Recently rejected", dashboard.recently_rejected, inspectRow, "No recently rejected inspections.")}`;
  } else if (role === "technician") {
    kpis = `${kpiCard("Assigned to me", assignedToMe(dashboard).length, "Open assignments", "myWork")}
      ${kpiCard("In progress", (dashboard.in_progress || []).length, "Work started", "myWork")}
      ${kpiCard("Rejected / rework", (dashboard.rejected || []).length, "Returned by inspection", "myWork")}
      ${kpiCard("Awaiting inspection", summary.awaiting_inspection, "Signed work in quality")}`;
    queues = renderMyWorkQueues(dashboard);
  } else {
    kpis = `      ${kpiCard("Aircraft requiring attention", aircraftAttention.size, "Aircraft with open findings", "aircraft")}
      ${kpiCard("Open findings", summary.open_findings, "Active lifecycle", "findings")}
      ${kpiCard("Unassigned", unassigned.length, "Need technician assignment", "findings?status=OPEN")}
      ${kpiCard("Work in progress", inWork.length, "Technician currently working", "findings?status=IN_WORK")}
      ${kpiCard("Awaiting inspection", summary.awaiting_inspection, "Inspection queue", "findings?status=AWAITING_INSPECTION")}
      ${kpiCard("Rejected / rework", summary.rejected, "Returned to technician", "findings?status=REJECTED")}
      ${kpiCard("Priority attention", (dashboard.due_priority || []).length, "HIGH / CRITICAL / AOG", "findings")}
      ${kpiCard("Recently closed", summary.closed, "Technical records", "findings?status=CLOSED")}`;
    queues = `
      ${section("Unassigned findings", unassigned, findingQueueItem, "No unassigned findings.")}
      ${section("Open findings", openRows.slice(0, 12), findingQueueItem, "No open findings.")}
      ${section("Awaiting inspection", dashboard.awaiting_inspection, inspectRow, "No findings awaiting inspection.")}
      ${section("Blocked work", dashboard.blocked, workRow, "No blocked work.")}
      ${section("AOG / critical", dashboard.aog_critical, findingQueueItem, "No AOG or critical findings.")}
      ${workload(dashboard.workload)}`;
  }
  setBreadcrumb([{ label: "Dashboard" }]);
  setHtml(
    targetId,
    `<p class="mx-subtitle">Signed in as ${esc(profile.username)} · ${esc(role)} · ${esc(profile.organization_id)}</p>
    <div class="mx-grid mx-grid-4 aviopec-kpi-grid">${kpis}</div>
    ${queues}`
  );
  bindFindingClicks(document.getElementById(targetId));
}

function assignedToMe(data) {
  return (data.assigned_findings || []).filter((row) =>
    ["ASSIGNED", "OPEN", "REOPENED"].includes(String(row.status || "").toUpperCase())
  );
}

function findingIndex(data) {
  const rows = [
    ...(data.assigned_findings || []),
    ...(data.open_findings || []),
    ...(data.awaiting_inspection || []),
    ...(data.recently_closed || []),
  ];
  return Object.fromEntries(rows.filter((row) => row.id).map((row) => [row.id, row]));
}

function renderMyWorkQueues(data) {
  const assigned = assignedToMe(data);
  const findings = findingIndex(data);
  const inProgress = data.in_progress || [];
  const rejected = data.rejected || [];
  const mine = data.my_work || [];
  const completed = mine.filter((row) => ["COMPLETED", "AWAITING_INSPECTION", "CLOSED"].includes(String(row.status || "").toUpperCase()));
  const workWithFinding = (item) => workRow(item, findings);
  return `
    ${section("Assigned to me", assigned, findingQueueItem, "No work currently assigned to you.")}
    ${section("In progress", inProgress, workWithFinding, "No work currently in progress.")}
    ${section("Rejected / rework required", rejected, workWithFinding, "No rejected work.")}
    ${section("Recently completed", completed, workWithFinding, "No recently completed work.")}`;
}

function section(title, items, render, emptyMessage) {
  const rows = (items || []).slice(0, 12);
  const body = rows.length ? rows.map(render).join("") : emptyState(emptyMessage || "None.");
  return `<article class="mx-card" style="margin-bottom:14px"><div class="mx-card-header"><h3>${esc(title)}</h3><span class="mx-chip">${esc(String(countValue(rows.length)))}</span></div>${body}</article>`;
}

function findingQueueItem(row) {
  return `<button type="button" class="aviopec-queue-item" data-finding-id="${esc(row.id || row.finding_id)}"><b>${esc(row.finding_number || row.id)}</b> ${statusChip(row.status)} <span>${esc(row.title || row.description || "")}</span><div class="mx-subtitle">${esc(row.aircraft_registration || row.aircraft_id || "")} · ${esc(row.priority || "")} · ${esc(row.assigned_user || "Unassigned")} · ${esc(when(row.assigned_at || row.updated_at || row.created_at))}</div></button>`;
}

function workRow(item, findings = {}) {
  const finding = findings[item.finding_id] || {};
  const number = item.finding_number || finding.finding_number || item.title || `Step ${item.sequence_number}`;
  const aircraft = item.aircraft_registration || finding.aircraft_registration || item.aircraft_id || finding.aircraft_id || "";
  const priority = item.priority || finding.priority || "";
  return `<button type="button" class="aviopec-queue-item" data-finding-id="${esc(item.finding_id)}"><b>${esc(number)}</b> ${statusChip(item.status)}<div class="mx-subtitle">${esc(aircraft)} · ${esc(priority)} · assigned ${esc(when(item.assigned_at || item.updated_at || item.created_at))}${item.due_at ? ` · due ${esc(when(item.due_at))}` : ""}</div></button>`;
}

function inspectRow(item) {
  return `<button type="button" class="aviopec-queue-item" data-finding-id="${esc(item.finding_id)}"><b>${esc(item.finding_number || item.id)}</b> ${statusChip(item.status)}<div class="mx-subtitle">Cycle ${esc(String(item.cycle_number))} · ${esc(when(item.submitted_at))}</div></button>`;
}

function workload(rows) {
  const body = (rows || []).length
    ? (rows || []).map((w) => `<div class="aviopec-queue-item">${esc(w.username)} · ${esc(String(countValue(w.open_items)))} open</div>`).join("")
    : emptyState("No assigned workload.");
  return `<article class="mx-card"><div class="mx-card-header"><h3>Workload by technician</h3></div>${body}</article>`;
}

function bindFindingClicks(root) {
  root?.querySelectorAll("[data-finding-id]").forEach((node) => {
    node.addEventListener("click", () => {
      openFinding(node.getAttribute("data-finding-id"), node.querySelector("b")?.textContent || "Finding");
    });
  });
}

export async function refreshMyWorkWorkspace() {
  setHtml("aviopecMyWorkBody", loadingState("Loading your work…"));
  try {
    profile = await opsGet("/ops/me");
    dashboard = await opsGet("/ops/dashboard");
    applySessionToNav(profile);
  } catch (error) {
    setHtml("aviopecMyWorkBody", emptyState(error.message || "My Work unavailable."));
    return;
  }
  setBreadcrumb([{ label: "My Work" }]);
  setHtml("aviopecMyWorkBody", renderMyWorkQueues(dashboard));
  bindFindingClicks(document.getElementById("aviopecMyWorkBody"));
}

function renderFindingFilters(active) {
  const host = document.getElementById("aviopecFindingFilters");
  if (!host) return;
  const current = active || "ALL";
  host.innerHTML = FINDING_FILTERS.map(
    (filter) =>
      `<button type="button" class="mx-chip${current === filter.id ? " oem-filter-active" : ""}" data-finding-filter="${esc(filter.id)}">${esc(filter.label)}</button>`
  ).join("");
}

function matchesFindingFilter(row, filter) {
  const status = String(row.status || "").toUpperCase();
  if (!filter || filter === "ALL") return true;
  if (filter === "REJECTED_REWORK") return status === "REJECTED" || status === "REWORK";
  if (filter === "REJECTED") return status === "REJECTED" || status === "REWORK";
  return status === filter;
}

export async function refreshFindingsWorkspace() {
  const q = document.getElementById("aviopecFindingSearch")?.value || "";
  const aircraft = String(window.__aviopecFindingAircraft || "").trim();
  const filter = activeFindingFilter();
  renderFindingFilters(filter === "REJECTED" ? "REJECTED_REWORK" : filter || "ALL");
  const params = new URLSearchParams();
  if (q) params.set("q", q);
  if (aircraft) params.set("aircraft_id", aircraft);
  params.set("limit", "200");
  if (filter && filter !== "ALL" && filter !== "REJECTED_REWORK" && filter !== "REJECTED") params.set("status", filter);
  setHtml("aviopecFindingTable", loadingState("Loading findings…"));
  try {
    findings = listify(await opsGet(`/findings?${params.toString()}`));
  } catch (error) {
    setHtml("aviopecFindingTable", emptyState(error.message || "Findings unavailable."));
    return;
  }
  const visible = findings.filter((row) => matchesFindingFilter(row, filter));
  setHtml(
    "aviopecFindingTable",
    table(
      ["Number", "Aircraft", "Title", "ATA", "Status", "Priority", "Assigned"],
      visible.map(findingRow),
      q || filter !== "ALL" ? "No findings match this search." : "No findings yet."
    )
  );
  document.querySelectorAll("#aviopecFindingTable [data-finding-id]").forEach((row) => {
    row.addEventListener("click", () => {
      const id = row.getAttribute("data-finding-id");
      const rec = findings.find((item) => item.id === id);
      openFinding(id, rec?.finding_number || row.querySelector("td")?.textContent || "Finding");
    });
  });
}

async function loadAircraftOptions(selectedId) {
  try {
    const rows = await opsGet("/fleet/aircraft?limit=50");
    const list = listify(rows);
    return list
      .map((a) => {
        const id = a.id || "";
        const label = `${a.current_registration || a.serial_number || id} · ${a.manufacturer || ""} ${a.model || a.model_name || ""}`.trim();
        return `<option value="${esc(id)}"${id === selectedId ? " selected" : ""}>${esc(label)}</option>`;
      })
      .join("");
  } catch {
    return `<option value="ac-c-gavp">C-GAVP · Bombardier Challenger 3500</option>`;
  }
}

export async function refreshFindingCreate() {
  const preset = String(window.__aviopecCreateAircraftId || "").trim();
  const opts = await loadAircraftOptions(preset);
  const host = document.getElementById("aviopecCreateFinding");
  if (!host) return;
  if (!can("finding.create")) {
    host.innerHTML = emptyState("You do not have permission to create findings.");
    return;
  }
  if (!facilityCache.length) await loadSupportLists();
  const facilityOpts = [`<option value="">Current facility</option>`]
    .concat(facilityCache.map((row) => {
      const id = row.id || row.facility_id || "";
      return `<option value="${esc(id)}">${esc(row.name || row.code || id)}</option>`;
    }))
    .join("");
  host.innerHTML = `
    <form id="aviopecFindingForm" class="aviopec-form">
      <label>Aircraft<select class="mx-input" name="aircraft_id" required>${opts}</select></label>
      <label>Title / short description<input class="mx-input" name="title" required maxlength="300" placeholder="Graphical WX current database not displayed on MFD2" /></label>
      <label>Detailed discrepancy<textarea class="mx-input" name="description" rows="3" placeholder="Describe the discrepancy as observed."></textarea></label>
      <div class="aviopec-form-grid">
        <label>ATA / system<input class="mx-input" name="ata_chapter" placeholder="46" /></label>
        <label>Zone<input class="mx-input" name="aircraft_zone" placeholder="Cockpit / MFD2" /></label>
        <label>Priority<select class="mx-input" name="priority"><option>NORMAL</option><option>HIGH</option><option>CRITICAL</option><option>AOG</option><option>LOW</option></select></label>
        <label>Severity<select class="mx-input" name="severity"><option>MINOR</option><option>MAJOR</option><option>CRITICAL</option></select></label>
        <label>Facility<select class="mx-input" name="facility_id">${facilityOpts}</select></label>
      </div>
      <p class="mx-subtitle">Detected by and detected time are recorded from your signed-in session. Facility defaults to the current site when left blank.</p>
      <button type="submit" class="mx-btn aviopec-action">Create finding</button>
    </form>`;
  const form = host.querySelector("form");
  if (form) form.dataset.idempotencyKey = crypto.randomUUID ? crypto.randomUUID() : `finding-${Date.now()}`;
  form?.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (form.dataset.busy === "1") return;
    form.dataset.busy = "1";
    const btn = form.querySelector("[type=submit]");
    if (btn) {
      btn.disabled = true;
      btn.textContent = "Creating…";
    }
    const payload = Object.fromEntries(new FormData(event.target).entries());
    if (!payload.facility_id) delete payload.facility_id;
    try {
      const created = await opsPost("/findings", payload, { "Idempotency-Key": form.dataset.idempotencyKey || "" });
      toast(`Finding ${created.finding_number} created.`);
      selectedId = created.id;
      rememberFindingRecent(created.id, created.finding_number, created.aircraft_registration);
      window.__aviopecCreateAircraftId = "";
      location.hash = "#/findings";
      form.dataset.busy = "0";
      form.dataset.idempotencyKey = crypto.randomUUID ? crypto.randomUUID() : `finding-${Date.now()}`;
      if (btn) {
        btn.disabled = false;
        btn.textContent = "Create finding";
      }
      await refreshFindingsWorkspace();
      await refreshFindingDetail();
    } catch (error) {
      toast(error.message || "Finding could not be created. Check required fields and try again.");
      form.dataset.busy = "0";
      if (btn) {
        btn.disabled = false;
        btn.textContent = "Create finding";
      }
    }
  });
}

function timelineEvents(events) {
  return (events || []).filter((event) => TIMELINE_KEEP.has(String(event.event_type || "").toUpperCase()));
}

function eventLabel(event) {
  const type = String(event.event_type || "").toUpperCase();
  return TIMELINE_LABEL[type] || event.label || statusLabel(type);
}

export async function refreshFindingDetail() {
  const host = document.getElementById("aviopecFindingDetail");
  if (!host) return;
  if (!selectedId) {
    setBreadcrumb([{ label: "Findings", goto: "findings" }]);
    host.innerHTML = emptyState("Select a finding.");
    return;
  }
  host.innerHTML = loadingState("Loading finding…");
  let detail;
  try {
    await loadSupportLists();
    detail = await opsGet(`/findings/${encodeURIComponent(selectedId)}`);
  } catch (error) {
    host.innerHTML = emptyState(error.message || "Finding unavailable.");
    return;
  }
  const f = detail.finding;
  rememberFindingRecent(f.id, f.finding_number, f.aircraft_registration);
  const work =
    [...(detail.work_items || [])].reverse().find((item) => !["CLOSED", "CANCELLED"].includes(item.status)) ||
    detail.work_items?.[0];
  const submitted = (detail.inspections || [])
    .filter((item) => String(item.status).toUpperCase() === "SUBMITTED")
    .sort((a, b) => Number(a.cycle_number || 0) - Number(b.cycle_number || 0));
  const latestCycle = submitted[submitted.length - 1] || (detail.inspections || [])[(detail.inspections || []).length - 1];
  const techSig = (detail.signatures || []).find((row) => row.id === latestCycle?.technician_signature_id);
  const independentBlocked =
    can("inspection.accept") &&
    techSig &&
    String(techSig.username || "") === currentUser();
  setBreadcrumb([
    { label: "Aircraft", goto: "aircraft" },
    { label: f.aircraft_registration || f.aircraft_id, open: f.aircraft_id ? `aircraft:${f.aircraft_id}` : "" },
    { label: f.finding_number },
  ]);
  const closedBanner =
    f.status === "CLOSED"
      ? `<div class="aviopec-closed-banner"><strong>CLOSED</strong> · ${esc(when(f.closed_at))} · ${esc(f.closed_by || "")}${detail.technical_record ? ` · Technical record ${esc(detail.technical_record.record_number)} rev ${esc(String(detail.technical_record.latest_revision || 1))}` : ""}</div>`
      : "";
  host.innerHTML = `
    <article class="mx-card aviopec-finding-header">
      <div class="mx-card-header"><h3>${esc(f.finding_number)}</h3>${statusChip(f.status)}</div>
      <p class="mx-title">${esc(f.title)}</p>
      ${closedBanner}
      <div class="aviopec-kv-grid">
        ${kv("Aircraft", f.aircraft_registration || f.aircraft_id)}
        ${kv("Priority", f.priority)}
        ${kv("Facility", facilityName(f.facility_id) || f.facility_id)}
        ${kv("Created", when(f.created_at || f.discovered_at))}
        ${kv("Detected by", f.discovered_by)}
        ${kv("Assigned", f.assigned_user || "Unassigned")}
      </div>
    </article>
    ${block("Discrepancy", `<p>${esc(f.description || "No detailed discrepancy recorded.")}</p><p class="mx-subtitle">ATA ${esc(f.ata_chapter || "—")} · Zone ${esc(f.aircraft_zone || "—")} · ${esc(f.source || "")}</p>`)}
    ${assignmentBlock(f)}
    ${workBlock(f, work, detail)}
    ${referencesBlock(f, work, detail)}
    ${signOffBlock(f, work, detail)}
    ${inspectionBlock(f, work, detail, latestCycle, independentBlocked)}
    ${block("History / Timeline", renderEventList(timelineEvents(detail.events), "No operational history yet."))}
    ${detail.technical_record ? `${renderTechnicalRecordCard(detail.technical_record, f)}<div class="aviopec-actions"><button type="button" class="mx-btn aviopec-action" data-ux2-goto="technicalRecords">View Technical Record</button></div>` : block("Technical Record", emptyState("No technical records available."))}
    ${can("finding.reopen") && f.status === "CLOSED" ? `<div class="aviopec-actions"><button type="button" class="mx-btn aviopec-danger" data-ops="reopen">Reopen finding</button></div>` : ""}
  `;
  bindDetailActions(host, f, work, detail, latestCycle);
}

function kv(label, value) {
  const text = value == null || String(value).trim() === "" ? "Not on file" : String(value);
  return `<div class="oem-kv"><span class="mx-label">${esc(label)}</span><div>${esc(text)}</div></div>`;
}

function block(title, inner) {
  return `<article class="mx-card aviopec-section"><div class="mx-card-header"><h3>${esc(title)}</h3></div>${inner || emptyState("None.")}</article>`;
}

function assignmentBlock(finding) {
  const closed = ["CLOSED", "CANCELLED"].includes(finding.status);
  const assignForm =
    can("finding.assign") && ["OPEN", "ASSIGNED", "REOPENED"].includes(finding.status)
      ? `<form id="aviopecAssignForm" class="aviopec-form">
      <label>Technician<select class="mx-input" name="assigned_user" required><option value="">Select technician</option>${technicianOptions(finding.assigned_user)}</select></label>
      <div class="aviopec-actions">
        <button type="submit" class="mx-btn aviopec-action">${finding.assigned_user ? "Reassign technician" : "Assign technician"}</button>
      </div>
    </form>`
      : `<p>${esc(finding.assigned_user || "Unassigned")}</p><p class="mx-subtitle">${esc(statusLabel(finding.status))}</p>`;
  const priorityForm =
    can("finding.change_priority") && !closed
      ? `<form id="aviopecPriorityForm" class="aviopec-form">
          <label>Priority<select class="mx-input" name="priority">
            ${["LOW", "NORMAL", "HIGH", "CRITICAL", "AOG"].map((p) => `<option${p === finding.priority ? " selected" : ""}>${p}</option>`).join("")}
          </select></label>
          <button type="submit" class="mx-btn aviopec-action">Update priority</button>
        </form>`
      : "";
  return block("Assignment", `${assignForm}${priorityForm}`);
}

function workBlock(finding, work, detail) {
  const actions = detail.maintenance_actions || [];
  const closed = ["CLOSED", "CANCELLED"].includes(finding.status);
  const list = actions.length
    ? actions
        .map(
          (item) =>
            `<div class="aviopec-event"><time>${esc(when(item.performed_at || item.created_at))}</time><div><b>${esc(item.technician_name || item.technician_username)}</b>${item.is_corrective ? statusChip("REWORK") : ""}<div>${esc(item.action_description)}</div></div></div>`
        )
        .join("")
    : emptyState("No work performed yet.");
  const canWork = can("work.perform") && work && !closed;
  const startAllowed =
    canWork &&
    ["ASSIGNED", "REJECTED", "REWORK"].includes(finding.status) &&
    ["ASSIGNED", "REJECTED", "OPEN", "BLOCKED", ""].includes(String(work.status || "").toUpperCase());
  const ownWork = !finding.assigned_user || finding.assigned_user === currentUser() || can("finding.assign");
  const form = canWork
    ? `<form id="aviopecWorkForm" class="aviopec-form">
        <label>Work performed<textarea class="mx-input" name="action_description" rows="3" required minlength="3" placeholder="Describe the maintenance action performed."></textarea></label>
        <div class="aviopec-form-grid">
          <label>Notes<input class="mx-input" name="notes" /></label>
          <label>Corrective / rework<input type="checkbox" name="is_corrective" ${finding.status === "REJECTED" || finding.status === "REWORK" ? "checked" : ""} /></label>
        </div>
        <div class="aviopec-actions">
          ${startAllowed ? `<button type="button" class="mx-btn aviopec-action" data-ops="start"${ownWork ? "" : " disabled"}>${finding.status === "REJECTED" ? "Start rework" : "Start work"}</button>` : ""}
          <button type="submit" class="mx-btn aviopec-action">Save work</button>
        </div>
        ${ownWork ? "" : `<p class="mx-subtitle">Only the assigned technician can start this work.</p>`}
      </form>`
    : "";
  return block("Work Performed", `${list}${form}`);
}

function referencesBlock(finding, work, detail) {
  const refs = detail.references || [];
  const list = refs.length
    ? refs.map((row) => `<div class="oem-row"><strong>${esc(row.reference_type)} ${esc(row.document_number)}</strong><div class="mx-subtitle">Rev ${esc(row.revision || "—")} · ${esc(row.title || "")} ${row.task_number ? `· ${esc(row.task_number)}` : ""}</div></div>`).join("")
    : emptyState("No technical references linked yet.");
  const form =
    can("reference.add") && work && finding.status !== "CLOSED"
      ? `<form id="aviopecRefForm" class="aviopec-form">
          <div class="aviopec-form-grid">
            <label>Type<select class="mx-input" name="reference_type">${REFERENCE_TYPES.map((type) => `<option>${type}</option>`).join("")}</select></label>
            <label>Document / identifier<input class="mx-input" name="document_number" required placeholder="AMM 24-XX-XX" /></label>
            <label>Revision<input class="mx-input" name="revision" placeholder="D" /></label>
            <label>Task / section<input class="mx-input" name="task_number" placeholder="Task identifier" /></label>
          </div>
          <label>Title<input class="mx-input" name="title" placeholder="Internal reference title" /></label>
          <button type="submit" class="mx-btn aviopec-action">Add reference</button>
        </form>`
      : "";
  return block("References", `${list}${form}`);
}

function signOffBlock(finding, work, detail) {
  const signs = (detail.signatures || []).filter((row) => String(row.purpose || "").includes("technician"));
  const list = signs.length
    ? signs.map((row) => `<div class="aviopec-event"><time>${esc(when(row.signed_at))}</time><div><b>${esc(row.display_name_snapshot || row.username)}</b><div>${esc(row.statement || "Technician sign-off")}</div></div></div>`).join("")
    : emptyState("No technician sign-off yet.");
  const ready = can("work.sign") && work && ["IN_WORK", "REWORK"].includes(finding.status);
  const missing = [];
  if (!(detail.maintenance_actions || []).length) missing.push("saved work description");
  if (!(detail.references || []).length) missing.push("technical reference");
  const button = ready
    ? `<div class="aviopec-actions"><button type="button" class="mx-btn aviopec-action" data-ops="sign">Technician sign-off</button></div>
       <p class="mx-subtitle">Sign-off is a controlled action. It records your identity, authorization, and timestamp. Required: ${esc(missing.length ? missing.join(" and ") : "work description, technical reference, and current authorization")}.</p>`
    : "";
  return block("Sign-Off", `${list}${button}`);
}

function inspectionBlock(finding, work, detail, latestCycle, independentBlocked) {
  const cycles = detail.inspections || [];
  const list = cycles.length
    ? cycles
        .map((row) => {
          const reject = row.rejection_reason
            ? `<div class="aviopec-reject"><strong>Inspection rejected</strong><div>${esc(row.rejection_reason)}</div><div class="mx-subtitle">${esc(row.inspector_name_snapshot || row.inspector_username || "")} · ${esc(when(row.decided_at))}</div></div>`
            : "";
          return `<div class="aviopec-event"><time>${esc(when(row.submitted_at || row.decided_at))}</time><div><b>Cycle ${esc(String(row.cycle_number))}</b> ${statusChip(row.status)}${reject}</div></div>`;
        })
        .join("")
    : emptyState("No inspection cycles yet.");
  const canDecide = latestCycle && String(latestCycle.status).toUpperCase() === "SUBMITTED" && (can("inspection.accept") || can("inspection.reject"));
  let actions = "";
  if (canDecide) {
    if (independentBlocked) {
      actions = `<p class="mx-subtitle">Independent inspection is required. You cannot accept or reject work you performed or signed.</p>`;
    } else {
      actions = `<form id="aviopecInspectForm" class="aviopec-form">
        <label>Notes / rejection reason<textarea class="mx-input" name="notes" rows="2" placeholder="Required for reject"></textarea></label>
        <div class="aviopec-actions">
          ${can("inspection.accept") ? `<button type="button" class="mx-btn aviopec-action" data-ops="accept">Accept</button>` : ""}
          ${can("inspection.reject") ? `<button type="button" class="mx-btn aviopec-danger" data-ops="reject">Reject</button>` : ""}
        </div>
      </form>`;
    }
  }
  return block("Inspection", `${list}${actions}`);
}

function renderEventList(events, emptyMessage) {
  if (!events.length) return emptyState(emptyMessage);
  return events
    .map(
      (event) =>
        `<div class="aviopec-event"><time>${esc(when(event.occurred_at))}</time><div><b>${esc(eventLabel(event))}</b><div>${esc(event.summary || "")}</div><small>${esc(event.actor_username || "")}</small></div></div>`
    )
    .join("");
}

function renderTechnicalRecordCard(record, finding) {
  const revisions = record.revisions || [];
  const amendments = record.amendments || [];
  const original = revisions.find((row) => Number(row.revision) === 1) || { snapshot: record.snapshot, closed_by: record.closed_by, closed_at: record.closed_at, revision: 1 };
  const latest = revisions.find((row) => row.is_latest) || revisions[revisions.length - 1] || original;
  const snap = latest.snapshot || record.snapshot || {};
  const findingSnap = snap.finding || {};
  const closure = snap.closure || {};
  const actions = Array.isArray(snap.maintenance_actions) ? snap.maintenance_actions : [];
  const refs = Array.isArray(snap.references) ? snap.references : [];
  const signatures = Array.isArray(snap.signatures) ? snap.signatures : [];
  const inspections = Array.isArray(snap.inspections) ? snap.inspections : [];
  const tech = signatures.find((row) => String(row.purpose || "").includes("technician")) || {};
  const insp = inspections.find((row) => String(row.status || "").toUpperCase() === "ACCEPTED") || inspections[inspections.length - 1] || {};
  return `<article class="mx-card aviopec-section">
    <div class="mx-card-header"><h3>Technical Record</h3>${statusChip("CLOSED")}</div>
    <p class="mx-mono">${esc(record.record_number)} · revision ${esc(String(record.latest_revision || record.revision || 1))}</p>
    <div class="aviopec-kv-grid">
      ${kv("Aircraft", finding?.aircraft_registration || findingSnap.aircraft_registration || findingSnap.aircraft_id)}
      ${kv("Finding", finding?.finding_number || findingSnap.finding_number)}
      ${kv("Discrepancy", findingSnap.title || finding?.title)}
      ${kv("Technician", tech.display_name_snapshot || tech.username || closure.technician || "")}
      ${kv("Technician sign-off", when(tech.signed_at))}
      ${kv("Inspector", insp.inspector_name_snapshot || insp.inspector_username || closure.inspector || "")}
      ${kv("Inspection", when(insp.decided_at || insp.submitted_at))}
      ${kv("Closed", when(record.closed_at || closure.closed_at))}
      ${kv("Closed by", record.closed_by || closure.closed_by || "")}
      ${kv("Revision", String(record.latest_revision || 1))}
    </div>
    <h4 class="oem-subhead">Work performed</h4>
    ${actions.length ? actions.map((item) => `<div class="oem-row">${esc(item.action_description || item.notes || "")}</div>`).join("") : emptyState("No work captured in this record.")}
    <h4 class="oem-subhead">References</h4>
    ${refs.length ? refs.map((row) => `<div class="oem-row">${esc(row.reference_type || "")} ${esc(row.document_number || "")} rev ${esc(row.revision || "—")}</div>`).join("") : emptyState("No references captured in this record.")}
    <h4 class="oem-subhead">Revisions</h4>
    ${revisions.map((rev) => `<div class="aviopec-event"><b>Revision ${esc(String(rev.revision))}${rev.is_latest ? " (latest)" : Number(rev.revision) === 1 ? " (original)" : ""}</b><div>${esc(rev.closed_by)} · ${esc(when(rev.closed_at))}</div></div>`).join("") || emptyState("Original closure only.")}
    <h4 class="oem-subhead">Amendments</h4>
    ${amendments.length ? amendments.map((row) => `<div class="aviopec-event aviopec-amendment"><b>${esc(row.field_path)}</b><div>Reason: ${esc(row.reason)}</div><div>${esc(row.actor_username)} · ${esc(when(row.occurred_at))}</div></div>`).join("") : emptyState("No amendments.")}
    <h4 class="oem-subhead">Original record</h4>
    <details class="aviopec-json-wrap"><summary>Original snapshot (preserved)</summary><pre class="aviopec-json">${esc(JSON.stringify((original.snapshot && original.snapshot.closure) || original.snapshot || {}, null, 2))}</pre></details>
  </article>`;
}

function bindDetailActions(host, finding, work, detail, latestCycle) {
  host.querySelector("#aviopecPriorityForm")?.addEventListener("submit", async (event) => {
    event.preventDefault();
    const priority = new FormData(event.target).get("priority");
    try {
      await opsPatch(`/findings/${finding.id}`, { priority });
      toast(`Priority updated to ${priority}.`);
      await refreshFindingDetail();
      await refreshFindingsWorkspace();
    } catch (error) {
      toast(error.message || "Priority could not be updated.");
    }
  });
  host.querySelector("#aviopecAssignForm")?.addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = event.target;
    if (form.dataset.busy === "1") return;
    form.dataset.busy = "1";
    const user = new FormData(form).get("assigned_user");
    const btn = form.querySelector("[type=submit]");
    const idleLabel = btn?.textContent || "";
    if (btn) {
      btn.disabled = true;
      btn.textContent = finding.assigned_user ? "Reassigning…" : "Assigning…";
    }
    if (!user) {
      form.dataset.busy = "0";
      if (btn) {
        btn.disabled = false;
        btn.textContent = idleLabel;
      }
      return;
    }
    try {
      await opsPost(`/findings/${finding.id}/assign`, { assigned_user: user });
      toast(`Assigned to ${user}.`);
      await refreshFindingDetail();
      await refreshFindingsWorkspace();
    } catch (error) {
      toast(error.message || "Assignment failed. Choose an active technician in this organization.");
      form.dataset.busy = "0";
      if (btn) {
        btn.disabled = false;
        btn.textContent = idleLabel;
      }
    }
  });
  host.querySelector("#aviopecWorkForm")?.addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = event.target;
    if (form.dataset.busy === "1") return;
    form.dataset.busy = "1";
    const btn = form.querySelector("[type=submit]");
    const idleLabel = btn?.textContent || "Save work";
    if (btn) {
      btn.disabled = true;
      btn.textContent = "Saving…";
    }
    const data = new FormData(form);
    if (!work) {
      form.dataset.busy = "0";
      if (btn) {
        btn.disabled = false;
        btn.textContent = idleLabel;
      }
      return;
    }
    try {
      if (["ASSIGNED", "OPEN", "REJECTED"].includes(String(work.status || "").toUpperCase()) || ["ASSIGNED", "REJECTED"].includes(finding.status)) {
        await opsPost(`/work-items/${work.id}/start`, { notes: finding.status === "REJECTED" ? "Rework started" : "Work started" });
      }
      await opsPost(`/work-items/${work.id}/maintenance-actions`, {
        action_description: String(data.get("action_description") || ""),
        notes: String(data.get("notes") || ""),
        is_corrective: data.get("is_corrective") === "on" || finding.status === "REJECTED" || finding.status === "REWORK",
      });
      toast("Work saved.");
      await refreshFindingDetail();
    } catch (error) {
      toast(error.message || "Work could not be saved. Start work first if it is still assigned.");
      form.dataset.busy = "0";
      if (btn) {
        btn.disabled = false;
        btn.textContent = idleLabel;
      }
    }
  });
  host.querySelector("#aviopecRefForm")?.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!work) return;
    const form = event.target;
    if (form.dataset.busy === "1") return;
    form.dataset.busy = "1";
    const btn = form.querySelector("[type=submit]");
    if (btn) btn.disabled = true;
    const data = new FormData(form);
    try {
      await opsPost("/references", {
        work_item_id: work.id,
        finding_id: finding.id,
        reference_type: String(data.get("reference_type") || "OTHER"),
        document_number: String(data.get("document_number") || ""),
        revision: String(data.get("revision") || ""),
        task_number: String(data.get("task_number") || ""),
        title: String(data.get("title") || ""),
        source: "internal",
      });
      toast("Technical reference linked.");
      await refreshFindingDetail();
    } catch (error) {
      toast(error.message || "Reference could not be saved.");
      form.dataset.busy = "0";
      if (btn) btn.disabled = false;
    }
  });
  host.querySelectorAll("[data-ops]").forEach((btn) => {
    btn.addEventListener("click", async (event) => {
      event.preventDefault();
      event.stopPropagation();
      if (btn.dataset.busy === "1") return;
      btn.dataset.busy = "1";
      btn.disabled = true;
      const idleLabel = btn.textContent;
      const op = btn.getAttribute("data-ops");
      const markBusy = (label) => {
        btn.textContent = label;
      };
      try {
        if (op === "start") {
          markBusy(finding.status === "REJECTED" ? "Starting rework…" : "Starting…");
          await opsPost(`/work-items/${work.id}/start`, { notes: finding.status === "REJECTED" ? "Rework started" : "Work started" });
          toast(finding.status === "REJECTED" ? "Rework started." : "Work started.");
        } else if (op === "sign") {
          if (!(await confirmAction("This is a controlled technician sign-off. Your identity, authorization, and timestamp will be recorded and cannot be edited. Continue?"))) return;
          markBusy("Signing…");
          await opsPost(`/work-items/${work.id}/sign`, { confirm: true });
          toast("Sign-off completed. Sent for inspection.");
        } else if (op === "accept") {
          if (!latestCycle) return;
          if (!(await confirmAction("Accept this inspection? This is a controlled inspector decision and will close the finding when remaining work is complete."))) return;
          markBusy("Accepting…");
          await opsPost(`/inspections/${latestCycle.id}/accept`, { confirm: true, notes: host.querySelector("[name=notes]")?.value || "" });
          toast("Inspection accepted. Finding closed.");
        } else if (op === "reject") {
          if (!latestCycle) return;
          const reason = host.querySelector("[name=notes]")?.value || "";
          if (!reason.trim()) {
            toast("A rejection reason is required.");
            return;
          }
          if (!(await confirmAction("Reject this inspection cycle? The original technician work and this inspection cycle will be preserved."))) return;
          markBusy("Rejecting…");
          await opsPost(`/inspections/${latestCycle.id}/reject`, { confirm: true, rejection_reason: reason });
          toast("Inspection rejected. Rework is required.");
        } else if (op === "reopen") {
          const reason = window.prompt("Reopen reason (required). Original closure will be preserved.");
          if (!reason) return;
          if (!(await confirmAction("Reopen this CLOSED finding? Original closure, sign-offs, inspections, and technical records will remain."))) return;
          await opsPost(`/findings/${finding.id}/reopen`, { reason });
          toast("Finding reopened.");
        }
        await refreshFindingDetail();
        await refreshFindingsWorkspace();
      } catch (error) {
        toast(error.message || "Action could not be completed.");
        try {
          await refreshFindingDetail();
        } catch {
          /* keep the current panel if reload fails */
        }
      } finally {
        btn.dataset.busy = "0";
        btn.disabled = false;
        if (document.body.contains(btn) && idleLabel) btn.textContent = idleLabel;
      }
    });
  });
}

export async function refreshQualityWorkspace() {
  setHtml("aviopecQualityQueue", loadingState("Loading inspection queue…"));
  try {
    await loadSupportLists().catch(() => {});
    const [rows, openFindings] = await Promise.all([
      opsGet("/inspections?status=SUBMITTED"),
      opsGet("/findings?status=AWAITING_INSPECTION&limit=200").catch(() => []),
    ]);
    const findingsById = Object.fromEntries(listify(openFindings).map((row) => [row.id, row]));
    const uniqueRows = [];
    const seenFindings = new Set();
    [...listify(rows)]
      .sort((a, b) => Number(b.cycle_number || 0) - Number(a.cycle_number || 0))
      .forEach((row) => {
        const key = row.finding_id || row.id;
        if (!key || seenFindings.has(key)) return;
        if (row.finding_id && !findingsById[row.finding_id]) return;
        seenFindings.add(key);
        uniqueRows.push(row);
      });
    setBreadcrumb([{ label: "Inspection" }]);
    setHtml(
      "aviopecQualityQueue",
      uniqueRows.length
        ? `<div class="mx-table-wrap"><table class="mx-table"><thead><tr><th>Finding</th><th>Aircraft</th><th>Priority</th><th>Technician</th><th>Signed</th><th>Facility</th><th></th></tr></thead><tbody>${uniqueRows
            .map((row) => {
              const finding = findingsById[row.finding_id] || {};
              return `<tr>
                <td class="mx-mono">${esc(row.finding_number || finding.finding_number || row.finding_id)}</td>
                <td>${esc(finding.aircraft_registration || finding.aircraft_id || row.aircraft_id || "")}</td>
                <td>${esc(finding.priority || "")}</td>
                <td>${esc(finding.assigned_user || "")}</td>
                <td>${esc(when(row.submitted_at))}</td>
                <td>${esc(facilityName(finding.facility_id) || finding.facility_id || "")}</td>
                <td><button type="button" class="mx-btn mx-btn-sm aviopec-action" data-finding-id="${esc(row.finding_id)}" data-insp="${esc(row.id)}">Open</button></td>
              </tr>`;
            })
            .join("")}</tbody></table></div>`
        : emptyState("No findings awaiting inspection.")
    );
    document.querySelectorAll("#aviopecQualityQueue [data-finding-id]").forEach((btn) => {
      btn.addEventListener("click", () => openFinding(btn.getAttribute("data-finding-id"), "Inspection"));
    });
  } catch (error) {
    setHtml("aviopecQualityQueue", emptyState(error.message || "Inspection queue unavailable."));
  }
}

export async function refreshRecordsWorkspace() {
  setBreadcrumb([{ label: "Technical Records" }]);
  setHtml("aviopecRecordsBody", loadingState("Loading technical records…"));
  try {
    const rows = listify(await opsGet("/technical-records"));
    setHtml(
      "aviopecRecordsBody",
      rows
        .map(
          (row) =>
            `${renderTechnicalRecordCard(row)}<div class="aviopec-actions" style="margin:8px 0 18px">
              ${can("technical_record.amend") ? `<button type="button" class="mx-btn aviopec-action aviopec-danger" data-amend="${esc(row.id)}">Amend record</button>` : ""}
            </div>`
        )
        .join("") || emptyState("No technical records available.")
    );
    document.querySelectorAll("[data-amend]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        if (btn.dataset.busy === "1") return;
        const amended = window.prompt("Amended information (original snapshot is kept)");
        if (!amended) return;
        const reason = window.prompt("Amendment reason (required)");
        if (!reason) return;
        if (!(await confirmAction("Create a controlled amendment? The original technical record will not be overwritten."))) return;
        btn.dataset.busy = "1";
        btn.disabled = true;
        try {
          await opsPost(`/technical-records/${btn.getAttribute("data-amend")}/amendments`, {
            amended_value: amended,
            reason,
            field_path: "notes",
          });
          toast("Amendment recorded.");
          await refreshRecordsWorkspace();
        } catch (error) {
          toast(error.message);
          btn.dataset.busy = "0";
          btn.disabled = false;
        }
      });
    });
  } catch (error) {
    setHtml("aviopecRecordsBody", emptyState(error.message || "Technical records unavailable."));
  }
}

export async function refreshTimelineWorkspace() {
  const aircraftId = String(window.__aviopecTimelineAircraft || "ac-c-gavp");
  setBreadcrumb([{ label: "Aircraft", goto: "aircraft" }, { label: "Timeline" }]);
  setHtml("aviopecTimelineBody", loadingState("Loading timeline…"));
  try {
    const rows = timelineEvents(listify(await opsGet(`/aircraft/${encodeURIComponent(aircraftId)}/timeline`))).slice().reverse();
    setHtml("aviopecTimelineBody", renderEventList(rows, "No operational timeline events yet.") || emptyState("No operational timeline events yet."));
  } catch (error) {
    setHtml("aviopecTimelineBody", emptyState(error.message || "Timeline unavailable."));
  }
}

export async function refreshAiAssist() {
  const host = document.getElementById("aviopecAiBody");
  if (!host) return;
  host.innerHTML = `
    <p class="mx-subtitle">Advisory only. AVIOPEC AI cannot sign, inspect, close, or certify work.</p>
    <form id="aviopecAiForm" class="aviopec-form">
      <label>Symptom / query<textarea class="mx-input" name="text" rows="3" required placeholder="MFD2 does not display CURRENT Graphical WX after database upload."></textarea></label>
      <button type="submit" class="mx-btn aviopec-action">Ask assistant</button>
    </form>
    <div id="aviopecAiResult"></div>`;
  host.querySelector("form")?.addEventListener("submit", async (event) => {
    event.preventDefault();
    const text = new FormData(event.target).get("text");
    try {
      const result = await opsPost("/ops/ai/assist", { text });
      document.getElementById("aviopecAiResult").innerHTML = `
        <article class="mx-card"><p><strong>Disclaimer</strong> — ${esc(result.disclaimer)}</p>
        <p>Possible ATA: ${esc((result.possible_ata || []).join(", ") || "none")}</p>
        <p>Similar findings: ${esc(String((result.similar_findings || []).length))}</p>
        <p>Cited procedures (tenant records only): ${(result.relevant_procedures || [])
          .map((r) => `${esc(r.reference_type)} ${esc(r.document_number)}`)
          .join(", ") || "none stored"}</p>
        <ul>${(result.notes || []).map((n) => `<li>${esc(n)}</li>`).join("")}</ul></article>`;
    } catch (error) {
      toast(error.message);
    }
  });
}

function applySessionToNav(session) {
  profile = session;
  window.__aviopecGranted = Array.isArray(session.permissions) ? session.permissions : [];
  if (session.session_role === "Administrator") window.__aviopecGranted = ["*"];
  window.__aviopecRole = session.aviopec_role || "";
  window.__aviopecProductNav = Boolean(session.aviopec_role);
  setAviopecProductNav(Boolean(session.aviopec_role));
  document.body.classList.toggle("aviopec-product", Boolean(session.aviopec_role));
  window.dispatchEvent(new Event("aviopec-nav"));
}

export async function refreshAviopecSession() {
  try {
    profile = await opsGet("/ops/me");
    applySessionToNav(profile);
  } catch {
    delete window.__aviopecGranted;
    setAviopecProductNav(false);
    document.body.classList.remove("aviopec-product");
    window.dispatchEvent(new Event("aviopec-nav"));
  }
}

export function initializeAviopec() {
  if (!window.__aviopecBound) {
    window.__aviopecBound = true;
    document.getElementById("aviopecFindingApply")?.addEventListener("click", () => refreshFindingsWorkspace());
    document.getElementById("aviopecFindingSearch")?.addEventListener("keydown", (e) => {
      if (e.key === "Enter") refreshFindingsWorkspace();
    });
    document.getElementById("aviopecFindingFilters")?.addEventListener("click", (event) => {
      const btn = event.target?.closest?.("[data-finding-filter]");
      if (!btn) return;
      const filter = btn.getAttribute("data-finding-filter") || "ALL";
      window.__aviopecFindingStatus = filter === "ALL" ? "" : filter === "REJECTED_REWORK" ? "REJECTED" : filter;
      gotoFindings({ status: window.__aviopecFindingStatus, aircraft: window.__aviopecFindingAircraft });
    });
  }
  return refreshAviopecSession().then(() => {
    const hash = (location.hash || "").replace(/^#\/?/, "");
    if (window.__aviopecProductNav && (!hash || hash === "home")) {
      location.hash = "#/aviopecDash";
    }
  });
}

export const AVIOPEC_LOADERS = {
  aviopecDash: refreshAviopecDashboard,
  findings: async () => {
    try {
      profile = await opsGet("/ops/me");
      applySessionToNav(profile);
    } catch {
      /* permission banner is rendered by create/list */
    }
    await loadSupportLists().catch(() => {});
    await refreshFindingCreate();
    await refreshFindingsWorkspace();
    await refreshFindingDetail();
  },
  myWork: refreshMyWorkWorkspace,
  quality: refreshQualityWorkspace,
  technicalRecords: refreshRecordsWorkspace,
  aviopecTimeline: refreshTimelineWorkspace,
  aviopecAi: refreshAiAssist,
};

setOpsFindingOpener(openFinding);
