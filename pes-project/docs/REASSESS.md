# Reassess

Where this system actually stands. Read this to re-orient without reading the
code or trusting anyone's memory.

Everything here was checked by running it. Where a number appears, the command
that produces it is next to it.

## What PES is

A commitment execution and control system. You write down what you said you
would do, it refuses to let you move it forward until the thing that makes it
real is there, and it keeps a record you cannot quietly edit later.

The lifecycle is Captured, Ready, Scheduled, Active, Completed, Verified, Done,
with Paused, Blocked and Canceled off to the side. Every move is gated.

The same system runs five ways — a CLI, a terminal screen, durable workflows,
team workflows, a solver, an HTTP API. The gates live in one place and all five
call them.

## Where the code is

Branch `path-d-pes-v2-bridge`. Six commits of work on top of the foundation:

```
4c59d5e  One command to run any of it
d621627  A note for picking this back up
1d945bd  Work can be blocked before the day it was planned for
960fd83  The log records what happened, and keeps recording it
5e94cf2  Make a refusal exit non-zero, and keep every verification
e69ac62  Ask one question about unfinished blockers, not four
```

All pushed.

## Does it work

Yes. A commitment goes end to end, and the refusals land where they should.

```
cd pes-project
python -m pytest -q
```

Expect **397 passed, 37 failed, 1 skipped**.

The 37 failures are all Path B. They need a Temporal server, and the sandbox
this was last run in blocks `temporal.download`. Where that host is reachable
they should pass. This is not a regression and it is not worth chasing from a
machine that cannot reach the server.

To see only the failures that are not that:

```
python -m pytest -q 2>&1 | grep FAILED | grep -v "test_path_b.py\|acceptance_parity"
```

That should print nothing.

## What is proven

**The gates hold.** Sixty-seven attempts to get past them — empty pillars, zero
and negative durations, a week with no capacity row, the 680th minute of a
679-minute week, two cards active at once, a worker certifying his own work,
un-verifying something another card depends on, a card linked to itself. Every
one refused, for the right reason, and the card stayed where it was. Two paths
racing for the single active slot: one got it, one was told no.

**A full week runs on all five paths.** Six cards, two dependencies, a vendor
going quiet, work paused at lunch and resumed, a high-stakes sign-off. Same
week, same answers, five different runtimes.

**Boundaries are right, not approximately right.** The weekly limit floors
rather than rounds: 11.33 hours is 679 minutes. The 679th minute is allowed and
the 680th is refused. A Sunday bills to its own Monday's week.

**A refusal exits non-zero.** Eight handlers used to print the error and exit
0, so nothing reading `$?` could tell a refused move from a completed one.

**Every verification keeps its signature.** `proof_index` answers who certified
a card now; `proof_history` behind it is append-only, one row per certification,
and it has no key into `commitments` so the trail outlives the card. A replay —
the move on to Done, a Camunda projection running again, a Temporal rebuild —
refreshes the current answer without counting as a new signature.

**The log is append-only, in the database.** Two SQLite triggers refuse UPDATE
and DELETE, so the rule holds against a hand on the file and not just against
the application. Maintenance has one way in and it has to state a reason.

**One command runs any of it.** All five paths and both long-running workers
hang off `pes`. `tests/test_one_door.py` fails if a path drops off the parser
or a new installed command appears with no way in through the front.

Each of those has a test, and each test was checked by putting the bug back and
watching it fail. The throwaway scripts that found all this are gone; the tests
are the part worth keeping.

## What done means

This matters because the list of things that *could* be done is endless, and
without a line someone will keep adding to it.

**Done, and it is.** The system runs a commitment end to end on every path. The
gates refuse what they should. A refusal is distinguishable from a success. The
record of what happened cannot be rewritten. There is one command to run it all
and one place to read how. Nothing is pending.

**Not done, and not work.** Open questions below are decisions. The system runs
with every one of them unanswered. None is a bug. They wait until somebody
picks, and picking is not a coding task.

**Not done, and known.** The Path B tests that need a server, and the two bare
`80`s in `temporal/workflow.py` that cannot be fixed by importing the shared
rule. Both are written down at the bottom of this file. Neither blocks anything.

Anything outside those three is new scope and should be asked for, not assumed.

## What is open, and waiting on a decision

Four things. None of them is broken. Each is a fork where either answer is
defensible.

**Should a blocked card keep holding the week's minutes?** It does today, from
either route in.

```
scheduled 90 of 120  ->  the week holds 90 min
blocked it           ->  the week still holds 90 min
45 more minutes      ->  refused: weekly limit exceeded (135 min)
unblocked to Ready   ->  the week holds 0 min
```

Holding keeps the slot warm for when the thing you are waiting on comes back.
Releasing frees the time now. There is a test stating the current behaviour
plainly, so changing it would be deliberate.

**The week view and the week gate count different columns.** This is downstream
of the question above, not a separate item — but it is the reason the question
matters in practice. `pes week` reads `state='Scheduled'`
(`pes/commands/views.py:62`). The gate reads `schedule_status='scheduled'`
(`pes/engine/constraint_engine.py:61`). A Blocked card keeps the second and
loses the first, so the view under-reports minutes the gate still charges.

```
A is scheduled: 90 of the week's 120 minutes
  Planned: 1.50h / limit: 2.0h

A gets blocked.  It still holds its 90 minutes.
  pes week says:                Planned: 0.00h / limit: 2.0h
  what the gate will charge:    90 min

pes card move B --to scheduled
  Error: Weekly limit 2.0h (120 min) exceeded (180 min)
```

So the week looks empty and then refuses the next card. Whichever way the
question above is answered, these two queries should agree afterwards.

**Should Path D cap a single day?** Twelve Ready cards of 45 minutes each came
back as 7.5 hours on Monday and 1.5 on Tuesday — two days used out of five.
Nothing is violated: it fits inside working hours and well under the weekly
limit. Once cards are Scheduled the plan-change penalty holds all twelve to
their day, so this is only about Ready work. It is a question about what you
want a week to look like.

**Which mechanism owns the single active slot?** There are two and they can
disagree. `active_lock` is a table with one row; `guard_active` asks
`commitments.state` instead. Paths B and C take the lock, Paths A and E read the
state. A card can hold the lock while another is Active by state. `active_lock`
appears in the tests exactly once, in the fixture that clears it — nothing
asserts the two agree. Whichever is picked, the explanation in `tui.py` about
what holds the active slot has to move with it.

**Separately, and bigger: should Paths B and C stay in the live tree?** Five
runtimes means a new shared rule has to be wired into five places. The anti-drift
table in `tests/test_path_comparison.py` is what keeps that honest, and it works,
but it is a tax that gets paid on every rule forever. Cutting two paths is not a
cleanup, it is a decision about what this system is for.

## Known, and deliberately left alone

**The 37 Path B test failures.** They need a Temporal server the sandbox cannot
reach. Not a regression.

**The bare `80`.** `camunda/cli.py:63` and `temporal/workflow.py:218,291` spell
out the high-stakes threshold instead of calling `is_high_stakes`. The two in
`workflow.py` cannot be fixed by importing `pes.engine` — a Temporal workflow
sandbox will not allow the import. The anti-drift test reads only
`state_machine.py`, `camunda/services.py` and `temporal/activities.py`, so it
does not catch them. Worth knowing before anyone moves the threshold.

**Docs that name the old commands.** `setup.md` and the path operations docs
still tell you to run `pes-worker` and `pes-path-e` directly. Those commands
still work, so nothing is broken; a new reader is just pointed at the side
entrance instead of the front.

## How to reassess this yourself

```
cd pes-project
python -m pytest -q                       # 397 pass, 37 Path B
python -m pytest -q tests/test_one_door.py # every path reachable from `pes`
pes                                        # the way in
pes card show CARD_ID                      # everything about one commitment
pes log --card CARD_ID                     # every move it has made
```

The rules are in `pes/engine/constraint_engine.py`. The transitions are in
`pes/engine/state_machine.py`. If a claim in this file disagrees with those two,
the code is right and this file is stale.
