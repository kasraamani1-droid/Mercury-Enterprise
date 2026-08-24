/** Mercury UX 2.0 — Workspace registry & navigation model */

export const NAV_SECTIONS = [
  {
    id: "core",
    label: "Core",
    items: [
      { id: "home", label: "Landing Dashboard", icon: "⌂", shortcut: "G H", keywords: "home landing overview" },
      { id: "context", label: "Open Objects", icon: "◉", shortcut: "G X", keywords: "object context workspace engine" },
      { id: "command", label: "Command Ops (SIM)", icon: "◎", shortcut: "G C", keywords: "incidents ops command simulated", simulated: true },
      { id: "aircraft", label: "Aircraft", icon: "✈", shortcut: "G A", keywords: "aircraft registration" },
      { id: "fleet", label: "Fleet Workspace", icon: "▣", shortcut: "G F", keywords: "fleet registry" },
    ],
  },
  {
    id: "aviopec",
    label: "AVIOPEC",
    items: [
      { id: "aviopecDash", label: "Dashboard", icon: "▣", shortcut: "G 1", keywords: "aviopec dashboard my work quality", perm: "finding.read" },
      { id: "findings", label: "Findings", icon: "!", shortcut: "G 2", keywords: "snag finding ata work", perm: "finding.read" },
      { id: "myWork", label: "My Work", icon: "⚒", shortcut: "G 3", keywords: "assigned technician work", perm: "work.perform" },
      { id: "quality", label: "Inspection", icon: "✓", shortcut: "G 4", keywords: "inspection accept reject quality", perm: "inspection.read" },
      { id: "technicalRecords", label: "Technical Records", icon: "▤", shortcut: "G 5", keywords: "technical record closure", perm: "technical_record.view" },
      { id: "aviopecTimeline", label: "Timeline", icon: "↺", shortcut: "G 6", keywords: "aircraft timeline events", perm: "timeline.view" },
      { id: "aviopecAi", label: "AI Assistant", icon: "✦", shortcut: "G 7", keywords: "advisory ata assistant", perm: "finding.read" },
      { id: "aviopecAdmin", label: "Administration", icon: "⚙", shortcut: "G 8", keywords: "organization facilities numbering inspection policy authorizations audit", perm: ["organization.manage", "facility.manage", "user.manage"] },
    ],
  },
  {
    id: "mro",
    label: "Maintenance",
    items: [
      { id: "planning", label: "Maintenance Planning", icon: "◷", shortcut: "G P", keywords: "mpd forecast hangar" },
      { id: "workOrders", label: "Work Orders", icon: "☰", shortcut: "G W", keywords: "work package job card" },
      { id: "maintenance", label: "MRO Execution", icon: "⚙", shortcut: "G M", keywords: "technician qa aca" },
      { id: "logbook", label: "Digital Logbook", icon: "▤", shortcut: "G L", keywords: "tech log release" },
      { id: "engineering", label: "Engineering", icon: "⌬", shortcut: "G E", keywords: "eo sb ad engineering" },
      { id: "techLibrary", label: "Technical Library", icon: "▤", shortcut: "G B", keywords: "publications library ammm" },
      { id: "personnel", label: "Personnel", icon: "♟", shortcut: "G J", keywords: "qualifications stamps aca employee" },
      { id: "approvals", label: "Approvals Inbox", icon: "✓", shortcut: "G R", keywords: "approvals inbox" },
    ],
  },
  {
    id: "supply",
    label: "Supply & Market",
    items: [
      { id: "inventory", label: "Inventory", icon: "▦", shortcut: "G I", keywords: "stock warehouse logistics" },
      { id: "logistics", label: "Logistics Ops", icon: "⇄", shortcut: "G O", keywords: "po tools scan" },
      { id: "marketplace", label: "Marketplace", icon: "◈", shortcut: "G K", keywords: "parts quotes sellers" },
    ],
  },
  {
    id: "platform",
    label: "Platform",
    items: [
      { id: "assetTwin", label: "Digital Twin", icon: "◉", shortcut: "G T", keywords: "twin passport lifecycle" },
      { id: "digitalTwin", label: "Ops Twin (SIM)", icon: "⌖", shortcut: "", keywords: "airport twin sim", simulated: true },
      { id: "authority", label: "Authority Portal", icon: "⚖", shortcut: "G U", keywords: "authority compliance" },
      { id: "oem", label: "Manufacturers", icon: "🏭", shortcut: "", keywords: "oem manufacturer catalog", perm: ["oem.view", "oem.read"] },
      { id: "organization", label: "Organization Portal", icon: "⌂", shortcut: "G N", keywords: "org sites teams" },
      { id: "ai", label: "AI Workspace", icon: "✦", shortcut: "G Q", keywords: "copilot advisory ai" },
    ],
  },
  {
    id: "ops",
    label: "Operations Suite",
    items: [
      { id: "radar", label: "Radar Console (SIM)", icon: "◎", shortcut: "", keywords: "radar sensors simulated", simulated: true },
      { id: "executive", label: "Executive", icon: "▦", shortcut: "", keywords: "kpi executive" },
      { id: "history", label: "History", icon: "↺", shortcut: "", keywords: "archive history" },
    ],
  },
  {
    id: "admin",
    label: "Admin & Build",
    items: [
      { id: "admin", label: "Administration", icon: "⚙", shortcut: "G D", keywords: "admin users roles audit" },
      { id: "developer", label: "Developer Portal", icon: "</>", shortcut: "G V", keywords: "api plugins event fabric" },
      { id: "cloud", label: "Cloud & HA (SIM)", icon: "☁", shortcut: "", keywords: "cloud ha simulated", simulated: true },
      { id: "integrations", label: "Integrations", icon: "⛓", shortcut: "", keywords: "connectors" },
      { id: "compliance", label: "Compliance", icon: "✓", shortcut: "", keywords: "governance" },
    ],
  },
];

export const AVIOPEC_PRODUCT_NAV = {
  id: "aviopec-product",
  label: "AVIOPEC",
  items: [
    { id: "aviopecDash", label: "Dashboard", icon: "▣", shortcut: "G 1", keywords: "aviopec dashboard operations", perm: "finding.read" },
    { id: "aircraft", label: "Aircraft", icon: "✈", shortcut: "G A", keywords: "aircraft registration fleet", perm: "aircraft.view" },
    { id: "findings", label: "Findings", icon: "!", shortcut: "G 2", keywords: "snag finding ata work", perm: "finding.read" },
    { id: "myWork", label: "My Work", icon: "⚒", shortcut: "G 3", keywords: "assigned technician work", perm: "work.perform" },
    { id: "quality", label: "Inspection", icon: "✓", shortcut: "G 4", keywords: "inspection accept reject quality", perm: "inspection.read" },
    { id: "technicalRecords", label: "Technical Records", icon: "▤", shortcut: "G 5", keywords: "technical record closure", perm: "technical_record.view" },
    { id: "workOrders", label: "Maintenance", icon: "☰", shortcut: "G W", keywords: "work package job card maintenance" },
    { id: "oem", label: "Manufacturers", icon: "🏭", shortcut: "", keywords: "oem manufacturer catalog", perm: ["oem.view", "oem.read"] },
    { id: "aviopecAdmin", label: "Administration", icon: "⚙", shortcut: "G 8", keywords: "organization facilities numbering inspection policy authorizations audit", perm: ["organization.manage", "facility.manage", "user.manage"] },
  ],
};

let aviopecProductNav = false;

export function setAviopecProductNav(enabled) {
  aviopecProductNav = Boolean(enabled);
}

export function getAviopecProductNav() {
  return aviopecProductNav;
}

export function allWorkspaces() {
  const items = [];
  for (const section of NAV_SECTIONS) {
    for (const item of section.items) items.push({ ...item, section: section.label });
  }
  return items;
}

export function visibleNavSections(simVisible = true) {
  const source = aviopecProductNav ? [AVIOPEC_PRODUCT_NAV] : NAV_SECTIONS;
  if (simVisible) return source;
  return source
    .map((section) => ({
      ...section,
      items: section.items.filter((item) => !item.simulated),
    }))
    .filter((section) => section.items.length);
}

export function isSimulatedWorkspace(id) {
  return Boolean(allWorkspaces().find((w) => w.id === id)?.simulated);
}

export function workspaceById(id) {
  return allWorkspaces().find((w) => w.id === id) || null;
}

export const WORKSPACE_IDS = allWorkspaces().map((w) => w.id);

let simWorkspacesVisible = true;

export function setSimWorkspacesVisible(visible) {
  simWorkspacesVisible = visible !== false;
}

export function getSimWorkspacesVisible() {
  return simWorkspacesVisible;
}

export const SHORTCUT_ACTIONS = [
  { id: "palette", label: "Open command palette", keys: "Ctrl/Cmd+K" },
  { id: "search", label: "Global search", keys: "Ctrl/Cmd+/" },
  { id: "theme", label: "Toggle theme", keys: "Ctrl/Cmd+Shift+L" },
  { id: "sidebar", label: "Toggle sidebar", keys: "[" },
  { id: "notifications", label: "Notifications", keys: "Ctrl/Cmd+Shift+N" },
];
