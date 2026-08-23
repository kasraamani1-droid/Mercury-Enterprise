import { esc } from "../utils.js";

function chip(status) {
  return `<span class="aviopec-status">${esc(String(status || "—").toUpperCase())}</span>`;
}

export function renderOpsFindingWorkspace(session, record, bundle) {
  const finding = record?.finding || record;
  const work = (record?.work_items || bundle?.opsWorkItems || []).map(
    (w) => `<div><b>#${esc(String(w.sequence_number))}</b> ${esc(w.title)} ${chip(w.status)}</div>`
  ).join("");
  const actions = (record?.maintenance_actions || []).map(
    (a) => `<div>${esc(a.technician_name || a.technician_username)} — ${esc(a.action_description)}</div>`
  ).join("");
  const refs = (record?.references || []).map(
    (r) => `<div>${esc(r.reference_type)} ${esc(r.document_number)} rev ${esc(r.revision || "—")}</div>`
  ).join("");
  const inspections = (record?.inspections || []).map(
    (i) => `<div>Cycle ${esc(String(i.cycle_number))} ${chip(i.status)} ${esc(i.rejection_reason || "")}</div>`
  ).join("");
  return `
    <article class="mx-card">
      <div class="mx-card-header"><h3>${esc(finding.finding_number || session.id)}</h3>${chip(finding.status)}</div>
      <p class="mx-title">${esc(finding.title || "")}</p>
      <p class="mx-subtitle">${esc(finding.aircraft_registration || finding.aircraft_id || "")} · ATA ${esc(finding.ata_chapter || "—")} · ${esc(finding.priority || "")}</p>
      <p>${esc(finding.description || "")}</p>
      <p class="mx-subtitle">Use the Findings workspace for assign / sign / inspect actions. This object view is read-trace.</p>
    </article>
    <article class="mx-card" style="margin-top:12px"><div class="mx-card-header"><h3>Work items</h3></div>${work || '<div class="mx-empty">None</div>'}</article>
    <article class="mx-card" style="margin-top:12px"><div class="mx-card-header"><h3>Maintenance actions</h3></div>${actions || '<div class="mx-empty">None</div>'}</article>
    <article class="mx-card" style="margin-top:12px"><div class="mx-card-header"><h3>References</h3></div>${refs || '<div class="mx-empty">None</div>'}</article>
    <article class="mx-card" style="margin-top:12px"><div class="mx-card-header"><h3>Inspection cycles</h3></div>${inspections || '<div class="mx-empty">None</div>'}</article>
  `;
}

export function renderAircraftOpsFindings(session, bundle) {
  const rows = bundle?.opsFindings || [];
  const timeline = bundle?.opsTimeline || [];
  const findingsHtml = rows.length
    ? `<div class="mx-table-wrap"><table class="mx-table"><thead><tr><th>Number</th><th>Title</th><th>Status</th><th>ATA</th></tr></thead><tbody>${rows
        .map(
          (f) => `<tr class="we-row-open" data-we-open="opsFinding:${esc(f.id)}" data-we-label="${esc(f.finding_number || f.id)}">
            <td class="mx-mono">${esc(f.finding_number)}</td>
            <td>${esc(f.title)}</td>
            <td>${chip(f.status)}</td>
            <td>${esc(f.ata_chapter || "—")}</td>
          </tr>`
        )
        .join("")}</tbody></table></div>`
    : `<div class="mx-empty">${esc(bundle?.opsFindingsLoad?.error || "No operational findings for this aircraft.")}</div>`;
  const events = timeline
    .map(
      (e) =>
        `<div class="aviopec-event"><time>${esc(String(e.occurred_at || "").replace("T", " ").slice(0, 16))}</time><div><b>${esc(e.event_type)}</b><div>${esc(e.summary || "")}</div></div></div>`
    )
    .join("");
  return `
    <article class="mx-card">
      <div class="mx-card-header"><h3>Operational findings</h3></div>
      ${findingsHtml}
    </article>
    <article class="mx-card" style="margin-top:14px">
      <div class="mx-card-header"><h3>Aircraft timeline</h3></div>
      ${events || '<div class="mx-empty">No AVIOPEC timeline events yet.</div>'}
    </article>
  `;
}
