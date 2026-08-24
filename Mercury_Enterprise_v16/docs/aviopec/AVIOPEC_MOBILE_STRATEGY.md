# AVIOPEC Mobile Strategy

**Status:** Design only — not authorized for implementation  
**Constraint:** Safety-critical actions use the **same backend authorization** as web. Offline sign-off is **not** assumed safe.

---

## 1. Clients

| Client | Role |
|--------|------|
| Web (current) | System of record UX; vanilla JS; responsive |
| Tablet | Hangar / shop; large finding detail, inspection queue |
| Phone | Notifications, queues, capture, lookup — not a second certifying system |

Do not build a React Native rewrite of Workspace Engine as a prerequisite. A **responsive web app** (PWA optional) is Phase 1 of mobile. Native shells are later for camera, push, and barcode convenience.

---

## 2. Mobile use cases (priority)

Must-have (when mobile is authorized):

- assigned work list
- finding detail (read + allowed actions)
- inspection queue
- notifications
- photo evidence capture → `ops_attachments` / files with classification
- document **view** of authorized revisions

Should-have:

- barcode / QR for parts and job cards (logistics already conceptually supports scan)
- parts request (logistics)
- professional profile, jobs, publications (ecosystem)

Later:

- messaging/support (L1)
- offline **read caches** of already-authorized records

---

## 3. Offline

### Allowed offline (eventually)

- Read of previously fetched, entitlement-valid, unclassified-or-permitted documents
- Draft notes stored locally **not** treated as signed work
- Queue of photo uploads

### Not allowed offline

- Technician sign-off
- Inspection accept/reject
- Finding close / reopen
- Policy or numbering changes
- Authority evidence release

### If offline write is ever considered (DO NOT BUILD YET)

A design review must specify:

- conflict (server wins vs merge)
- clock trust
- replay of idempotency keys (findings already use idempotency on several mutations)
- what happens if eligibility expired while offline
- cryptographic binding (device attestation) — still not a licence

Until that review, **online-only for controlled actions**.

---

## 4. Notifications on device

Push is a **channel** of the unified notification domain. Payload: “Inspection waiting” + finding **number**, not ATA narratives that leak on a lock screen. Deep link requires re-auth / existing session.

---

## 5. UX

- Large tap targets; gloved-hand spacing
- Status not color-only
- Same breadcrumbs and human finding numbers as web
- Keyboard still relevant on tablet with scanner wedge
