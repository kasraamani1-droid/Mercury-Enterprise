# AVIOPEC workflows

## Finding lifecycle (canonical)

```
OPEN → ASSIGNED → IN_WORK → AWAITING_INSPECTION
                              ↓
                          REJECTED → REWORK → AWAITING_INSPECTION
                              ↓
                           CLOSED
OPEN / ASSIGNED / IN_WORK / REJECTED / REWORK → CANCELLED
```

Implemented in `backend/app/aviopec/workflow.py`. Findings service **must not** assign `finding.status` except through `_transition_finding` → `transition_finding_status`.

`AWAITING_INSPECTION → CLOSED` requires `inspection_accepted=True`. Users cannot PATCH a status field. History is `ops_finding_transitions` + canonical events.

## Technician path

1. Create finding (server number, e.g. `AVP-CL35-2026-001284` — CL35 is the **model code**, not a global constant).
2. Supervisor assigns (`finding.assign`).
3. Technician starts work.
4. Record one or more maintenance actions (append-only).
5. Attach at least one technical reference (revision stored).
6. Optional attachment metadata.
7. Complete work.
8. Sign with `confirm: true`. Required: action + reference + `work.sign` + **eligible personnel authorization**. Signature is immutable; a later sign-off is a new revision.

Work then moves to `AWAITING_INSPECTION` and a **new** inspection cycle is created.

## Quality path

Inspector opens a `SUBMITTED` cycle.

- **Accept** (`confirm: true`) — inspector eligibility + signature; work item `CLOSED`; if no remaining open work, finding closes and a technical record snapshot is written.
- **Reject** (`confirm: true`, reason required) — cycle stays `REJECTED` forever. Technician restarts (`REJECTED` → `REWORK`), records a corrective action, signs again (revision N+1), which creates **cycle 2**. Cycle 1 is not overwritten.

Default **independent inspection**: the username on the technician signature cannot accept or reject that cycle. Organizations may set `independent_inspection_required` to false (no UI yet).

## Closure and corrections

A finding becomes read-only (`immutable`). Signed actions, completed cycles, technical records, and `ops_events` have no update/delete API.

Alpha does **not** implement reopen. A correction is: reject → rework → new action → new signature → new cycle. After close, a future amendment/reopen/supersede API is required.

## Events and timeline

Canonical store: `ops_events` (`docs/AVIOPEC_EVENTS.md`). Aircraft timeline: `GET /api/v1/aircraft/{id}/timeline` (`event_type`, `since`, `until`, `limit`, `offset`). Audit list: `GET /api/v1/ops/events`. Overlay `aviopec_events` dual-writes into `ops_events`. Mercury `GET /api/v1/events` is the connectors event bus.

## AI

`POST /api/v1/ops/ai/assist` is advisory. It must not sign, inspect, close, release, or invent technical references. Licensed personnel remain responsible.

## Alpha acceptance

See `backend/tests/test_aviopec_alpha.py` and `backend/tests/test_aviopec_hardening.py`.
