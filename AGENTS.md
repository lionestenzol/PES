# AGENTS.md

For an LLM working on this repository. A person should read
`pes-project/docs/HOW_TO_USE.md` instead.

Read this before the first edit. Most of it is things that cost a previous
session real time.

## What this is

PES — a commitment execution and control system. Lifecycle: Captured, Ready,
Scheduled, Active, Completed, Verified, Done, plus Paused, Blocked, Canceled.
Every move is gated.

**One system, five runtimes.** This is the single most important fact about the
codebase. Paths A (CLI/TUI), B (Temporal), C (Camunda 8), D (OR-Tools) and E
(HTTP) are five ways to run the same rules, not five systems.

## Layout

```
pes-project/                 the actual project; cd here first
  pes/engine/                the shared rules — change behaviour HERE
    constraint_engine.py       every gate, the roles, the verification record
    state_machine.py           VALID_TRANSITIONS and move_card
    graph_engine.py            dependency links
    time_engine.py             the weekly limit
  pes/commands/              Path A command handlers
  pes/temporal/              Path B
  pes/camunda/               Path C
  pes/path_d/                Path D
  pes/path_e/                Path E
  pes/pes_cli.py             the one door: parser and dispatch
  pes/database.py            schema, migrations, the log guards
  tests/                     pytest
  docs/                      per-path operations, and the three docs below
```

Start with `docs/REASSESS.md` for the current state and the open questions.

## Hard rules

**1. A shared rule gets written once.** Five runtimes means a rule spelled out
per path has to be changed in five places and will drift. It has drifted before.
Put the rule in `pes/engine/` and have every path call it.

`tests/test_path_comparison.py` holds `SHARED_RULES`. Each row names the
function every path must call and the literals no path may spell out again. Add
a row when you add a shared rule. It currently enforces:

| rule | the function | what no path may restate |
|---|---|---|
| separation of duties | `guard_separation_of_duties` | `HIGH_PRIORITY` |
| unfinished blockers | `unfinished_blockers` | `link_type IN ('blocks','requires')` |
| verification record | `record_verification` | `verified_by=excluded.verified_by` |

**2. Before you add a gate, say out loud that it costs five.** If what is being
asked for is scaffolding rather than a rule, say so instead of building it.

**3. Do not decide the open questions.** `docs/REASSESS.md` lists four. They are
forks where either answer is defensible. Bring them back to the owner; do not
pick one as a side effect of some other change.

**4. Ask before pushing.** Commit freely, push on request. Do not open a pull
request unless asked.

**5. Commit as `Claude <noreply@anthropic.com>`.** Any other author shows the
commits Unverified.

## Invariants — do not break these

**The log is append-only, and it is enforced in SQLite, not in Python.** Two
triggers on `log` refuse UPDATE and DELETE. They are conditional on
`log_maintenance` being empty rather than being dropped and recreated, because
SQLite commits `DROP TRIGGER` outside the caller's transaction while the
recreate lands inside it — the first version of this left the log permanently
open after one rollback. The only way in is
`pes.database.rewriting_the_log(conn, reason)`, and the reason is required.

**The log has no foreign key to `commitments`.** On purpose. History outlives
the card.

**One verification, one signature.** `proof_index` is the current answer;
`proof_history` is the append-only trail. Two functions, and the split is the
whole subtlety:

- `record_verification(...)` — the write that *certifies*. Appends to the trail.
  Call it exactly once per certification.
- `refresh_verification(...)` — a projection or rebuild catching up with a
  verification already recorded. Current answer only.

Three things replay one verification: the move on to Done carries the same
proof, Camunda's projection runs again for that move, and a Temporal rebuild
replays its whole event log. Recording on any of them counts replays as
signatures. Camunda's `store_proof` keeps its own upsert deliberately — it files
the proof artifact without claiming a verifier, and routing it through
`record_verification` would overwrite a verifier name with NULL.

**A refusal exits non-zero.** Handlers do not catch gate errors.
`pes.pes_cli.main` has the single handler that prints and returns 1. The
completion gate explains itself at length, so it prints its own output and
raises `pes.commands.Refused`, which `main` turns into an exit code without
printing twice.

**`move_card(card_id, target, _conn=None, **kwargs)` does not own the
transaction when `_conn` is passed.** It does not begin, commit or roll back.
The caller does. Both real callers (`path_e/core.py`, `tui.py`) get this right.
A test that passes `_conn` and forgets to commit will report a move that
silently did not happen.

**Every path reaches `pes`.** `tests/test_one_door.py` fails if a path drops off
the parser, or if a new `[project.scripts]` entry appears with no equivalent
under `pes`. Add the equivalent and record it in `SCRIPT_EQUIVALENTS`.

## Verifying your work

```
cd pes-project
python -m pytest -q
```

**Expect 397 passed, 37 failed, 1 skipped.** All 37 failures are Path B needing
a Temporal server; `temporal.download` is blocked in the usual sandbox. They are
not a regression and chasing them is wasted effort.

Check you added none of your own:

```
python -m pytest -q 2>&1 | grep FAILED | grep -v "test_path_b.py\|acceptance_parity"
```

That must print nothing.

**Prove a new test bites.** Put the bug back, watch the test fail, restore. A
test written after a fix and never seen to fail is not evidence. Several in this
suite were checked that way and two of them were wrong on the first try.

## Gotchas that cost a previous session real time

- **`guard_schedule` reads the card row, not kwargs.** Write `planned_date` and
  `planned_duration` onto the row before calling it, or it refuses with
  `planned_date not set`.
- **`planned_duration` relies on SQLite column affinity.** `"60"` is stored as
  integer 60 and is correct; `"abc"` stays text and is refused; `60.5` stays
  real and is refused. There is no hole here — do not "fix" it.
- **The Temporal activity is `reserve_capacity`, not `reserve_schedule`.** Grep
  `@activity.defn` rather than guessing names.
- **Column names are not what you would guess.** It is `note` not `notes`,
  `state_from`/`state_to` not `from_state`/`to_state`. Read `PRAGMA table_info`
  instead of assuming.
- **Hold no open connection while a path does `BEGIN IMMEDIATE`.** You will get
  `database is locked` and think you found a bug in the code.
- **There is no `sqlite3` binary in the usual sandbox.** Query from Python.
- **`pes card define` takes a positional id.** Cards are named by their owner,
  not generated.
- **A SQLite `BEFORE DELETE` trigger does not fire when the delete matches zero
  rows.** A test that empties a table and then checks the guard fired is testing
  nothing.
- **`pes` with no arguments must not touch the database.** It prints the way in
  and returns before `init_db()`. A test asserts this.

## Writing

Short sentences. Plain words. Do not stack small observations so they read like
problems — if something is not broken, do not imply that it is. State what is
true, then stop. No running tally of your own mistakes.

Commit messages say what changed and why it mattered, in the same voice. Look at
`git log` before writing one.

## The three documents

- `pes-project/docs/HOW_TO_USE.md` — for a person driving the system
- `pes-project/docs/REASSESS.md` — current state, what done means, what is open
- `AGENTS.md` — this file
