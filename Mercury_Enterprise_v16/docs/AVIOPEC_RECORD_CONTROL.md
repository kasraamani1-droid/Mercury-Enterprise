# AVIOPEC record control

CLOSED findings stay protected. This document describes the two controlled exceptions: **reopen** (more operational work) and **amendment** (historical correction without reopening work). They are not interchangeable.

## Closed finding protection

Normal edit, assign, work, sign, and close endpoints still reject `CLOSED` records (HTTP 409). There is no in-place rewrite of:

- original technician sign-off
- inspection cycles
- technical-record snapshot JSON
- `ops_events`

## Reopen (operational)

**State:** explicit `REOPENED`.

```
CLOSED → REOPENED → ASSIGNED | IN_WORK → AWAITING_INSPECTION → CLOSED
REOPENED → CANCELLED
```

`POST /api/v1/findings/{id}/reopen` requires:

- `finding.reopen`
- active personnel + facility eligibility
- reason (minimum 8 characters)

Effects:

- original closure fields are copied to `original_closed_at` / `original_closed_by` / `original_closure_statement` if not already set
- `immutable` is cleared so controlled workflow can continue
- original `closed_*` history is not erased
- a **new** work item is opened; previous work, sign-offs, and inspection cycles remain
- event `FINDING_REOPENED` (aircraft timeline)

Reopen is additional maintenance workflow. It does not pretend the original closure never happened.

## Reclose and technical-record revisions

The technical record row (`ops_technical_records`) stays 1:1 with the finding. The original `snapshot_json` is **never overwritten**.

Each closure writes `ops_technical_record_revisions`:

| Revision | Meaning |
|----------|---------|
| 1 | Original closure |
| 2+ | Closure after reopen |

Events: `FINDING_RECLOSED`, `TECHNICAL_RECORD_REVISION_CREATED`.

UI default is the latest revision; revision 1 remains visible as the original record.

## Amendment (historical correction)

`POST /api/v1/technical-records/{id}/amendments` requires `technical_record.amend`, active personnel, reason, and amended text.

Creates `ops_record_amendments` linked to the original record. Snapshot JSON is not mutated. Event: `RECORD_AMENDED` (aircraft timeline).

Use amendment when the historical record needs a correction/annotation **without** reopening maintenance work.

## Numbering

Default format: `{prefix}-{type}-{year}-{seq}` e.g. `AVP-CL35-2026-001284`.

- Type token = aircraft **model code**
- Optional facility token
- Sequence is never rewound
- Preview does not consume a sequence
- Changing a rule does not renumber existing Findings
- Server rejects a configuration whose **next** formatted number already exists

## Independent inspection

Default: required at organization scope (`organizations.independent_inspection_required` plus `aviopec_inspection_policies`).

Policy changes require a reason and emit `INSPECTION_POLICY_CHANGED` (audit, not aircraft timeline). Completed inspection rows are not rewritten.

## Personnel eligibility

Controlled actions still require **permission and** a current authorization:

| Action | Permission | Authorization types |
|--------|------------|---------------------|
| Technician sign-off | `work.sign` | `stamp`, `maintenance_signoff`, `aca` |
| Inspection decision | `inspection.accept` / `inspection.reject` | `inspector`, `independent_inspection`, `aca` |

Denied when: expired authorization, inactive/suspended personnel, wrong tenant, missing permission, authorization without permission, or permission without required authorization.

Inactive personnel identity snapshots on historical signatures remain.
