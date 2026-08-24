# AVIOPEC UX Design System (future)

**Status:** Design only — not authorized for implementation  
**Reuse now:** UX 2.0 (`design-system.css`, `ux2-shell.css`, `mx-*` primitives), Workspace Engine, IBM Plex, command palette, product nav, honest empty states.

This document proposes the **next visual evolution**. It is **not** a mandate to restyle working ops screens in this phase. Do not introduce React/Vue/Angular/Next.

---

## 1. Brand character

Premium · modern · aviation-specific · trustworthy · technical · global · clean.

Avoid generic SaaS purple gradients, stock airplane wallpaper, and consumer-app playfulness on controlled records.

**Operational app:** dark console remains valid for hangar/night use.  
**Public website / Press / Jobs:** lighter editorial surfaces with the same type family and a restrained metal/airliner palette.

Accent: keep a single aviation blue family (current Mercury `#1f8fff` / `#0b6bcb`) plus a **status language** that is not color-only.

---

## 2. Hierarchy

1. Aircraft identity and finding **number** (human readable, e.g. `AVP-CL35-2026-000024`)
2. Workflow status (chip + text)
3. Actions allowed for **this** user
4. Evidence / references
5. Secondary Mercury context (do not compete with the finding)

Breadcrumbs already used: Aircraft › registration › finding number. Keep.

---

## 3. Typography

- **UI:** IBM Plex Sans (exists)
- **Identifiers / ATA / serials:** IBM Plex Mono (exists)
- Avoid mixing a third display font in ops
- Public site may add one display face later; ops must stay Plex

---

## 4. Spacing and breakpoints

- 4px base (exists)
- Phone: single column; bottom or hamburger nav (sidebar collapse `[` exists)
- Tablet: list + detail
- Desktop: current shell (sidebar + workspace tabs + object tabs)

Minimum touch target 44px on tablet/phone for Start work / Accept / Reject.

---

## 5. Navigation

- Product-mode nav for AVIOPEC sessions (exists)
- Command palette `Ctrl/K` (exists)
- Recents with human labels (exists; keep `#/findings`)
- Do not add 20 ecosystem products into the ops sidebar

---

## 6. Components

| Pattern | Guidance |
|---------|----------|
| Tables | Existing `mx-table`; sticky header; registration + finding number first |
| Forms | Explicit required; server errors next to fields; no silent drop |
| Status | Text + chip; pattern/icon for OPEN / IN WORK / AWAITING INSPECTION / REJECTED / CLOSED |
| Timelines | Existing event list; filter to operational types |
| Aircraft identity | Registration, manufacturer, model, serial, facility, status |
| Technical records | Record number, revision, original vs amendment |
| Dashboards | Numeric KPIs already; keep honest counts |
| Notifications | Center + unread; no sensitive body on lock screen |
| Empty | Honest copy (Manufacturer workspace already) |
| Error | 403/404 language without IDOR leaks |
| Loading | Disable double-submit (Signing… exists) |

Safety-critical states: **never color alone.** Use label + icon + optional hatch/pattern.

---

## 7. Operational environment

- Readable in hangar lighting (contrast WCAG AA at least)
- Glove-friendly actions
- Keyboard: filters, table row open, confirm dialogs (`#aviopecConfirm`)
- Don’t rely on hover for Accept/Reject

---

## 8. Accessibility

- Contrast, focus rings (OEM cards already)
- `aria` on tabs (Workspace Engine)
- Don’t use icon-only for sign-off
- Status announced as text

---

## 9. Mobile behavior

See [AVIOPEC_MOBILE_STRATEGY.md](AVIOPEC_MOBILE_STRATEGY.md). Finding detail is a full screen, not a cramped modal.

---

## 10. What not to do in the next implementation phase

- Visual redesign of working findings workflow
- Replacing `esc()` templates with a framework
- Unlabeled SIM surfaces in product mode
