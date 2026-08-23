import { esc, toast } from "./utils.js";
import { API_BASE } from "./config.js";
import { notifyAuthRequired } from "./api.js";
import { openObject } from "./workspace-engine/index.js";

let profile = null;
let dashboard = null;
let findings = [];
let selectedId = "";

async function opsGet(path) {
  const response = await fetch(`${API_BASE}${path}`, { credentials: "include" });
  if (response.status === 401) notifyAuthRequired();
  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const body = await response.json();
      detail = body.detail || detail;
    } catch {
      /* ignore */
    }
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return response.json();
}

async function opsPost(path, body) {
  const response = await fetch(`${API_BASE}${path}`, {
    credentials: "include",
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body || {}),
  });
  if (response.status === 401) notifyAuthRequired();
  let data = null;
  try {
    data = await response.json();
  } catch {
    data = null;
  }
  if (!response.ok) {
    const detail = data?.detail || `Request failed (${response.status})`;
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return data;
}

function setHtml(id, html) {
  const node = document.getElementById(id);
  if (node) node.innerHTML = html;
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
  return `<span class="aviopec-status aviopec-status-${tone}">${esc(value || "—")}</span>`;
}

function can(perm) {
  return Boolean(profile?.permissions?.includes(perm) || profile?.session_role === "Administrator");
}

function confirmAction(message) {
  return window.confirm(message);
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

function table(headers, rows) {
  if (!rows.length) return `<div class="mx-empty">No records.</div>`;
  return `<div class="mx-table-wrap"><table class="mx-table"><thead><tr>${headers
    .map((h) => `<th>${h}</th>`)
    .join("")}</tr></thead><tbody>${rows.join("")}</tbody></table></div>`;
}

export async function refreshAviopecDashboard(targetId = "aviopecDashBody") {
  try {
    profile = await opsGet("/ops/me");
    dashboard = await opsGet("/ops/dashboard");
    window.__aviopecGranted = Array.isArray(profile.permissions) ? profile.permissions : [];
    if (profile.session_role === "Administrator") window.__aviopecGranted = ["*"];
    window.dispatchEvent(new Event("aviopec-nav"));
  } catch (error) {
    setHtml(targetId, `<div class="mx-empty">${esc(error.message)}</div>`);
    return;
  }
  const role = dashboard.role || profile.aviopec_role;
  const kpi = (label, value, hint) =>
    `<article class="mx-kpi"><div class="mx-label">${esc(label)}</div><div class="mx-kpi-value">${esc(String(value ?? "—"))}</div><div class="mx-kpi-hint">${esc(hint || "")}</div></article>`;
  const summary = dashboard.summary || {};
  let queues = "";
  if (role === "inspector") {
    queues = `
      ${section("Awaiting inspection", dashboard.awaiting_inspection, inspectRow)}
      ${section("Reinspection required", dashboard.reinspection, inspectRow)}
      ${section("Recently accepted", dashboard.recently_accepted, inspectRow)}
      ${section("Recently rejected", dashboard.recently_rejected, inspectRow)}`;
  } else if (role === "technician") {
    queues = `
      ${section("My work", dashboard.my_work, workRow)}
      ${section("In progress", dashboard.in_progress, workRow)}
      ${section("Returned / rejected", dashboard.rejected, workRow)}
      ${section("Assigned findings", dashboard.assigned_findings, (f) => `<div class="aviopec-queue-item" data-finding-id="${esc(f.id)}"><b>${esc(f.finding_number)}</b> ${esc(f.title)} ${statusChip(f.status)}</div>`)}`;
  } else {
    queues = `
      ${section("Unassigned findings", dashboard.unassigned, (f) => `<div class="aviopec-queue-item" data-finding-id="${esc(f.id)}"><b>${esc(f.finding_number)}</b> ${esc(f.title)}</div>`)}
      ${section("Open findings", (dashboard.open_findings || []).slice(0, 12), (f) => `<div class="aviopec-queue-item" data-finding-id="${esc(f.id)}"><b>${esc(f.finding_number)}</b> ${statusChip(f.status)} ${esc(f.title)}</div>`)}
      ${section("Awaiting inspection", dashboard.awaiting_inspection, inspectRow)}
      ${section("Blocked work", dashboard.blocked, workRow)}
      ${section("AOG / critical", dashboard.aog_critical, (f) => `<div class="aviopec-queue-item" data-finding-id="${esc(f.id)}"><b>${esc(f.finding_number)}</b> ${esc(f.priority)} ${esc(f.title)}</div>`)}
      ${workload(dashboard.workload)}`;
  }
  setHtml(
    targetId,
    `<p class="mx-subtitle">Signed in as ${esc(profile.username)} · ${esc(role)} · ${esc(profile.organization_id)}</p>
    <div class="mx-grid mx-grid-4" style="margin:12px 0 18px">${kpi("Open findings", summary.open_findings, "Active lifecycle")}
      ${kpi("Awaiting inspection", summary.awaiting_inspection, "Quality queue")}
      ${kpi("Rejected / rework", summary.rejected, "Returned to technician")}
      ${kpi("Closed", summary.closed, "Technical records")}</div>
    ${queues}`
  );
  bindFindingClicks(document.getElementById(targetId));
}

function section(title, items, render) {
  const rows = (items || []).slice(0, 12).map(render).join("") || `<div class="mx-empty">None</div>`;
  return `<article class="mx-card" style="margin-bottom:14px"><div class="mx-card-header"><h3>${esc(title)}</h3></div>${rows}</article>`;
}

function workRow(item) {
  return `<div class="aviopec-queue-item" data-finding-id="${esc(item.finding_id)}"><b>Step ${esc(String(item.sequence_number))}</b> ${esc(item.title)} ${statusChip(item.status)}</div>`;
}

function inspectRow(item) {
  return `<div class="aviopec-queue-item" data-finding-id="${esc(item.finding_id)}"><b>${esc(item.finding_number || item.id)}</b> cycle ${esc(String(item.cycle_number))} ${statusChip(item.status)}</div>`;
}

function workload(rows) {
  const body = (rows || []).map((w) => `<div>${esc(w.username)} · ${esc(String(w.open_items))} open</div>`).join("") || `<div class="mx-empty">No assigned workload</div>`;
  return `<article class="mx-card"><div class="mx-card-header"><h3>Workload by technician</h3></div>${body}</article>`;
}

function bindFindingClicks(root) {
  root?.querySelectorAll("[data-finding-id]").forEach((node) => {
    node.addEventListener("click", () => {
      selectedId = node.getAttribute("data-finding-id");
      openObject("opsFinding", selectedId, { label: "Finding" });
      refreshFindingDetail();
    });
  });
}

export async function refreshFindingsWorkspace() {
  const q = document.getElementById("aviopecFindingSearch")?.value || "";
  const status = document.getElementById("aviopecFindingStatus")?.value || "";
  const params = new URLSearchParams();
  if (q) params.set("q", q);
  if (status) params.set("status", status);
  try {
    findings = await opsGet(`/findings?${params.toString()}`);
  } catch (error) {
    setHtml("aviopecFindingTable", `<div class="mx-empty">${esc(error.message)}</div>`);
    return;
  }
  setHtml(
    "aviopecFindingTable",
    table(
      ["Number", "Aircraft", "Title", "ATA", "Status", "Priority", "Assigned"],
      findings.map(findingRow)
    )
  );
  document.querySelectorAll("#aviopecFindingTable [data-finding-id]").forEach((row) => {
    row.addEventListener("click", () => {
      selectedId = row.getAttribute("data-finding-id");
      const rec = findings.find((f) => f.id === selectedId);
      openObject("opsFinding", selectedId, { label: rec?.finding_number || "Finding" });
      refreshFindingDetail();
    });
  });
}

async function loadAircraftOptions() {
  try {
    const rows = await opsGet("/fleet/aircraft?limit=50");
    const list = Array.isArray(rows) ? rows : rows.items || [];
    return list
      .map(
        (a) =>
          `<option value="${esc(a.id)}">${esc(a.current_registration || a.serial_number || a.id)} · ${esc(a.model || a.model_id || "")}</option>`
      )
      .join("");
  } catch {
    return `<option value="ac-c-gavp">C-GAVP Challenger 3500</option>`;
  }
}

export async function refreshFindingCreate() {
  const opts = await loadAircraftOptions();
  const host = document.getElementById("aviopecCreateFinding");
  if (!host) return;
  host.innerHTML = `
    <form id="aviopecFindingForm" class="aviopec-form">
      <label>Aircraft<select class="mx-input" name="aircraft_id" required>${opts}</select></label>
      <label>Title<input class="mx-input" name="title" required maxlength="300" placeholder="Graphical WX current database not displayed on MFD2" /></label>
      <label>Description<textarea class="mx-input" name="description" rows="3"></textarea></label>
      <div class="aviopec-form-grid">
        <label>ATA<input class="mx-input" name="ata_chapter" placeholder="46" /></label>
        <label>Zone<input class="mx-input" name="aircraft_zone" placeholder="Cockpit / MFD2" /></label>
        <label>Priority<select class="mx-input" name="priority"><option>NORMAL</option><option>HIGH</option><option>CRITICAL</option><option>AOG</option><option>LOW</option></select></label>
        <label>Severity<select class="mx-input" name="severity"><option>MINOR</option><option>MAJOR</option><option>CRITICAL</option></select></label>
      </div>
      <button type="submit" class="mx-btn aviopec-action">Create finding</button>
    </form>`;
  host.querySelector("form")?.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!can("finding.create")) {
      toast("You do not have permission to create findings");
      return;
    }
    const form = new FormData(event.target);
    try {
      const created = await opsPost("/findings", Object.fromEntries(form.entries()));
      toast(`Finding ${created.finding_number} created`);
      selectedId = created.id;
      await refreshFindingsWorkspace();
      await refreshFindingDetail();
    } catch (error) {
      toast(error.message);
    }
  });
}

export async function refreshFindingDetail() {
  const host = document.getElementById("aviopecFindingDetail");
  if (!host) return;
  if (!selectedId) {
    host.innerHTML = `<div class="mx-empty">Select a finding.</div>`;
    return;
  }
  let detail;
  try {
    detail = await opsGet(`/findings/${encodeURIComponent(selectedId)}`);
  } catch (error) {
    host.innerHTML = `<div class="mx-empty">${esc(error.message)}</div>`;
    return;
  }
  const f = detail.finding;
  const work = detail.work_items[0];
  host.innerHTML = `
    <article class="mx-card">
      <div class="mx-card-header"><h3>${esc(f.finding_number)}</h3>${statusChip(f.status)}</div>
      <p class="mx-title">${esc(f.title)}</p>
      <p class="mx-subtitle">${esc(f.aircraft_registration || f.aircraft_id)} · ATA ${esc(f.ata_chapter || "—")} · ${esc(f.priority)} · assigned ${esc(f.assigned_user || "—")}</p>
      <p>${esc(f.description || "")}</p>
      <div class="aviopec-actions">${actionButtons(f, work)}</div>
    </article>
    ${block("Work items", detail.work_items.map((w) => `<div><b>#${w.sequence_number}</b> ${esc(w.title)} ${statusChip(w.status)}</div>`).join(""))}
    ${block("Maintenance actions", detail.maintenance_actions.map((a) => `<div><b>${esc(a.technician_name || a.technician_username)}</b> ${esc(a.action_description)} ${a.is_corrective ? statusChip("CORRECTIVE") : ""}</div>`).join(""))}
    ${block("Technical references", detail.references.map((r) => `<div>${esc(r.reference_type)} ${esc(r.document_number)} rev ${esc(r.revision || "—")} — ${esc(r.title)}</div>`).join(""))}
    ${block("Attachments", detail.attachments.map((a) => `<div>${esc(a.filename)} · ${esc(a.file_type)}</div>`).join(""))}
    ${block("Signatures", detail.signatures.map((s) => `<div>${esc(s.purpose)} · ${esc(s.display_name_snapshot)} · rev ${esc(String(s.record_revision))} · ${esc(s.signed_at || "")}</div>`).join(""))}
    ${block("Inspection cycles", detail.inspections.map((i) => `<div>Cycle ${esc(String(i.cycle_number))} ${statusChip(i.status)} ${esc(i.rejection_reason || i.notes || "")}</div>`).join(""))}
    ${block("Timeline", detail.events.map((e) => `<div class="aviopec-event"><time>${esc((e.occurred_at || "").replace("T", " ").slice(0, 16))}</time><b>${esc(e.event_type)}</b> ${esc(e.summary)}</div>`).join(""))}
    ${detail.technical_record ? `<article class="mx-card"><div class="mx-card-header"><h3>Technical record</h3></div><p class="mx-mono">${esc(detail.technical_record.record_number)}</p><pre class="aviopec-json">${esc(JSON.stringify(detail.technical_record.snapshot.closure || {}, null, 2))}</pre></article>` : ""}
  `;
  bindDetailActions(host, f, work, detail);
}

function block(title, inner) {
  return `<article class="mx-card" style="margin-top:12px"><div class="mx-card-header"><h3>${esc(title)}</h3></div>${inner || '<div class="mx-empty">None</div>'}</article>`;
}

function actionButtons(finding, work) {
  const buttons = [];
  if (can("finding.assign") && ["OPEN", "ASSIGNED"].includes(finding.status)) {
    buttons.push(`<button type="button" class="mx-btn aviopec-action" data-ops="assign">Assign to technician</button>`);
  }
  if (can("work.perform") && work) {
    buttons.push(`<button type="button" class="mx-btn aviopec-action" data-ops="start">Start work</button>`);
    buttons.push(`<button type="button" class="mx-btn aviopec-action" data-ops="action">Record maintenance action</button>`);
    buttons.push(`<button type="button" class="mx-btn aviopec-action" data-ops="reference">Add technical reference</button>`);
    buttons.push(`<button type="button" class="mx-btn aviopec-action" data-ops="attach">Add attachment metadata</button>`);
    buttons.push(`<button type="button" class="mx-btn aviopec-action" data-ops="complete">Complete work</button>`);
  }
  if (can("work.sign") && work) {
    buttons.push(`<button type="button" class="mx-btn aviopec-action" data-ops="sign">Technician sign-off</button>`);
  }
  return buttons.join("");
}

function bindDetailActions(host, finding, work, detail) {
  host.querySelectorAll("[data-ops]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const op = btn.getAttribute("data-ops");
      try {
        if (op === "assign") {
          const user = window.prompt("Assign to username", "aviopec-tech");
          if (!user) return;
          await opsPost(`/findings/${finding.id}/assign`, { assigned_user: user });
        } else if (op === "start") {
          await opsPost(`/work-items/${work.id}/start`, { notes: "Work started" });
        } else if (op === "action") {
          const desc = window.prompt("Action description");
          if (!desc) return;
          await opsPost(`/work-items/${work.id}/maintenance-actions`, { action_description: desc, is_corrective: finding.status === "REJECTED" || finding.status === "REWORK" });
        } else if (op === "reference") {
          const doc = window.prompt("Synthetic document number", "S100-462001D");
          if (!doc) return;
          await opsPost("/references", {
            work_item_id: work.id,
            reference_type: "FTP",
            document_number: doc,
            title: "Synthetic demo procedure",
            revision: "D",
            source: "internal_demo",
          });
        } else if (op === "attach") {
          await opsPost("/attachments", {
            entity_type: "work_item",
            entity_id: work.id,
            filename: "evidence.png",
            file_type: "photo",
            storage_path: "demo://synthetic/evidence.png",
            description: "Synthetic attachment metadata",
          });
        } else if (op === "complete") {
          await opsPost(`/work-items/${work.id}/complete`, { actual_hours: "1.0" });
        } else if (op === "sign") {
          if (!confirmAction("Submit an immutable technician sign-off for this work item?")) return;
          await opsPost(`/work-items/${work.id}/sign`, { confirm: true });
        }
        toast("Updated");
        await refreshFindingDetail();
        await refreshFindingsWorkspace();
      } catch (error) {
        toast(error.message);
      }
    });
  });
}

export async function refreshQualityWorkspace() {
  try {
    const rows = await opsGet("/inspections?status=SUBMITTED");
    setHtml(
      "aviopecQualityQueue",
      rows
        .map(
          (row) => `<article class="mx-card aviopec-queue-item" data-insp="${esc(row.id)}" data-finding-id="${esc(row.finding_id)}">
            <div class="mx-card-header"><h3>${esc(row.finding_number || row.finding_id)}</h3>${statusChip(row.status)}</div>
            <p>Cycle ${esc(String(row.cycle_number))} · work ${esc(row.work_item_id)}</p>
            <div class="aviopec-actions">
              <button type="button" class="mx-btn aviopec-action" data-insp-act="open">Open inspection</button>
              <button type="button" class="mx-btn aviopec-action" data-insp-act="accept">Accept</button>
              <button type="button" class="mx-btn" style="background:#7f1d1d" data-insp-act="reject">Reject</button>
            </div>
          </article>`
        )
        .join("") || `<div class="mx-empty">No inspections awaiting quality.</div>`
    );
    document.querySelectorAll("#aviopecQualityQueue [data-insp]").forEach((card) => {
      const id = card.getAttribute("data-insp");
      card.querySelectorAll("[data-insp-act]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const act = btn.getAttribute("data-insp-act");
          try {
            if (act === "open") {
              selectedId = card.getAttribute("data-finding-id");
              openObject("opsFinding", selectedId, { label: "Inspection" });
              await refreshFindingDetail();
              return;
            }
            if (act === "accept") {
              if (!confirmAction("Accept this inspection? This creates an immutable inspector sign-off.")) return;
              await opsPost(`/inspections/${id}/accept`, { confirm: true, notes: "Accepted from quality queue" });
            } else {
              const reason = window.prompt("Rejection reason (required)");
              if (!reason) return;
              if (!confirmAction("Reject this inspection cycle? The original cycle will be preserved.")) return;
              await opsPost(`/inspections/${id}/reject`, { confirm: true, rejection_reason: reason });
            }
            toast("Inspection updated");
            await refreshQualityWorkspace();
          } catch (error) {
            toast(error.message);
          }
        });
      });
    });
  } catch (error) {
    setHtml("aviopecQualityQueue", `<div class="mx-empty">${esc(error.message)}</div>`);
  }
}

export async function refreshRecordsWorkspace() {
  try {
    const rows = await opsGet("/technical-records");
    setHtml(
      "aviopecRecordsBody",
      table(
        ["Record", "Finding", "Aircraft", "Closed"],
        rows.map(
          (r) =>
            `<tr><td class="mx-mono">${esc(r.record_number)}</td><td>${esc(r.finding_id)}</td><td>${esc(r.aircraft_id)}</td><td>${esc(r.closed_at || "")}</td></tr>`
        )
      )
    );
  } catch (error) {
    setHtml("aviopecRecordsBody", `<div class="mx-empty">${esc(error.message)}</div>`);
  }
}

export async function refreshTimelineWorkspace() {
  try {
    const rows = await opsGet(`/aircraft/ac-c-gavp/timeline`);
    setHtml(
      "aviopecTimelineBody",
      rows
        .map(
          (e) =>
            `<div class="aviopec-event"><time>${esc((e.occurred_at || "").replace("T", " ").slice(11, 16) || "")}</time><div><b>${esc(e.event_type)}</b><div>${esc(e.summary)}</div><small>${esc(e.actor_username)} · ${esc(e.category)}</small></div></div>`
        )
        .join("") || `<div class="mx-empty">No timeline events for C-GAVP yet.</div>`
    );
  } catch (error) {
    setHtml("aviopecTimelineBody", `<div class="mx-empty">${esc(error.message)}</div>`);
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

export function initializeAviopec() {
  document.getElementById("aviopecFindingApply")?.addEventListener("click", () => refreshFindingsWorkspace());
  document.getElementById("aviopecFindingSearch")?.addEventListener("keydown", (e) => {
    if (e.key === "Enter") refreshFindingsWorkspace();
  });
  opsGet("/ops/me")
    .then((me) => {
      profile = me;
      window.__aviopecGranted = Array.isArray(me.permissions) ? me.permissions : [];
      if (me.session_role === "Administrator") window.__aviopecGranted = ["*"];
      window.dispatchEvent(new Event("aviopec-nav"));
    })
    .catch(() => {
      window.__aviopecGranted = [];
      window.dispatchEvent(new Event("aviopec-nav"));
    });
}

export const AVIOPEC_LOADERS = {
  aviopecDash: refreshAviopecDashboard,
  findings: async () => {
    try {
      profile = await opsGet("/ops/me");
    } catch {
      /* permission banner is rendered by create/list */
    }
    await refreshFindingCreate();
    await refreshFindingsWorkspace();
    await refreshFindingDetail();
  },
  myWork: () => refreshAviopecDashboard("aviopecMyWorkBody"),
  quality: refreshQualityWorkspace,
  technicalRecords: refreshRecordsWorkspace,
  aviopecTimeline: refreshTimelineWorkspace,
  aviopecAi: refreshAiAssist,
};
