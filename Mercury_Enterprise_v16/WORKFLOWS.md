# AVIOPEC workflows

## Finding lifecycle (canonical)

```
OPEN → ASSIGNED → IN_WORK → AWAITING_INSPECTION
                              ↓
                          REJECTED → REWORK → AWAITING_INSPECTION
                              ↓
                           CLOSED → REOPENED → ASSIGNED | IN_WORK → …
OPEN / ASSIGNED / IN_WORK / REJECTED / REWORK / REOPENED → CANCELLED
```

Implemented in `backend/app/aviopec/workflow.py`. Findings service **must not** assign `finding.status` except through `_transition_finding` → `transition_finding_status`.

`AWAITING_INSPECTION → CLOSED` requires `inspection_accepted=True`. Users cannot PATCH a status field. History is `ops_finding_transitions` + canonical events. `REOPENED` is an explicit status; original closure fields remain.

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

Default **independent inspection**: the username on the technician signature cannot accept or reject that cycle. Organizations administer this at `/api/v1/aviopec/admin/inspection-policy` (reason required). Completed cycles are not rewritten.

## Closure and corrections

A CLOSED finding is read-only on normal edit endpoints. Signed actions, completed cycles, technical records, and `ops_events` have no update/delete API.

**Reopen** (`finding.reopen`, reason required) is additional operational work: `CLOSED → REOPENED`. Original closure is preserved. A new work item is opened. Event: `FINDING_REOPENED`.

**Amendment** (`technical_record.amend`, reason required) is a historical correction/annotation. Original snapshot JSON is not mutated. Event: `RECORD_AMENDED`.

If a reopened finding is closed again, `ops_technical_record_revisions` stores revision 2+. Revision 1 remains. See `docs/AVIOPEC_RECORD_CONTROL.md`.

## Events and timeline

Canonical store: `ops_events` (`docs/AVIOPEC_EVENTS.md`). Aircraft timeline: `GET /api/v1/aircraft/{id}/timeline` (`event_type`, `since`, `until`, `limit`, `offset`). Audit list: `GET /api/v1/ops/events`. Overlay `aviopec_events` dual-writes into `ops_events`. Mercury `GET /api/v1/events` is the connectors event bus.

## AI

`POST /api/v1/ops/ai/assist` is advisory. It must not sign, inspect, close, release, or invent technical references. Licensed personnel remain responsible.

## Alpha acceptance

See `backend/tests/test_aviopec_alpha.py`, `backend/tests/test_aviopec_hardening.py`, and `backend/tests/test_aviopec_admin.py`.
