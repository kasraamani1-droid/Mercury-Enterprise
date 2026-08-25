import { esc, toast } from "./utils.js";
import { opsGet, opsPost, opsPatch } from "./aviopec.js";

const ADMIN = "/aviopec/admin";
const SECTIONS = [
  { id: "organization", label: "Organization", perms: ["organization.manage", "facility.manage", "user.manage"] },
  { id: "facilities", label: "Facilities", perms: ["facility.manage"] },
  { id: "personnel", label: "Users & Personnel", perms: ["user.manage"] },
  { id: "roles", label: "Roles & Permissions", perms: ["organization.manage"] },
  { id: "numbering", label: "Numbering Rules", perms: ["organization.manage"] },
  { id: "policy", label: "Inspection Policy", perms: ["organization.manage"] },
  { id: "authorizations", label: "Authorizations", perms: ["user.manage", "authorization.grant"] },
  { id: "audit", label: "Audit", perms: ["audit.view"] },
];

let me = null;
let section = "organization";
let selectedPersonnel = "";

function granted() {
  const list = Array.isArray(me?.permissions) ? me.permissions : [];
  return new Set(list);
}

function can(perm) {
  const g = granted();
  return g.has(perm);
}

function canAny(perms) {
  return perms.some((p) => can(p));
}

function confirmDanger(message) {
  return window.confirm(message);
}

function setHtml(id, html) {
  const node = document.getElementById(id);
  if (node) node.innerHTML = html;
}

function field(label, inner) {
  return `<label>${esc(label)}${inner}</label>`;
}

function input(name, value, extra = "") {
  return `<input class="mx-input" name="${esc(name)}" value="${esc(value ?? "")}" ${extra} />`;
}

function visibleSections() {
  return SECTIONS.filter((item) => canAny(item.perms));
}

function renderNav() {
  const items = visibleSections();
  if (!items.some((item) => item.id === section)) {
    section = items[0]?.id || "organization";
  }
  setHtml(
    "aviopecAdminNav",
    items
      .map(
        (item) =>
          `<button type="button" class="aviopec-admin-tab${item.id === section ? " active" : ""}" data-admin-section="${item.id}">${esc(item.label)}</button>`
      )
      .join("")
  );
  document.querySelectorAll("[data-admin-section]").forEach((btn) => {
    btn.addEventListener("click", () => {
      section = btn.getAttribute("data-admin-section") || "organization";
      refreshAdminWorkspace();
    });
  });
}

function banner(kind, text) {
  return `<p class="aviopec-admin-banner aviopec-admin-banner-${kind}">${text}</p>`;
}

async function loadOrganization() {
  const org = await opsGet(`${ADMIN}/organization`);
  const numbering = can("organization.manage") ? await opsGet(`${ADMIN}/numbering`).catch(() => null) : null;
  const policy = can("organization.manage") ? await opsGet(`${ADMIN}/inspection-policy`).catch(() => null) : null;
  const readOnly = !can("organization.manage");
  setHtml(
    "aviopecAdminBody",
    `<article class="mx-card">
      <div class="mx-card-header"><h3>Organization settings</h3></div>
      ${readOnly ? banner("info", "Read-only for your role. Organization changes require organization.manage.") : ""}
      <form id="aviopecOrgForm" class="aviopec-form">
        <div class="aviopec-form-grid">
          ${field("Legal name", input("legal_name", org.legal_name, readOnly ? "readonly" : ""))}
          ${field("Display name", input("display_name", org.display_name || org.name, readOnly ? "readonly" : ""))}
          ${field(
            "Organization type",
            `<select class="mx-input" name="organization_type" ${readOnly ? "disabled" : ""}>
              ${["oem", "mro", "amo", "airline", "business_aviation", "charter", "maintenance_provider", "other"]
                .map((t) => `<option value="${t}" ${org.organization_type === t ? "selected" : ""}>${t}</option>`)
                .join("")}
            </select>`
          )}
          ${field("Country", input("country", org.country, readOnly ? "readonly" : ""))}
          ${field(
            "Status",
            `<select class="mx-input" name="status" ${readOnly ? "disabled" : ""}>
              <option value="active" ${org.status === "active" ? "selected" : ""}>ACTIVE</option>
              <option value="inactive" ${org.status === "inactive" ? "selected" : ""}>INACTIVE</option>
            </select>`
          )}
          ${field("Default timezone", input("default_timezone", org.default_timezone || "UTC", readOnly ? "readonly" : ""))}
        </div>
        <p class="mx-subtitle">Default numbering: ${esc(numbering?.preview || "configure in Numbering Rules")}. Inspection policy: ${policy?.independent_inspection_required ? "Independent inspection required" : "Independent inspection not required"}.</p>
        ${readOnly ? "" : `${field("Change reason (audit)", input("change_reason", ""))}
        <div class="aviopec-actions"><button type="submit" class="mx-btn aviopec-action">Save organization</button></div>`}
      </form>
    </article>`
  );
  document.getElementById("aviopecOrgForm")?.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!confirmDanger("Save organization settings? This is a controlled administrative change and will be audited.")) return;
    const form = new FormData(event.target);
    try {
      await opsPatch(`${ADMIN}/organization`, Object.fromEntries(form.entries()));
      toast("Organization updated");
      await loadOrganization();
    } catch (error) {
      toast(error.message);
    }
  });
}

async function loadFacilities() {
  const rows = await opsGet(`${ADMIN}/facilities`);
  setHtml(
    "aviopecAdminBody",
    `<article class="mx-card">
      <div class="mx-card-header"><h3>Facilities</h3></div>
      <p class="mx-subtitle">Facilities with historical aviation records are deactivated, never hard-deleted.</p>
      <div class="mx-table-wrap"><table class="mx-table"><thead><tr><th>Name</th><th>Airport</th><th>City</th><th>Country</th><th>Timezone</th><th>Status</th><th></th></tr></thead>
      <tbody>${rows
        .map(
          (row) => `<tr>
            <td>${esc(row.name)}</td><td class="mx-mono">${esc(row.airport_code || "—")}</td>
            <td>${esc(row.city || "—")}</td><td>${esc(row.country || "—")}</td>
            <td>${esc(row.timezone || "UTC")}</td>
            <td>${esc((row.status || "").toUpperCase())}</td>
            <td><button type="button" class="mx-btn mx-btn-ghost" data-edit-facility="${esc(row.facility_id)}">Edit</button></td>
          </tr>`
        )
        .join("")}</tbody></table></div>
    </article>
    <article class="mx-card" style="margin-top:14px">
      <div class="mx-card-header"><h3>Create facility</h3></div>
      <form id="aviopecFacilityCreate" class="aviopec-form-grid">
        ${field("Name", input("name", ""))}
        ${field("Code", input("code", ""))}
        ${field("Airport code", input("airport_code", ""))}
        ${field("City", input("city", ""))}
        ${field("Country", input("country", ""))}
        ${field("Timezone", input("timezone", "UTC"))}
        <div class="aviopec-actions" style="grid-column:1/-1"><button type="submit" class="mx-btn aviopec-action">Create facility</button></div>
      </form>
    </article>
    <div id="aviopecFacilityEdit"></div>`
  );
  document.getElementById("aviopecFacilityCreate")?.addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = Object.fromEntries(new FormData(event.target).entries());
    try {
      await opsPost(`${ADMIN}/facilities`, form);
      toast("Facility created");
      await loadFacilities();
    } catch (error) {
      toast(error.message);
    }
  });
  document.querySelectorAll("[data-edit-facility]").forEach((btn) => {
    btn.addEventListener("click", () => editFacility(btn.getAttribute("data-edit-facility")));
  });
}

async function editFacility(facilityId) {
  const row = await opsGet(`${ADMIN}/facilities/${facilityId}`);
  setHtml(
    "aviopecFacilityEdit",
    `<article class="mx-card" style="margin-top:14px">
      <div class="mx-card-header"><h3>Edit ${esc(row.name)}</h3></div>
      <form id="aviopecFacilityPatch" class="aviopec-form-grid">
        ${field("Name", input("name", row.name))}
        ${field("Airport code", input("airport_code", row.airport_code))}
        ${field("City", input("city", row.city))}
        ${field("Country", input("country", row.country))}
        ${field("Timezone", input("timezone", row.timezone || "UTC"))}
        ${field(
          "Status",
          `<select class="mx-input" name="status">
            <option value="active" ${row.status === "active" ? "selected" : ""}>ACTIVE</option>
            <option value="inactive" ${row.status === "inactive" ? "selected" : ""}>INACTIVE</option>
          </select>`
        )}
        ${field("Change reason", input("change_reason", ""))}
        <div class="aviopec-actions" style="grid-column:1/-1">
          <button type="submit" class="mx-btn aviopec-action">Save facility</button>
        </div>
      </form>
    </article>`
  );
  document.getElementById("aviopecFacilityPatch")?.addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = Object.fromEntries(new FormData(event.target).entries());
    if (form.status === "inactive" && !confirmDanger("Deactivate this facility? Historical records remain. New work should not use an inactive facility.")) return;
    try {
      await opsPatch(`${ADMIN}/facilities/${facilityId}`, form);
      toast("Facility updated");
      await loadFacilities();
    } catch (error) {
      toast(error.message);
    }
  });
}

async function loadPersonnel() {
  const rows = await opsGet(`${ADMIN}/personnel`);
  setHtml(
    "aviopecAdminBody",
    `<article class="mx-card">
      <div class="mx-card-header"><h3>Users &amp; personnel</h3></div>
      <p class="mx-subtitle">Personnel who signed historical records are never deleted. Inactive and suspended people cannot perform controlled actions.</p>
      <div class="mx-table-wrap"><table class="mx-table"><thead><tr>
        <th>Name</th><th>Employee no.</th><th>Email</th><th>Facility</th><th>Job title</th><th>Role</th><th>Status</th><th>Authorization</th><th></th>
      </tr></thead><tbody>${rows
        .map(
          (row) => `<tr>
            <td>${esc(row.display_name)}</td>
            <td class="mx-mono">${esc(row.employee_number || "—")}</td>
            <td>${esc(row.email || "—")}</td>
            <td>${esc(row.facility_name || "—")}</td>
            <td>${esc(row.job_title || "—")}</td>
            <td>${esc(row.aviopec_role)}</td>
            <td>${esc((row.status || "").toUpperCase())}</td>
            <td>${esc((row.authorization_status || "").toUpperCase())}${row.authorization_expiry ? `<div class="mx-subtitle">${esc(row.authorization_expiry)}</div>` : ""}</td>
            <td>
              <select class="mx-input" data-personnel-status="${esc(row.username)}" aria-label="Status for ${esc(row.username)}">
                ${["active", "inactive", "suspended"].map((s) => `<option value="${s}" ${row.status === s ? "selected" : ""}>${s.toUpperCase()}</option>`).join("")}
              </select>
            </td>
          </tr>`
        )
        .join("")}</tbody></table></div>
    </article>`
  );
  document.querySelectorAll("[data-personnel-status]").forEach((select) => {
    select.addEventListener("change", async () => {
      const username = select.getAttribute("data-personnel-status");
      const status = select.value;
      if (status !== "active" && !confirmDanger(`Set ${username} to ${status.toUpperCase()}? Historical sign-offs keep their identity snapshots.`)) {
        await loadPersonnel();
        return;
      }
      const reason = window.prompt("Reason for status change (audit)") || "";
      try {
        await opsPatch(`${ADMIN}/personnel/${encodeURIComponent(username)}`, { status, change_reason: reason });
        toast("Personnel status updated");
        await loadPersonnel();
      } catch (error) {
        toast(error.message);
        await loadPersonnel();
      }
    });
  });
}

async function loadRoles() {
  const roles = await opsGet(`${ADMIN}/roles`);
  setHtml(
    "aviopecAdminBody",
    `${banner("info", "Default aviation roles are read-only in Alpha. Custom permission-map editing is not enabled so a user cannot grant themselves higher permissions from the UI.")}
    ${roles
      .map(
        (role) => `<article class="mx-card" style="margin-bottom:12px">
          <div class="mx-card-header"><h3>${esc(role.label)}</h3><span class="mx-chip">read-only</span></div>
          <p class="mx-subtitle">Profile <code>${esc(role.role)}</code> · session ${esc(role.session_role)}</p>
          ${Object.entries(role.groups || {})
            .map(
              ([group, perms]) =>
                `<h4>${esc(group)}</h4><p>${perms.map((p) => `<span class="mx-chip">${esc(p)}</span>`).join(" ")}</p>`
            )
            .join("")}
        </article>`
      )
      .join("")}`
  );
}

async function loadNumbering() {
  const rule = await opsGet(`${ADMIN}/numbering`);
  setHtml(
    "aviopecAdminBody",
    `<article class="mx-card">
      <div class="mx-card-header"><h3>Finding numbering rules</h3></div>
      ${banner("warn", "Changing a numbering rule does not renumber existing Findings. Existing numbers are permanent historical identifiers. Preview does not consume a sequence.")}
      <form id="aviopecNumberingForm" class="aviopec-form">
        <div class="aviopec-form-grid">
          ${field("Prefix", input("prefix", rule.prefix))}
          ${field("Aircraft / model token (preview)", `<input class="mx-input" id="aviopecTypeToken" value="CL35" />`)}
          ${field("Year token", `<input class="mx-input" id="aviopecYearToken" type="number" value="${new Date().getUTCFullYear()}" />`)}
          ${field("Sequence length", `<input class="mx-input" name="sequence_length" type="number" min="3" max="12" value="${esc(String(rule.sequence_length))}" />`)}
          ${field("Separator", input("separator", rule.separator))}
          ${field("Facility token", input("facility_token", rule.facility_token))}
          ${field(
            "Include year",
            `<select class="mx-input" name="include_year"><option value="true" ${rule.include_year ? "selected" : ""}>Yes</option><option value="false" ${!rule.include_year ? "selected" : ""}>No</option></select>`
          )}
          ${field(
            "Include aircraft/model token",
            `<select class="mx-input" name="include_type"><option value="true" ${rule.include_type ? "selected" : ""}>Yes</option><option value="false" ${!rule.include_type ? "selected" : ""}>No</option></select>`
          )}
          ${field(
            "Include facility token",
            `<select class="mx-input" name="include_facility"><option value="true" ${rule.include_facility ? "selected" : ""}>Yes</option><option value="false" ${!rule.include_facility ? "selected" : ""}>No</option></select>`
          )}
          ${field(
            "Active rule",
            `<select class="mx-input" name="active"><option value="true" ${rule.active ? "selected" : ""}>Active</option><option value="false" ${!rule.active ? "selected" : ""}>Inactive</option></select>`
          )}
        </div>
        <p class="aviopec-numbering-preview">Preview: <strong id="aviopecNumberingPreview" class="mx-mono">${esc(rule.preview)}</strong></p>
        ${field("Change reason (audit)", input("change_reason", ""))}
        <div class="aviopec-actions">
          <button type="button" class="mx-btn mx-btn-ghost" id="aviopecNumberingPreviewBtn">Refresh preview</button>
          <button type="submit" class="mx-btn aviopec-action aviopec-danger">Save numbering rule</button>
        </div>
      </form>
    </article>`
  );
  const form = document.getElementById("aviopecNumberingForm");
  const preview = async () => {
    const data = Object.fromEntries(new FormData(form).entries());
    try {
      const result = await opsPost(`${ADMIN}/numbering/preview`, {
        prefix: data.prefix,
        type_token: document.getElementById("aviopecTypeToken")?.value || "CL35",
        year: Number(document.getElementById("aviopecYearToken")?.value) || undefined,
        sequence: 1284,
        sequence_length: Number(data.sequence_length),
        include_facility: data.include_facility === "true",
        include_year: data.include_year === "true",
        include_type: data.include_type === "true",
        separator: data.separator,
        facility_token: data.facility_token,
      });
      setHtml("aviopecNumberingPreview", esc(result.preview));
    } catch (error) {
      toast(error.message);
    }
  };
  document.getElementById("aviopecNumberingPreviewBtn")?.addEventListener("click", preview);
  form?.addEventListener("input", () => {
    window.clearTimeout(form._previewTimer);
    form._previewTimer = window.setTimeout(preview, 250);
  });
  form?.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!confirmDanger("Save numbering rule? Existing Finding numbers will not change. Sequence will not rewind.")) return;
    const data = Object.fromEntries(new FormData(form).entries());
    try {
      await opsPatch(`${ADMIN}/numbering`, {
        prefix: data.prefix,
        sequence_length: Number(data.sequence_length),
        include_facility: data.include_facility === "true",
        include_year: data.include_year === "true",
        include_type: data.include_type === "true",
        separator: data.separator,
        facility_token: data.facility_token,
        type_token_mode: data.include_type === "true" ? "model" : "none",
        active: data.active === "true",
        change_reason: data.change_reason,
      });
      toast("Numbering rule updated");
      await loadNumbering();
    } catch (error) {
      toast(error.message);
    }
  });
}

async function loadPolicy() {
  const policy = await opsGet(`${ADMIN}/inspection-policy`);
  setHtml(
    "aviopecAdminBody",
    `<article class="mx-card">
      <div class="mx-card-header"><h3>Independent inspection policy</h3></div>
      ${banner("warn", "When Independent Inspection Required is enabled, the technician who performed or signed applicable work cannot be the accepting inspector. Server-side enforcement is mandatory. Completed inspection records are not changed retroactively.")}
      <form id="aviopecPolicyForm" class="aviopec-form">
        ${field(
          "Independent Inspection Required",
          `<select class="mx-input" name="independent_inspection_required">
            <option value="true" ${policy.independent_inspection_required ? "selected" : ""}>Required (default)</option>
            <option value="false" ${!policy.independent_inspection_required ? "selected" : ""}>Not required</option>
          </select>`
        )}
        <p class="mx-subtitle">Alpha scope: organization. Future scopes (work type, ATA, aircraft, customer, regulatory, task classification) are reserved.</p>
        ${field("Notes", `<textarea class="mx-input" name="notes" rows="3">${esc(policy.notes || "")}</textarea>`)}
        ${field("Change reason (required)", input("change_reason", ""))}
        <div class="aviopec-actions"><button type="submit" class="mx-btn aviopec-action aviopec-danger">Save inspection policy</button></div>
      </form>
    </article>`
  );
  document.getElementById("aviopecPolicyForm")?.addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.target).entries());
    if (!confirmDanger("Change Independent Inspection Required? This is a controlled administrative event.")) return;
    try {
      await opsPatch(`${ADMIN}/inspection-policy`, {
        independent_inspection_required: data.independent_inspection_required === "true",
        notes: data.notes,
        change_reason: data.change_reason,
        scope_type: "organization",
      });
      toast("Inspection policy updated");
      await loadPolicy();
    } catch (error) {
      toast(error.message);
    }
  });
}

async function loadAuthorizations() {
  const people = await opsGet(`${ADMIN}/personnel`);
  if (!selectedPersonnel && people.length) selectedPersonnel = people[0].username;
  const auths = selectedPersonnel
    ? await opsGet(`${ADMIN}/personnel/${encodeURIComponent(selectedPersonnel)}/authorizations`)
    : [];
  const person = people.find((p) => p.username === selectedPersonnel);
  const canGrant = can("authorization.grant");
  setHtml(
    "aviopecAdminBody",
    `<article class="mx-card">
      <div class="mx-card-header"><h3>Personnel authorizations</h3></div>
      ${banner("info", "Alpha company operational authorizations only. These records are not regulatory licences unless licence data is stored separately. Not an LMS.")}
      ${
        canGrant
          ? ""
          : banner(
              "info",
              "View only. Granting, replacing, or removing certifying authorization requires authorization.grant plus step-up authentication. The Administrator role and user.manage are not sufficient."
            )
      }
      ${field(
        "Personnel",
        `<select class="mx-input" id="aviopecAuthUser">${people
          .map((p) => `<option value="${esc(p.username)}" ${p.username === selectedPersonnel ? "selected" : ""}>${esc(p.display_name)} (${esc(p.username)})</option>`)
          .join("")}</select>`
      )}
      <p class="mx-subtitle">${esc(person?.display_name || "")} · status ${esc((person?.status || "").toUpperCase())} · authorization ${esc((person?.authorization_status || "").toUpperCase())}</p>
      <div class="mx-table-wrap"><table class="mx-table"><thead><tr>
        <th>Type</th><th>Status</th><th>Effective</th><th>Expiry</th><th>Facility</th><th>Notes</th><th>Granted by</th><th>Granted at</th><th></th>
      </tr></thead><tbody>${auths
        .map(
          (row) => `<tr>
            <td class="mx-mono">${esc(row.auth_type)}</td>
            <td>${esc((row.status || "").toUpperCase())}</td>
            <td>${esc(row.issued_at || "—")}</td>
            <td>${esc(row.expires_at || "—")}</td>
            <td>${esc(row.facility_id || "org")}</td>
            <td>${esc(row.notes || "—")}</td>
            <td>${esc(row.granted_by_username || "—")}</td>
            <td>${esc(row.granted_at || "—")}</td>
            <td>${
              canGrant
                ? `<button type="button" class="mx-btn mx-btn-ghost aviopec-danger" data-expire-auth="${esc(row.id)}">Set expired</button>`
                : ""
            }</td>
          </tr>`
        )
        .join("") || `<tr><td colspan="9">No authorizations.</td></tr>`}</tbody></table></div>
      <p class="mx-subtitle">${esc(auths[0]?.licence_disclaimer || "")}</p>
    </article>
    ${
      canGrant
        ? `<article class="mx-card" style="margin-top:14px">
      <div class="mx-card-header"><h3>Grant authorization</h3></div>
      <form id="aviopecAuthGrant" class="aviopec-form-grid">
        ${field(
          "Authorization type",
          `<select class="mx-input" name="auth_type">
            <option value="MAINTENANCE_SIGNOFF">MAINTENANCE_SIGNOFF</option>
            <option value="INSPECTOR">INSPECTOR</option>
            <option value="SUPERVISOR">SUPERVISOR</option>
            <option value="AIRCRAFT_RELEASE">AIRCRAFT_RELEASE (architecture only)</option>
            <option value="STAMP">STAMP</option>
            <option value="ACA">ACA</option>
            <option value="INDEPENDENT_INSPECTION">INDEPENDENT_INSPECTION</option>
          </select>`
        )}
        ${field("Status", `<select class="mx-input" name="status"><option value="active">ACTIVE</option><option value="inactive">INACTIVE</option><option value="suspended">SUSPENDED</option></select>`)}
        ${field("Effective date", `<input class="mx-input" name="issued_at" type="datetime-local" />`)}
        ${field("Expiry date", `<input class="mx-input" name="expires_at" type="datetime-local" />`)}
        ${field("Facility id (optional)", input("facility_id", ""))}
        ${field("Notes", input("notes", ""))}
        <div class="aviopec-actions" style="grid-column:1/-1"><button type="submit" class="mx-btn aviopec-action aviopec-danger">Grant authorization</button></div>
      </form>
    </article>`
        : ""
    }`
  );
  document.getElementById("aviopecAuthUser")?.addEventListener("change", (event) => {
    selectedPersonnel = event.target.value;
    loadAuthorizations();
  });
  document.querySelectorAll("[data-expire-auth]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      if (!confirmDanger("Mark this authorization expired? Controlled actions that require it will be denied.")) return;
      try {
        await opsPatch(`${ADMIN}/authorizations/${btn.getAttribute("data-expire-auth")}`, {
          status: "expired",
          expires_at: new Date(Date.now() - 60000).toISOString(),
        });
        toast("Authorization expired");
        await loadAuthorizations();
      } catch (error) {
        toast(error.message);
      }
    });
  });
  document.getElementById("aviopecAuthGrant")?.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!confirmDanger("Grant a personnel authorization? This is a controlled administrative action.")) return;
    const data = Object.fromEntries(new FormData(event.target).entries());
    const payload = {
      auth_type: data.auth_type,
      status: data.status,
      notes: data.notes,
      facility_id: data.facility_id || null,
    };
    if (data.issued_at) payload.issued_at = new Date(data.issued_at).toISOString();
    if (data.expires_at) payload.expires_at = new Date(data.expires_at).toISOString();
    try {
      await opsPost(`${ADMIN}/personnel/${encodeURIComponent(selectedPersonnel)}/authorizations`, payload);
      toast("Authorization granted");
      await loadAuthorizations();
    } catch (error) {
      toast(error.message);
    }
  });
}

async function loadAudit() {
  setHtml(
    "aviopecAdminBody",
    `<article class="mx-card">
      <div class="mx-card-header"><h3>Administration audit</h3></div>
      <p class="mx-subtitle">Read-only. Tenant-scoped. Organization-admin events such as permission catalog inspection stay here, not on the aircraft timeline.</p>
      <form id="aviopecAuditFilters" class="aviopec-form-grid">
        ${field("Since", `<input class="mx-input" name="since" type="datetime-local" />`)}
        ${field("Until", `<input class="mx-input" name="until" type="datetime-local" />`)}
        ${field("User", input("actor_username", ""))}
        ${field("Facility id", input("facility_id", ""))}
        ${field("Event type", input("event_type", ""))}
        ${field("Entity type", input("entity_type", ""))}
        ${field("Entity ID", input("entity_id", ""))}
        <div class="aviopec-actions" style="grid-column:1/-1"><button type="submit" class="mx-btn aviopec-action">Apply filters</button></div>
      </form>
      <div id="aviopecAuditTable"></div>
    </article>`
  );
  const run = async (params = {}) => {
    const query = new URLSearchParams();
    Object.entries(params).forEach(([key, value]) => {
      if (value) query.set(key, value);
    });
    const rows = await opsGet(`${ADMIN}/audit${query.toString() ? `?${query}` : ""}`);
    setHtml(
      "aviopecAuditTable",
      `<div class="mx-table-wrap"><table class="mx-table"><thead><tr>
        <th>Timestamp</th><th>Actor</th><th>Action</th><th>Entity</th><th>Metadata</th>
      </tr></thead><tbody>${
        rows
          .map(
            (row) => `<tr>
              <td>${esc(row.occurred_at || "")}</td>
              <td>${esc(row.actor_username || "—")}</td>
              <td>${esc(row.event_type)}</td>
              <td>${esc(row.entity_type)} ${esc(row.entity_id)}</td>
              <td><code>${esc((row.summary || "") + " " + (row.metadata_json || "")).slice(0, 180)}</code></td>
            </tr>`
          )
          .join("") || `<tr><td colspan="5">No audit records for these filters.</td></tr>`
      }</tbody></table></div>`
    );
  };
  await run();
  document.getElementById("aviopecAuditFilters")?.addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.target).entries());
    const params = { ...data };
    if (params.since) params.since = new Date(params.since).toISOString();
    if (params.until) params.until = new Date(params.until).toISOString();
    try {
      await run(params);
    } catch (error) {
      toast(error.message);
    }
  });
}

const LOADERS = {
  organization: loadOrganization,
  facilities: loadFacilities,
  personnel: loadPersonnel,
  roles: loadRoles,
  numbering: loadNumbering,
  policy: loadPolicy,
  authorizations: loadAuthorizations,
  audit: loadAudit,
};

export async function refreshAdminWorkspace() {
  try {
    me = await opsGet("/ops/me");
  } catch (error) {
    setHtml("aviopecAdminBody", `<div class="mx-empty">${esc(error.message)}</div>`);
    return;
  }
  if (!canAny(["organization.manage", "facility.manage", "user.manage", "authorization.grant", "audit.view"])) {
    setHtml("aviopecAdminNav", "");
    setHtml("aviopecAdminBody", `<div class="mx-empty">You do not have permission to open Administration.</div>`);
    return;
  }
  renderNav();
  try {
    await (LOADERS[section] || loadOrganization)();
  } catch (error) {
    setHtml("aviopecAdminBody", `<div class="mx-empty">${esc(error.message)}</div>`);
  }
}
