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
| B (Temporal) | yes, its own state machine | **not enforced** | `pes/temporal/workflow.py:251` sets `Verified` directly; `:276` is its own `_ready_guard` |
| C (Camunda) | yes, its own projection | **not enforced** | `pes/camunda/services.py:355` writes state through a dynamic UPDATE; it imports only `guard_ready` (`:12`) |

Only `pes/commands/*` and `pes/path_e/core.py` call `move_card`, which is the
door the gate sits behind. Path D never writes `Verified` at all, so the rule
is not bypassed there, it simply has nothing to act on.

Paths B and C do reach `Verified` through their own state machines, so the gate
does not see them. Proof rows they write leave `verified_by` NULL, which reads
as "verifier unknown" rather than as independent review. Closing those two
would mean teaching each of those state machines the same rule, and is not done
here.

## A related risk this exposed

The weekly schedule limit is enforced in three independent places, one per
path family: `pes/engine/constraint_engine.py:47`, `pes/camunda/services.py:260`
and `pes/path_d/service.py:199`/`:305`. They do not agree on arithmetic -- the
first compares float hours, the others compare integer minutes -- so a limit
that is not a whole number of minutes can be read differently depending on
which path is asked. That is the same class of drift as the high-stakes
threshold being written out three times, and it is not addressed here.

## Tests

`tests/test_separation_of_duties.py` — 28 tests covering the threshold at its
boundary, that low-stakes work is unaffected, every refusal, blank-string
attempts at both the verifier and the reason, whitespace around the owner
match, that a refused verification writes no proof row, re-verification after
rework, the migration on an existing database, the ledger display, and the rule
holding over a live Path E HTTP server.
