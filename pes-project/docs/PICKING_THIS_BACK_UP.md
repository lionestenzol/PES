# Picking this back up

Branch: `path-d-pes-v2-bridge`. Four commits, all pushed, all Verified.

Written at the end of a session that tested every path end to end, broke what
could be broken, and fixed three things. Nothing here is urgent. The three open
questions at the bottom are decisions, not bugs.

## What the testing found

The gates are sound. Sixty-seven attempts to get past them — empty pillars,
zero and negative durations, a week with no capacity row, the 680th minute of a
679-minute week, two cards active at once, a worker certifying his own work,
un-verifying something another card depends on, a card linked to itself. Every
one refused, for the right reason, and the card stayed where it was. Two paths
racing for the single active slot: one got it, one was told no.

A full week ran clean on all five paths — six cards, two dependencies, a vendor
going quiet, a draft paused at lunch and resumed, a high-stakes sign-off. Path A
through the real CLI, E in process, C through its job handlers, D through the
real solver, B through its activities called directly. Same week, same answers.

What was broken was not the gates. It was everything around them.

## What got fixed

**`5e94cf2` — a refusal now exits non-zero.** Eight command handlers caught the
gate's error, printed it, and returned normally, so `pes card move X --to done`
printed `Error: Invalid transition` and exited 0. The gates were fine and the
database was never touched, but nothing reading `$?` could tell a refused move
from a completed one. The completion gate explains itself at length, so it keeps
its own output and raises `Refused`, which `main` turns into an exit code
without printing twice.

**`5e94cf2` — every verification keeps its signature.** `proof_index` is one row
per card and all four writers upserted it, so re-verifying overwrote who
certified it the time before. That undercuts the gate it serves: a week of
quietly signing off on your own high-risk work is only visible afterwards if the
earlier signature is still there.

`proof_index` still answers "who certified this card now" and `pes proof` still
reads it. Behind it is `proof_history`, append-only, one row per certification,
with no key into `commitments` so the trail outlives the card.

The four upserts are one function now, and the split in it is the whole
subtlety:

- `record_verification` — the write that certifies. Appends to the trail.
- `refresh_verification` — a projection or rebuild catching up with a
  verification already recorded. Current answer only.

Three things replay one verification: the move on to Done carries the same
proof, Camunda's projection runs again for that move, and a Temporal rebuild
replays its whole event log. Recording on any of them counts replays as
signatures. Camunda's `store_proof` keeps its own upsert on purpose — it files
the proof artifact without naming a verifier.

**`960fd83` — the log is append-only.** It could be edited, back-dated, deleted
a line at a time or emptied, and deleting a card took its history with it. Two
triggers now refuse UPDATE and DELETE, in SQLite rather than in the application,
so the rule holds against a hand on the database file. INSERT stays unguarded:
appending is what a log is for, and no trigger can tell a line a path wrote from
one typed by hand.

The cascade is gone, so history outlives the card. An existing database gets the
table rebuilt, every line carried across with its id and timestamp.

Maintenance has one way in, `rewriting_the_log(conn, reason)`, and the reason is
not optional. The first version of that dropped the triggers and recreated them
in a `finally`; SQLite commits a DROP TRIGGER outside the caller's transaction
while the recreate lands inside it, so one rollback left the log permanently
open. The permission is a row in `log_maintenance` instead, written in the
caller's own transaction, and the triggers never leave the schema.

**`1d945bd` — work can be blocked before the day it was planned for.** Blocked
was reachable only from Active, so the only way to record a vendor going quiet
on Monday was to send Thursday's card back to Ready — which threw away the
planned day and left no reason, no waiting-for and no review date. The
information about why the week changed was exactly what got dropped.

## Checking it yourself

```
cd pes-project
python3 -m pytest -q
```

Expect 37 failed, 386 passed. All 37 are Path B needing a Temporal server; if
`temporal.download` is reachable where you run it, they should pass.

The findings each have a test. To see just those:

```
python3 -m pytest -q -k "append_only or maintenance or older_database"
python3 -m pytest -q -k "signature or recorded_once or exits_non_zero"
python3 -m pytest -q tests/test_core.py -k "blocked or blocking or scheduled_work"
python3 -m pytest -q -k "restates or transition_laws"
```

The third is scoped to `test_core.py` on purpose: unscoped, `blocked` also
matches two Path B tests that need the server.

Every one of them was checked by putting the bug back and watching it fail. The
throwaway scripts that found all this are gone with the container; the tests are
the part worth keeping.

`tests/test_path_comparison.py` holds the anti-drift table. A rule that each
path writes out for itself is a rule that can drift, and has. Each row is one
shared rule: the function every path must call, and the literals none of them
may spell out again. A new shared rule is a new row.

## Three things waiting on you

**Should Path D cap a single day?** Twelve Ready cards of 45 minutes each, spread
by hand across the week, came back as 7.5 hours on Monday and 1.5 on Tuesday —
two days used out of five, and ten of the twelve moved off the day they were
planned for. Nothing is violated: it fits inside working hours and well under
the weekly limit. Once the cards are Scheduled the plan-change penalty holds all
twelve to their day. So the question is only about Ready work, and it is a
question about what you want a week to look like, not a defect.

**Should a blocked card keep holding the week's minutes?** It does today, from
either route in:

```
scheduled 90 of 120  ->  the week holds 90 min
blocked it           ->  the week still holds 90 min
45 more minutes      ->  refused: weekly limit exceeded (135 min)
unblocked to Ready   ->  the week holds 0 min
```

`Active -> Blocked` has always behaved that way. There is a test stating it
plainly, so changing it would be deliberate rather than accidental.

**Which mechanism owns the single active slot?** There are two, and they can
disagree. `active_lock` is a table with one row; `guard_active` asks
`commitments.state` instead. Path B and Path C take the lock; Path A and Path E
read the state. A card can hold the lock while another card is Active by state.
`active_lock` appears in the tests exactly once, in the fixture that clears it —
nothing asserts the two agree.

Either answer is defensible. Whichever you pick, the explanation in `tui.py`
about what holds the active slot has to move with it.

## What was deliberately left alone

The 37 Path B failures. They need a Temporal server and the network here blocks
it. Not a regression, and not worth chasing from a sandbox.

The bare `80` in `camunda/cli.py` and twice in `temporal/workflow.py`. The two in
`workflow.py` cannot be fixed by importing `pes.engine` — a Temporal workflow
sandbox will not allow the import. The anti-drift test reads only
`state_machine.py`, `camunda/services.py` and `temporal/activities.py`, so it
does not catch them. Worth knowing before someone moves the threshold.
