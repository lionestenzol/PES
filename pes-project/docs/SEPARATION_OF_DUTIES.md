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

| Path | Enforced | Why |
| --- | --- | --- |
| A (CLI) | yes | `pes verify` calls `move_card` |
| D (OR-Tools) | yes | imports go through `move_card` |
| E (HTTP) | yes | `path_e/core.py` forwards move facts to `move_card`, so an API client may send `verified_by` in the move body |
| B (Temporal) | **no** | `temporal/workflow.py` keeps its own transition table and sets `Verified` directly |
| C (Camunda) | **no** | `camunda/services.py` projects state itself and imports only `guard_ready` |

Paths B and C each run their own state machine, so the gate does not reach
them. Proof rows they write leave `verified_by` NULL, which reads as "verifier
unknown" rather than as independent review. Closing those two would mean
teaching each of those state machines the same rule, and is not done here.

## Tests

`tests/test_separation_of_duties.py` — 28 tests covering the threshold at its
boundary, that low-stakes work is unaffected, every refusal, blank-string
attempts at both the verifier and the reason, whitespace around the owner
match, that a refused verification writes no proof row, re-verification after
rework, the migration on an existing database, the ledger display, and the rule
holding over a live Path E HTTP server.
