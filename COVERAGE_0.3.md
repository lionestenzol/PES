# PES V2 coverage — Runtime 0.3

Scope is implementation evidence, not a percentage estimate of architecture completion. All 69 original component definitions remain, and all 30 original numbered sections remain traceable. The original detailed specification is retained.

| Original stage | Runtime 0.3 coverage | Evidence or remaining limit |
|---|---|---|
| System/prompt architecture | Definition + proposed planner interface | Candidate prompt index retained; no live model invocation |
| Conversational intake | Partial | Submitted intent and proposal recorded; no interactive clarification |
| Intention parsing/sorting | Partial | Explicit typed goal; not a general natural-language parser |
| Has / wants / comparison | Bounded implementation | Typed inputs, output references, comparisons persisted |
| Validation | Implemented for supported contracts | Reject unknown operations, missing/incorrect bindings, malformed input, unused steps |
| Knowledge | Bounded | Facts and source fingerprints, not generalized knowledge retrieval |
| Resources / resource graph | Bounded | Supplied artifacts, installed operations, executor, relationships |
| Capability discovery | Implemented for local typed catalog | Nine approved fixture-tested functions; deterministic forward search |
| Code mapping | Static Python candidate inventory | No automatic executable promotion; no full dynamic call graph |
| Dependency discovery | Bounded | Bindings establish prerequisites; semantic conditions remain explicit human inputs |
| List / tree | Implemented | Canonical work records and original SQL views |
| Dependencies / graph | Implemented for DAG | Dependency checks, typed references, topology and proof-gated joins |
| BPMN | Partial | Stored DAG projection; not BPMN-compliant routing or exclusive gateways |
| Ticket generation | Implemented for typed plans | Generic materializer, no workflow-specific handler sequence |
| Routing | Bounded | One explicit local executor, operation allowlist and revision check |
| Lifecycle / Middle Box | Implemented for pure local handlers | Sequential scheduler, SQLite eligibility, no external side effects |
| Proof | Implemented for registered functions | Explicit per-operation validators, type checks and evidence |
| Logs / state / unlock | Implemented for committed local runs | Traceable events and accepted output; no crash-durable incremental commits |
| Failure / troubleshooting | Partial | Preserved failures and next action; no automatic recovery or nested re-entry |
| Terminal JSON | Implemented, richer but incomplete | Stored checksummed receipt, source artifacts, operation metadata, named outputs, history |
| System-wide links | Partial | Original registry and typed relations; comprehensive invariant/semantic coverage pending |

`test_capability_runtime.py` independently exercises generic execution, alternate inputs, out-of-order proposals, multi-output and joins, failed contracts, unavailable handlers, invalid proof, handler/validator/orchestration exceptions, idempotency, receipt tampering, migration preservation and non-executing static indexing. `test_schema.py` and `test_runtime.py` are the retained original regressions.
