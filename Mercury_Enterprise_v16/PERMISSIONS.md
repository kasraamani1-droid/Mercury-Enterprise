# AVIOPEC permissions

Authorization is **server-side**. The UI may hide navigation; it is not a security boundary.

## Session roles (Mercury)

Administrator · Operator · Reviewer · Viewer

These remain the login principals. Aviation jobs are **overlays**, not a second login system.

## Aviation profiles (`aviopec_profiles`)

| Profile | Typical session role | Default intent |
|---------|----------------------|----------------|
| administrator | Administrator | Full catalog |
| manager | Operator | Operational summary, assign, close, export |
| supervisor | Operator | Assign, oversee, limited close |
| technician / AME | Operator | Create findings, perform, complete, sign |
| inspector | Reviewer | View + accept / reject inspection |
| engineer | Operator | Create/edit findings, references, view records |
| planner | Operator | View, assign, create work |
| readonly / customer | Viewer | View findings, inspections, records, timeline |

Effective grants = session-role ops permissions **intersected** with the profile catalog. Permissions remain authoritative; organizations can customize later without renaming session roles.

Administrator session short-circuits to the full ops catalog **unless** that user has an inactive/suspended AVIOPEC profile.

Inactive or suspended personnel receive no ops grants. Frontend Administration visibility is not authorization. See `docs/AVIOPEC_ADMINISTRATION.md`.

## Granular permissions

```
organization.manage  facility.manage  user.manage
aircraft.create  aircraft.view  aircraft.edit
finding.create  finding.view  finding.read  finding.edit  finding.assign  finding.close  finding.reopen
work.create  work.edit  work.perform  work.complete  work.sign
reference.add  attachment.add
inspection.view  inspection.read  inspection.accept  inspection.reject
technical_record.view  technical_record.export  technical_record.amend
timeline.view  audit.view
```

Aliases (both names grant the same access):

- `finding.view` ↔ `finding.read`
- `inspection.view` ↔ `inspection.read`
- `work.create` ↔ `work.edit` (create also implies edit for Alpha)
- `work.complete` also accepts `work.perform`

Technician cannot assign or inspect. Inspector cannot start or sign work.

## Personnel eligibility (not a permission)

`work.sign` and `inspection.accept` / `inspection.reject` additionally require:

- active `org_users` status
- organization membership
- facility access (membership site or org-wide)
- active `personnel_employees` row
- current authorization: `stamp`, `maintenance_signoff`, or `aca` for sign-off; `independent_inspection`, `inspector`, or `aca` for inspect
- effective / expiry dates when present

Independent inspection is **on by default** (`organizations.independent_inspection_required`). The technician who signed cannot inspect that cycle.

See [docs/RBAC.md](docs/RBAC.md) and [docs/AVIOPEC_EVENTS.md](docs/AVIOPEC_EVENTS.md).
