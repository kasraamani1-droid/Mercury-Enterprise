# AVIOPEC workflows

## Finding lifecycle

```
OPEN → ASSIGNED → IN_WORK → AWAITING_INSPECTION
                              ↓
                          REJECTED → REWORK → AWAITING_INSPECTION
                              ↓
                           CLOSED
OPEN / ASSIGNED → CANCELLED
```

Users cannot PATCH a status field. Transitions are recorded on `ops_finding_transitions` and `ops_events`.

Inspection is the only path out of `AWAITING_INSPECTION` (accept → close when remaining work is done; reject → `REJECTED`).

## Technician path

1. Create finding (human number, e.g. `AVP-CL35-2026-000001`).
2. Supervisor assigns (`finding.assign`).
3. Technician starts work.
4. Record one or more maintenance actions (append-only).
5. Attach at least one technical reference (revision stored).
6. Optional attachment metadata.
7. Complete work.
8. Sign with `confirm: true`. Required: action + reference + eligible work item. Signature is immutable; a later sign-off is a new revision.

Work then moves to `AWAITING_INSPECTION` and a new inspection cycle is created.

## Quality path

Inspector opens a `SUBMITTED` cycle. The payload includes aircraft, finding, work, actions, signatures, references, attachments, and history.

- **Accept** (`confirm: true`) — inspector signature; work item `CLOSED`; if no remaining open work, finding closes and a technical record snapshot is written.
- **Reject** (`confirm: true`, reason required) — cycle stays `REJECTED` forever. Technician restarts (`REJECTED` → `REWORK`), records a corrective action, signs again (revision N+1), which creates **cycle 2**. Cycle 1 is not overwritten.

Inspector cannot inspect work assigned to themselves.

## Closure

A finding becomes read-only (`immutable`). Later change requires a future amendment/reopen design (not in Alpha). Technical record JSON is the source for a future regulatory PDF.

## Events and timeline

Every meaningful action writes `ops_events` (and Mercury audit). Aircraft timeline is `GET /api/v1/aircraft/{id}/timeline` filtered by that aircraft. Do not duplicate timeline rows in a second table.

## AI

`POST /api/v1/ops/ai/assist` is advisory. It must not sign, inspect, close, release, or invent technical references. Licensed personnel remain responsible.

## Alpha acceptance

See `backend/tests/test_aviopec_alpha.py` — Graphical WX on C-GAVP, reject then accept, technical record, timeline, cross-tenant denial.
