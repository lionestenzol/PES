# Path D to PES V2 bridge

Path D answers *what is a good week?* with CP-SAT. PES V2 answers *can this week
be proved feasible, and is the proof worth trusting?* with a hash-bound,
append-only ledger. This bridge is the only code that knows both systems, and
the dependency points one way: nothing in PES V2 imports anything from here, and
this module imports nothing from PES V2. The contract between them is a pair of
JSON documents, validated on the far side against the PES V2 type registry.

The reason the handoff exists at all is that a CP-SAT solve is not reproducible.
Change the solver version, the thread count or the time limit and an equally
optimal week can come back in a different arrangement. So PES V2 does not try to
reproduce the search. It re-derives feasibility from the plan itself — its own
overlap scan, its own minute arithmetic, no call into the checker that produced
the plan — and records that re-derivation as proof. The solver proposes; the
ledger proves.

## What crosses the boundary

| Produced here | Consumed there |
| --- | --- |
| `request.json` | `schedule.request/v1` |
| `plan.json` | `schedule.plan/v1` |

PES V2 then runs `schedule.check/v1` followed by `schedule.render/v1`, both
approval-gated and both proof-backed.

## Export a week

```powershell
pes path-d solve 2026-08-03
python -m pes.path_d.pes_v2_bridge 2026-08-03 --out .\handoff
```

That writes `request.json`, `plan.json` and `export_notes.txt`. On the PES V2
side:

```powershell
pes-release init
pes-release request start.json      # action start,   session wk
pes-release request attach.json     # name request, type schedule.request/v1
pes-release request attach.json     # name plan,    type schedule.plan/v1
pes-release request assess.json     # goal schedule.report/v1, sources [request, plan]
pes-release request approve.json    # kind intake, sha <plan_sha256>
pes-release request enqueue.json
pes-release request work.json
```

`assess` must name both sources explicitly. PES V2 refuses to guess when a goal
needs two inputs; it returns a clarification instead, which is the designed
behaviour, not an error.

## Conversions that are not mechanical

Three differences between the systems are real, and each one is recorded in
`export_notes.txt` rather than applied silently.

**Hours to integer minutes.** `capacity.schedule_limit` is stored as REAL hours.
PES V2 takes integer minutes, matching its integer-cent discipline. The
conversion is exact where it can be and floors otherwise. Flooring can only
tighten the limit, never widen it — a widened limit would let an infeasible week
pass, which is the one direction that must not be possible.

**Explicit projection.** Snapshot rows are full database rows carrying
`created_at`, `schedule_status`, `projection_version` and much else. The PES V2
types set `additionalProperties: False`, so every forwarded field is named
explicitly. This is load-bearing, not tidiness: a solver block carries
`planned_result`, and forwarding a row whole makes the far side reject it at type
level.

**Absent, not null.** Optional bounds are NULL in SQLite. PES V2 types them as
non-empty strings, so a NULL bound is omitted rather than sent as null.

## What the bridge refuses

Every refusal raises `BridgeError` and names the card or field. None is
downgraded to a warning, because a quietly degraded export is worse than no
export — it produces a receipt that looks like proof of a week nobody checked.

- No capacity row for the week.
- A NULL, negative or non-numeric schedule limit.
- A card with no owner. PES V2 checks overlap per resource; an ownerless block
  cannot be checked for conflict.
- A card whose `planned_duration` is NULL, zero or negative.
- A bound that is not `YYYY-MM-DDTHH:MM`.
- A fixed event missing any of its five fields.
- A solver status outside `OPTIMAL` and `FEASIBLE`.
- A solve that produced no blocks. An empty plan satisfies every feasibility
  rule, so exporting one would earn a receipt that proves nothing.
- Intake drift. The snapshot is read before the solve and its content hash
  compared against the one the solve reports. If the database moved in between,
  the export is refused rather than shipped as a matching pair that never
  matched.

## Working hours

Both systems use 09:00–17:00 Monday–Friday (`WORK_START_MINUTE`,
`WORK_END_MINUTE`). They are declared separately in each codebase. If one
changes, the other must change with it, or feasible plans will be rejected at
the boundary.

## Tests

`tests/test_pes_v2_bridge.py` covers the export of a real CP-SAT solve, the key
projection, the hours conversion in both the exact and the lossy case, and every
refusal above. Three guards are exercised against `build_request` directly
rather than through a database, because the September schema declares NOT NULL on
`schedule_limit`, `owner` and `fixed_events.resource` — those rows cannot exist
here, and `test_schema_already_forbids_the_rows_those_guards_catch` records that.
