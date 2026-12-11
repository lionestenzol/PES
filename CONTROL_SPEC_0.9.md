# Runtime 0.9 — Integrated control plane

## Scope and contract
Preserve 0.8 architecture, handlers, approvals, proof, receipts and migrations. Add a standard-library POSIX control interface over existing intake, recovery and development execution paths, with commands for resource grants, experience retrieval and coverage inspection. No new computational capabilities are required.

## Durable lifecycle
`queued → running → finished | uncertain`. Jobs have unique kind/target and expected run ID; the exact approved review hash is pinned on enqueue. Append-only control events record state changes. `finished` indicates a verified terminal receipt was stored, not necessarily a successful run or accepted development proposal. `blocked` is reserved and not emitted by this release. `uncertain` requires operator investigation, not automatic retry. No deletion/requeue API is provided.

The queue claim is committed before dispatch. The existing engine retains its transactional run execution and idempotent run IDs. The worker commits the result hash and terminal queue state after dispatch. A single cooperating worker obtains a nonblocking POSIX advisory file lock. On restart it reconciles running jobs: if a terminal receipt exists, verifies receipt hash and identity, checks its approval binding and kind-specific provenance, repairs a missing intake link if applicable, then marks finished; otherwise marks uncertain. No handler runs during reconciliation. This handles the commit/queue-finalization gap conservatively. It does not provide per-ticket checkpointing, exactly-once external actions, or rollback of external side effects. An OS-level process termination test demonstrates durable claim recovery; additional tests simulate the committed-receipt gap.

## Trust boundaries
Local trusted operator and local database; approval actor names are not authenticated. All control workers must share the same canonical database path and lock file (no alias paths, hardlinks, lock-file removal or network filesystem assumptions). Legacy execution interfaces do not acquire this lock; use them only offline or separately. SQLite writer serialization remains but approval and execution can span separate transactions; this is not a full concurrent security boundary. Database administrators can modify state; receipt hashes are integrity checks, not signed attestations. Read-only file and HTTP adapters retain earlier limits. No automatic external replay, self-source edits, general BPMN engine, distributed scheduling, or arbitrary natural-language execution.

## Evidence
`examples/control_demo.json` contains original engine receipts, queue checkpoints and plan review evidence for six terminal jobs, plus an interrupted claim and system coverage inspection. The demo includes an actual file read, historical pattern reuse with new data, an intentionally failed run, approved linked recovery, and fixture-verified development. Queue envelopes are retrieved from durable state and are not new immutable signed exports. Source values in original receipts remain subject to existing retention rules. `audit` checks database integrity, foreign keys, storage mapping existence and reports component coverage; mapping is not proof of full functionality.

## Migration
009 adds control_jobs and control_events, append-only event guards and storage mappings. It does not rewrite previous operational data. Rebuild from original seed using build_control.py. Python standard library with fcntl (POSIX only). Test coverage is bounded to supplied fixtures and fault scenarios.
