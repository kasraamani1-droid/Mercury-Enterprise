# AVIOPEC permissions

Authorization is **server-side**. The UI may hide navigation; it is not a security boundary.

## Session roles (Mercury)

Administrator · Operator · Reviewer · Viewer

These remain the login principals. Aviation jobs are **overlays**, not a second login system.

## Aviation profiles (`aviopec_profiles`)

| Profile | Typical session role | Intent |
|---------|----------------------|--------|
| administrator | Administrator | Tenant administration |
| manager | Operator | Operational summary + close |
| supervisor | Operator | Assign, close, oversee |
| technician | Operator | Create findings, perform and sign work |
| inspector | Reviewer | Accept / reject inspection |
| engineer | Operator | Read / annotate (limited Alpha) |
| planner | Operator | Read / assign (limited Alpha) |
| readonly | Viewer | View records and timeline |

Effective grants = session-role ops permissions **intersected** with the profile catalog. Temporary/custom platform grants may add permissions; they cannot restore a permission the profile removed except via those extras.

Administrator session short-circuits to the full ops catalog.

## Granular permissions

```
organization.manage  facility.manage  user.create  user.manage
aircraft.create  aircraft.edit
finding.create  finding.edit  finding.assign  finding.change_priority
finding.close  finding.read
work.perform  work.edit  work.sign
inspection.submit  inspection.accept  inspection.reject  inspection.read
technical_record.view  technical_record.export
timeline.view  audit.view
```

Technician cannot assign or inspect. Inspector cannot start or sign work. Overlay `/api/v1/aviopec` uses `finding.view` / `aircraft.view` for tenant reads (Mercury matrix). Findings APIs use `finding.read`.

See also [docs/RBAC.md](docs/RBAC.md).
