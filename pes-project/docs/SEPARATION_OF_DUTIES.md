# Separation of duties

The owner of high-stakes work may not quietly certify that it is done.

This is the oldest control in bookkeeping and the reason two people sign a
cheque. PES had every other gate — Ready, Schedule, Active, Completed, Paused,
Blocked, Verified — but nothing stopped the person who did the work from being
the person who declared it proven.

## When the gate engages

Only for a card that is **high-priority (>= 80) or high-risk**. That is the
same threshold `guard_ready` and `guard_block` already use to demand a
`fallback_action`, and it is declared once as `HIGH_PRIORITY` in
`pes/engine/constraint_engine.py` so the three gates cannot drift apart.

Ordinary work is untouched. `pes verify CARD-ID` on a normal card behaves
exactly as it did before.

## The rule

| Situation | Outcome |
| --- | --- |
| Low-stakes card | verifies as before, nothing required |
| High-stakes, no verifier named | **refused** |
| High-stakes, verifier is not the owner | verifies, verifier recorded |
| High-stakes, verifier is the owner, no reason | **refused** |
| High-stakes, verifier is the owner, reason given | verifies, waiver recorded |

```powershell
pes verify BIG --verified-by reviewer
pes verify BIG --verified-by user --self-verify-reason "solo operator, no reviewer available"
```

## Who may certify

Naming a verifier was not the same as naming somebody allowed to verify. The
gate took whatever string `--verified-by` carried, so the name of the person
registered to do the work passed as readily as a reviewer's.

PES has a fifth role, `verifier`, and the gate reads the registry:

| Role | Assigned work | Certifies work |
| --- | --- | --- |
| `worker` | yes | **no** |
| `verifier` | **no** | yes |
| `operator` | no | yes |
| `model-author` | no | no |
| `admin` | yes | yes |

`WORK_ROLES` and `VERIFY_ROLES` sit beside `HIGH_PRIORITY` in
`pes/engine/constraint_engine.py`, and the rule reads straight off them: the
hands do not check the hands. `admin` is in both sets, which is the honest
answer for a one-person system — an admin may certify, and when the work is
their own they still owe a recorded reason.

Three things the role check deliberately does not do.

**A name PES has never seen still passes.** Path A takes the verifier off the
command line and has no identity system of its own, and a database written
before Path C existed has no registry to read. Refusing unknown names would
mean every high-stakes card in such a database suddenly cannot be verified at
all. So an unknown name behaves exactly as it did before roles existed, and
*registering* somebody is what makes the claim checkable — which also means
that registering a person as a `worker` is how you forbid them from signing off.

**It does not replace the self-verify waiver.** Holding the role does not make
you independent of yourself: a registered `verifier` certifying their own
high-stakes card still has to say why. It does not work the other way either. A
recorded reason excuses verifying your own work, not verifying when your role
does not certify at all.

**It does not engage on ordinary work.** Stakes are read first, so a `worker`
may still be named on a low-priority, low-risk card.

Taking somebody off the register also means something now: a deactivated user is
refused whatever role they hold.

```powershell
pes path-c user reviewer-1 --role verifier
pes verify BIG --verified-by reviewer-1
```

`pes_users` is one table shared by every path, so a role registered through
Path C's CLI governs a Path A verification, a Temporal activity and a Camunda
projection alike. SQLite cannot alter a `CHECK` constraint, so `_migrate`
rebuilds the table to admit the new role, carrying every registered user across
as they stand. No role is reassigned, and nobody gains the right to certify by
migration alone.

## Why self-verification is permitted at all

PES is run by one person. A rule of the form "another human must sign off"
would simply stop that person verifying their own important work, and a control
that cannot be satisfied gets switched off.

So the control is not prevention, it is a recorded exception. Self-verification
is allowed, but it has to be deliberate and it has to say why. The reason is
stored in `proof_index.self_verify_reason` next to the proof itself, and
`pes proof list` prints it:

```
CLEAN:  done       | /p             | verified 2026-12-12T07:07:33 by reviewer
BIG:    shipped it | /proof/ship.txt | verified 2026-12-12T07:07:19 by user | SELF-VERIFIED: solo operator, no reviewer available
```

A week of signing off on your own high-risk work is now visible after the fact
instead of indistinguishable from independent review. That is the whole point:
a waiver that is recorded but never shown is not a control.

## Storage

`proof_index` gains two nullable columns, `verified_by` and
`self_verify_reason`, created for new databases and added to existing ones by
the additive `_migrate` in `pes/database.py`. No existing row changes and no
proof is lost.

## Which paths enforce it

| Path | Can reach Verified | Gate applies | Evidence |
| --- | --- | --- | --- |
| A (CLI) | yes, through `move_card` | **enforced** | `pes/commands/verify.py:44` |
| E (HTTP) | yes, through `move_card` | **enforced** | `pes/path_e/core.py:174` forwards move facts, so an API client may send `verified_by` in the move body |
| D (OR-Tools) | **no** | not applicable | `pes/path_d/service.py:349` and `:359` are its only state writes, and they set `Scheduled` and `Ready` |
| B (Temporal) | yes, its own state machine | **enforced** | `pes/temporal/activities.py` `store_proof` calls the gate before the workflow sets `Verified` |
| C (Camunda) | yes, its own projection | **enforced** | `pes/camunda/services.py` `project_state` calls the gate on the move to `Verified` |

Path A and Path E share one door, `move_card`, and the gate sits behind it.
Path D never writes `Verified` at all, so the rule is not bypassed there, it
simply has nothing to act on.

Paths B and C reach `Verified` through their own state machines, so each had to
be taught the rule — but not a copy of it. Both import
`guard_separation_of_duties` from `pes/engine/constraint_engine.py`, so the
threshold and the rule are still declared once and all three paths move
together.

### Where each path enforces it, and why there

The gate goes on the write that makes a card `Verified`, not on whatever
decision preceded it, because that write is the thing no process can route
around.

- **Path C** enforces in `project_state`, the Camunda job that applies the
  move. `_idempotent` wraps it in `BEGIN IMMEDIATE` and rolls back on any
  exception, so a refused verification leaves the card `Completed` and writes
  no proof row. A card projected straight to `Verified` with no prior row is
  gated too, from the payload's own `owner`, `priority` and `risk_level`.
- **Path C's decision service** `completion_gate` answers the same question
  without raising, for a process that wants a reason before it tries. It calls
  the same gate and converts the refusal to a `completion_reason`. It stays
  pure: the caller supplies `card_id`, `owner`, `priority` and `risk_level`,
  and a caller that supplies only the four completion facts gets exactly its
  old answer.
- **Path B** enforces in the `store_proof` activity, not in the workflow. The
  gate reads PES's own threshold from `pes.engine`, which does not belong
  inside a Temporal workflow sandbox. The workflow puts `verified_by` and
  `self_verify_reason` on the durable state and awaits `store_proof` *before*
  setting `Verified`, so a refusal leaves the card `Completed`. The refusal is
  raised `non_retryable`, because no amount of retrying supplies a verifier.
- **Path B's projection** `project_event` replays an event the workflow already
  gated, so it does not apply the rule again. It carries the two fields through,
  which is what stops `pes temporal rebuild` from losing who certified the work.

`CommitmentState` gains `verified_by` and `self_verify_reason` as nullable
fields with defaults, so existing durable workflow histories deserialize
unchanged.

## A related risk this exposed, since fixed

The weekly schedule limit was enforced in six independent places and they did
not agree on arithmetic: the Path A/B/C guards divided minutes by 60 and
compared floats, the CP-SAT solver rounded hours to minutes, and the PES V2
bridge floored them. Round and floor differ by a minute whenever the limit is
not whole minutes, and Path D plans in 15-minute units, so a limit of 11.245h
let the solver plan 675 minutes against a cap the bridge exported as 674 — and
PES V2 would reject a plan PES itself had accepted.

`pes/engine/time_engine.py` now holds `schedule_limit_minutes`, the one
conversion, and it floors: flooring can only tighten the limit, so every guard
refuses at the same minute. See `tests/test_schedule_limit.py`.

`tests/test_verifier_role.py` — 27 tests covering the role vocabulary, that
work and certification separate cleanly with `admin` the only overlap, that the
`CHECK` constraint and `PES_ROLES` cannot drift apart, that every declared role
registers and an undeclared one is refused, that a verifier is never handed a
work task, that each certifying role passes and each non-certifying role is
refused with a message naming the roles that do certify, that a deactivated user
is refused, that a reason does not buy a worker the right to certify and the
role does not excuse self-verification, that an unknown name and a database
with no registry at all both behave as they did before, that Paths B and C
refuse the same worker through their own routes, and that an existing registry
survives the rebuild with every role and timestamp intact.

## Tests

`tests/test_separation_of_duties_paths_b_c.py` — 19 tests covering Paths B and
C: every refusal and every pass on each path, that a refused move writes no
proof row and leaves the card `Completed`, that a Camunda card projected
straight to `Verified` is gated from its payload, that replaying a projection
stays idempotent rather than starting to refuse, that the decision service
reports the same refusal without raising and still answers callers that supply
only the four completion facts, that a Temporal rebuild keeps the verifier, and
that none of the three paths restates the threshold. The Temporal activities are
called directly, since they are plain functions under `@activity.defn`, so the
enforcement point is tested without a Temporal server; the workflow branch that
forwards the two fields is checked by reading its statements, because the
workflow itself needs one.

`tests/test_separation_of_duties.py` — 28 tests covering the threshold at its
boundary, that low-stakes work is unaffected, every refusal, blank-string
attempts at both the verifier and the reason, whitespace around the owner
match, that a refused verification writes no proof row, re-verification after
rework, the migration on an existing database, the ledger display, and the rule
holding over a live Path E HTTP server.
