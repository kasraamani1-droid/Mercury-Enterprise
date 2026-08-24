import { esc } from "../utils.js";

function chip(status) {
  const value = String(status || "").toUpperCase();
  const label = value.replaceAll("_", " ");
  return `<span class="aviopec-status">${esc(label || "Unknown")}</span>`;
}

function when(value) {
  if (!value) return "";
  return String(value).replace("T", " ").slice(0, 16);
}

function kv(label, value) {
  const text = value == null || String(value).trim() === "" ? "Not on file" : String(value);
  return `<div class="oem-kv"><span class="mx-label">${esc(label)}</span><div>${esc(text)}</div></div>`;
}

function empty(message) {
  return `<div class="mx-empty">${esc(message)}</div>`;
}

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

function openStatus(status) {
  const value = String(status || "").toUpperCase();
  return !["CLOSED", "CANCELLED"].includes(value);
}

function manufacturerSlug(name) {
  const n = String(name || "").toLowerCase();
  const pairs = [
    ["gulfstream", "gulfstream"],
    ["bombardier", "bombardier"],
    ["collins", "collins"],
    ["honeywell", "honeywell"],
    ["pratt & whitney", "pratt_whitney"],
    ["pratt and whitney", "pratt_whitney"],
    ["rolls-royce", "rolls_royce"],
    ["rolls royce", "rolls_royce"],
    ["ge aerospace", "ge_aerospace"],
    ["airbus", "airbus"],
    ["boeing", "boeing"],
    ["embraer", "embraer"],
    ["garmin", "garmin"],
    ["safran", "safran"],
    ["bell", "bell"],
    ["atr", "atr"],
  ];
  for (const [needle, slug] of pairs) {
    if (n.includes(needle)) return slug;
  }
  return "";
}

function aircraftIdentity(record, session) {
  return {
    registration: record?.current_registration || record?.registration || session?.label || session?.id || "",
    manufacturer: record?.manufacturer || "",
    model: record?.model || record?.model_name || "",
    serial: record?.serial_number || record?.manufacturer_serial || "",
    facility: record?.facility_id || record?.home_base_site_id || record?.current_location || "",
    status: record?.status || record?.status_code || "",
    id: session?.id || record?.id || "",
  };
}

function findingRows(bundle, predicate, emptyMessage) {
  const rows = (bundle?.opsFindings || []).filter(predicate);
  if (!rows.length) return empty(emptyMessage);
  return `<div class="mx-table-wrap"><table class="mx-table"><thead><tr><th>Number</th><th>Title</th><th>Status</th><th>Priority</th><th>Assigned</th></tr></thead><tbody>${rows
    .map(
      (f) => `<tr class="we-row-open" data-we-open="opsFinding:${esc(f.id)}" data-we-label="${esc(f.finding_number || f.id)}">
        <td class="mx-mono">${esc(f.finding_number)}</td>
        <td>${esc(f.title)}</td>
        <td>${chip(f.status)}</td>
        <td>${esc(f.priority || "")}</td>
        <td>${esc(f.assigned_user || "Unassigned")}</td>
      </tr>`
    )
    .join("")}</tbody></table></div>`;
}

export function renderOpsFindingWorkspace(session, record, bundle) {
  const finding = record?.finding || record;
  const work = (record?.work_items || bundle?.opsWorkItems || [])
    .map((w) => `<div><b>#${esc(String(w.sequence_number))}</b> ${esc(w.title)} ${chip(w.status)}</div>`)
    .join("");
  const actions = (record?.maintenance_actions || [])
    .map((a) => `<div>${esc(a.technician_name || a.technician_username)} — ${esc(a.action_description)}</div>`)
    .join("");
  const refs = (record?.references || [])
    .map((r) => `<div>${esc(r.reference_type)} ${esc(r.document_number)} rev ${esc(r.revision || "—")}</div>`)
    .join("");
  const inspections = (record?.inspections || [])
    .map((i) => `<div>Cycle ${esc(String(i.cycle_number))} ${chip(i.status)} ${esc(i.rejection_reason || "")}</div>`)
    .join("");
  return `
    <article class="mx-card">
      <div class="mx-card-header"><h3>${esc(finding.finding_number || session.id)}</h3>${chip(finding.status)}</div>
      <p class="mx-title">${esc(finding.title || "")}</p>
      <p class="mx-subtitle">${esc(finding.aircraft_registration || finding.aircraft_id || "")} · ATA ${esc(finding.ata_chapter || "—")} · ${esc(finding.priority || "")}</p>
      <p>${esc(finding.description || "")}</p>
      <p class="mx-subtitle">Use the Findings workspace for assign / sign / inspect actions.</p>
      <div class="aviopec-actions"><button type="button" class="mx-btn aviopec-action" data-ux2-goto="findings">Open in Findings</button></div>
    </article>
    <article class="mx-card" style="margin-top:12px"><div class="mx-card-header"><h3>Work items</h3></div>${work || empty("None")}</article>
    <article class="mx-card" style="margin-top:12px"><div class="mx-card-header"><h3>Maintenance actions</h3></div>${actions || empty("None")}</article>
    <article class="mx-card" style="margin-top:12px"><div class="mx-card-header"><h3>References</h3></div>${refs || empty("None")}</article>
    <article class="mx-card" style="margin-top:12px"><div class="mx-card-header"><h3>Inspection cycles</h3></div>${inspections || empty("None")}</article>
  `;
}

export function renderAircraftOpsHeader(session, record, bundle) {
  const ac = aircraftIdentity(record, session);
  const findings = bundle?.opsFindings || [];
  const open = findings.filter((row) => openStatus(row.status));
  const inspect = findings.filter((row) => String(row.status).toUpperCase() === "AWAITING_INSPECTION");
  return `
    <article class="mx-card aviopec-finding-header">
      <div class="mx-card-header"><h3>${esc(ac.registration)}</h3>${chip(ac.status)}</div>
      <div class="aviopec-kv-grid">
        ${kv("Manufacturer", ac.manufacturer)}
        ${kv("Model", ac.model)}
        ${kv("Serial Number", ac.serial)}
        ${kv("Facility", ac.facility)}
        ${kv("Status", ac.status)}
        ${kv("Open findings", String(open.length))}
        ${kv("Awaiting inspection", String(inspect.length))}
      </div>
      <div class="aviopec-actions">
        <button type="button" class="mx-btn aviopec-action" data-ux2-goto="findings?create=${esc(ac.id)}">Create finding</button>
        <button type="button" class="mx-btn mx-btn-ghost" data-ux2-goto="findings?aircraft=${esc(ac.id)}">Findings workspace</button>
      </div>
    </article>`;
}

export function renderAircraftOpsOverview(session, record, bundle) {
  return `
    ${renderAircraftOpsHeader(session, record, bundle)}
    <article class="mx-card" style="margin-top:14px">
      <div class="mx-card-header"><h3>Open Findings</h3></div>
      ${findingRows(bundle, (row) => openStatus(row.status), "No open findings for this aircraft.")}
    </article>
  `;
}

export function renderAircraftOpsFindings(session, record, bundle) {
  const rows = (bundle?.opsFindings || []).filter((row) => openStatus(row.status));
  const error = bundle?.opsFindingsLoad?.error;
  return `
    ${renderAircraftOpsHeader(session, record, bundle)}
    <article class="mx-card" style="margin-top:14px">
      <div class="mx-card-header"><h3>Open Findings</h3></div>
      ${rows.length ? findingRows({ opsFindings: rows }, () => true, "No open findings for this aircraft.") : empty(error || "No open findings for this aircraft.")}
    </article>
  `;
}

export function renderAircraftOpsWork(session, bundle) {
  const rows = (bundle?.opsFindings || []).filter((row) =>
    ["ASSIGNED", "IN_WORK", "REJECTED", "REWORK", "AWAITING_INSPECTION"].includes(String(row.status || "").toUpperCase())
  );
  return `
    <article class="mx-card">
      <div class="mx-card-header"><h3>Work</h3></div>
      ${findingRows({ opsFindings: rows }, () => true, "No work currently in progress for this aircraft.")}
    </article>
  `;
}

export function renderAircraftOpsRecords(session, bundle) {
  const rows = bundle?.opsRecords || [];
  if (!rows.length) {
    return `<article class="mx-card"><div class="mx-card-header"><h3>Technical Records</h3></div>${empty(bundle?.opsRecordsLoad?.error || "No technical records available.")}</article>`;
  }
  return `
    <article class="mx-card">
      <div class="mx-card-header"><h3>Technical Records</h3></div>
      <div class="mx-table-wrap"><table class="mx-table"><thead><tr><th>Record</th><th>Finding</th><th>Closed</th><th>Revision</th></tr></thead><tbody>
        ${rows
          .map(
            (row) => `<tr>
              <td class="mx-mono">${esc(row.record_number || row.id)}</td>
              <td>${esc(
                row.finding_number ||
                  (bundle?.opsFindings || []).find((f) => String(f.id) === String(row.finding_id))?.finding_number ||
                  row.finding_id ||
                  ""
              )}</td>
              <td>${esc(when(row.closed_at))}</td>
              <td>${esc(String(row.latest_revision || row.revision || 1))}</td>
            </tr>`
          )
          .join("")}
      </tbody></table></div>
      <div class="aviopec-actions"><button type="button" class="mx-btn aviopec-action" data-ux2-goto="technicalRecords">View Technical Record</button></div>
    </article>
  `;
}

export function renderAircraftOpsTimeline(session, bundle) {
  window.__aviopecTimelineAircraft = session.id;
  const events = (bundle?.opsTimeline || [])
    .filter((event) => TIMELINE_KEEP.has(String(event.event_type || "").toUpperCase()))
    .slice()
    .reverse();
  const body = events.length
    ? events
        .map((event) => {
          const type = String(event.event_type || "").toUpperCase();
          const label = TIMELINE_LABEL[type] || event.label || event.summary || type;
          return `<div class="aviopec-event"><time>${esc(when(event.occurred_at))}</time><div><b>${esc(label)}</b><div>${esc(event.summary || "")}</div><small>${esc(event.actor_username || "")}</small></div></div>`;
        })
        .join("")
    : empty(bundle?.opsTimelineLoad?.error || "No operational timeline events yet.");
  return `<article class="mx-card"><div class="mx-card-header"><h3>Aircraft Timeline</h3></div>${body}</article>`;
}

export function renderAircraftOpsManufacturer(session, record) {
  const name = record?.manufacturer || "";
  const slug = manufacturerSlug(name);
  const link = slug
    ? `<button type="button" class="mx-btn aviopec-action" data-ux2-goto="oem/${esc(slug)}">Open manufacturer workspace</button>`
    : "";
  return `
    <article class="mx-card">
      <div class="mx-card-header"><h3>Manufacturer</h3></div>
      ${name ? `<p class="mx-title">${esc(name)}</p><p class="mx-subtitle">${esc(record?.model || record?.model_name || "")}</p>${link}` : empty("No manufacturer on file for this aircraft.")}
    </article>
  `;
}
