# PES Path D operations (OR-Tools)

Path D proposes an optimized Monday-through-Friday week plan. OR-Tools is the
selected solver, pinned at `9.15.6755`. PES remains authoritative: solving does
not change a card, and only `pes path-d import RUN_ID` can apply a reviewed
proposal through PES guards in one SQLite transaction.

## Install and health

```powershell
python -m pip install -e ".[path-d]"
$env:PES_DB_PATH = "$env:LOCALAPPDATA\PES\pes.db"
pes init
pes path-d health
```

Path D uses 15-minute units and `America/Chicago`. Working hours are 09:00–17:00,
Monday–Friday. Durations are fixed, required, positive, and divisible by 15.
An unscheduled item remains Ready; an accepted replan can return an old
Scheduled item to Ready with plan history.

## Planning fields and fixed events

```powershell
pes card update CARD-ID --field planned_duration --value 60
pes card update CARD-ID --field deadline --value 2026-08-07T17:00
pes card update CARD-ID --field earliest_start --value 2026-08-03T10:00
pes card update CARD-ID --field pinned --value true
pes path-d fixed-add TEAM-MEETING --name "Team meeting" --date 2026-08-03 --start 10:00 --end 11:00 --resource worker-1
```

`blocks` and `requires` impose hard precedence. `excludes` prevents both cards
from being scheduled. `helps` and `produces` are retained as graph facts but do
not affect Path D rule-set version 1.

Pass `--free` to `fixed-add` for an event that should be seen but not defended:
the solver may place work across it. Leaving the flag off means the event claims
its slot, which is also what every event entered before the flag existed means.

## Import a week from your calendar

`fixed-add` is one event at a time. An ordinary calendar is about eight blocks a
weekday, so a week is roughly forty commands, which is the difference between a
habit and a demonstration. `calendar-import` reads the whole week from an
iCalendar export instead.

```powershell
Invoke-WebRequest -Uri $icsAddress -OutFile week.ics
pes path-d calendar-import week.ics --week 2026-12-14 --resource kevin --dry-run
pes path-d calendar-import week.ics --week 2026-12-14 --resource kevin --capacity-from Work
```

`$icsAddress` is the private iCal address from Google Calendar's settings, under
*Integrate calendar*. PES does not reach the network: fetching the file is one
line in your own shell, where you can see what arrived before PES reads it.

Three things it gets right, because getting them wrong quietly is worse than
failing loudly.

**Free and busy come from the calendar.** `TRANSP:TRANSPARENT` is iCalendar for
"does not block time" and loads as `blocks_time = 0`. Absent or `OPAQUE` claims
the slot. That is the same reading `pes/path_d/service.py` and PES V2 already
apply, so an imported week and a hand-entered one reach the same answer — there
is a test that holds it to exactly that.

**A recurring block becomes the days it falls on.** A daily break is one VEVENT
with an `RRULE`; the week it describes is seven rows. `INTERVAL`, `COUNT`,
`UNTIL` and `BYDAY` behave as the standard says, `EXDATE` removes the
occurrences you deleted, and a `RECURRENCE-ID` override replaces the one you
moved. An event that runs past midnight claims both days, because losing the
tail would offer tomorrow morning twice.

**Nothing is dropped in silence.** Every event the reader cannot use is printed
as `SKIPPED` with the reason, and every judgement call it made is printed as a
`note` — an all-day event loaded as `00:00-23:59`, a cancelled event left off
the week, a recurrence rule expanded without time zones.

`--dry-run` reports the week and writes nothing. A second import over a week
that already has fixed events is refused until you pass `--replace`, which
deletes only that week's rows and leaves every other week alone; importing the
same file twice with `--replace` produces the same rows. Either way the write is
one transaction, so a half-imported week cannot happen.

`--capacity-from PREFIX` sets the week's capacity from the blocks that say when
you work: weekday blocks marked free whose name starts with `PREFIX`. Blocks that
claim their slot are bookings, not capacity, and the weekend is left out because
Path D plans Monday to Friday. The hours then go through `compute_capacity`,
PES's own 70% rule, rather than a second rule written in the importer. With
nothing matching, it refuses and changes neither capacity nor fixed events.

## Solve, review, and import

```powershell
pes capacity set --week 2026-08-03 --total 40 --fixed 12 --meals 6 --recovery 6
pes path-d solve --week 2026-08-03 --time-limit 10 --seed 1
pes path-d show RUN-ID
pes path-d import RUN-ID
pes day --date 2026-08-03
```

Review `blocks`, `unscheduled`, `errors`, `hard_score`, `soft_score`, and
`stopped_by_limit` before import. A feasible result has hard score 0. Higher
soft scores are better. Version 1 weights are: scheduled 10000, priority 100,
risk 25, and plan-change 10 (reserved for replan stability). A soft score never
overrides a hard constraint.

Reject without changing PES:

```powershell
pes path-d reject RUN-ID
```

Every run stores the input snapshot/hash, solver and rules versions, weights,
seed, time limit, status, score, solve time, and output. Import is blocked when
the PES input hash has changed, the result is infeasible, the proposal was
rejected, or independent PES guards reject the output.

## Replan and what-if

A normal new solve is a replan: it snapshots current PES facts, produces a new
run ID, and retains all older runs. Review its differences in the proposed
blocks and `plan_history` after import.

What-if uses copied facts and cannot be imported:

```powershell
pes path-d solve --week 2026-08-03 --what-if '{"capacity":{"schedule_limit":8}}'
pes path-d solve --week 2026-08-03 --what-if '{"commitments":{"CARD-ID":{"priority":100}}}'
pes path-d runs
```

To plan only a defined project/work packet, pass a comma-separated card scope.
Unrelated invalid Ready cards remain untouched:

```powershell
pes path-d solve --week 2026-08-03 --cards CARD-A,CARD-B,CARD-C
```

For a long solve, choose a unique run ID and use another terminal to request a
cooperative stop. The best feasible proposal found is returned with status
`STOPPED` and `stopped_by_user: true`:

```powershell
pes path-d solve --week 2026-08-03 --time-limit 300 --run-id WEEK-2026-08-03-R1
pes path-d stop WEEK-2026-08-03-R1
```

Run a normal solve after choosing a what-if result, then review and import that
new live proposal.

## Authority boundary

The solver may propose only dates, times, duration, owner, and planned result.
It cannot activate or complete work, make or approve proof, execute fallback,
or write actual start/end/result fields. PES continues to enforce Single-Active,
proof, fallback, state transitions, capacity, logs, and terminal records.

## Field protocol

```powershell
pes protocol start --path D
pes protocol status RUN-ID
```

Path D is not certified Done until the two-week checklist protocol and control
baseline are complete, even when all software tests pass.
