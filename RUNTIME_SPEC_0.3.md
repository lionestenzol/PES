# PES V2 Runtime 0.3 — Additive implementation specification

## Baseline and decisions
- Original PES V2 is authoritative; no change to the intent → validation → knowledge/resources → list → tree → dependencies → graph → process → tickets → execution → proof/logs → state → JSON shape.
- Original schema and architecture seed retained. The runtime is extended through migrations 002 and 003. The database is the authoritative operation registry and work record, while local trusted code is the authority for executable handler availability. A capability must satisfy both before execution.
- `pes_next.py` accepts explicit structured plan proposals; a bounded forward type search can also construct them from a typed source and typed goal. Neither mechanism claims to parse arbitrary human intent. This boundary is an intentional release decision.
- `operations` is extended by `data_types`, `capability_contracts`, `capability_ports`, with approved executable handler, version, source fingerprint, required proof and local fixtures. Verification here means the included fixture passed, not formal proof of all inputs. Source fingerprint covers the installed capability and legacy helper modules, not a cryptographic supply-chain signature.
- `plan_proposals` stores the original plan and fingerprint; `run_outputs` maps named outputs to tickets. The original tables retain operational identity and relationships. `code_scans`, `code_symbols`, `code_scan_errors` store unapproved static discovery metadata. Database storage mappings are updated for relevant existing components; no new mandatory architectural compartment is asserted.

## Runtime protocol
1. Install capabilities and run local fixtures before accepting runs. Reject conflicting existing IDs and contract fingerprints.
2. Retrieve the approved catalog from the DB and validate it against installed code. The typed discovery routine searches feasible port combinations, not natural-language meaning or an optimal solution. The user may instead submit any valid bounded plan referencing approved operations.
3. Persist original intent and proposed plan. Validate required structure, inputs, operations, binding compatibility, reachability and dependency acyclicity. Reject and retain invalid plans before creating tickets.
4. Record supplied inputs as checksummed artifacts, resource records, facts, context and prerequisites; build a plan, hierarchy, dependency edges and a process DAG projection. The runtime uses `work_items` as the canonical list/tree source and typed object links for broader relations. Work and ticket dependencies are generated together from the binding graph.
5. Generate each ticket from the approved contract. A ticket carries the handler version fingerprint, typed output schema, proof requirement and declared artifact/predecessor references. `run_outputs` names final results.
6. Schedule one eligible ticket at a time by querying the database. All predecessor tickets must complete. A join requires all incoming accepted outputs. This is DAG orchestration, not a full BPMN interpreter; graph branches are executed when required, not conditional exclusive gateways.
7. Resolve approved operation and verify bindings, run its local handler, enforce output shape, store result and evidence, apply a separate verifier, accept the result and update state. A rejected proof, bad contract or handler exception records a failure and cancels remaining work. No downstream output from a failed predecessor is published.
8. On unexpected orchestration errors, rollback the local dispatch or planning savepoint and persist an error against the run where possible. Whole-run commit is used for pure local work. Automatic recovery, resume and external side effects are not enabled.
9. Export the receipt with original proposal, intent, requirements, resources, structure, operation versions, attempts, proof, transitions, updates, failures, source artifacts, named outputs and event high-water mark. Store it with SHA-256 in SQLite. This is a richer snapshot, not an immutable external audit ledger. The receipt/export objects themselves are not recursively included. Input payloads and receipts may contain private source data.

## Compatibility and build
Original 0.2 `pes.py run` is still available; it retains the old one-workflow path. New development should use `pes_next.py`. `build_runtime.py` reproduces a seeded database using original DDL/seed plus current migrations and fixture registration. The included clean `pes.db` is an installation template: use `init` to copy it. A working DB can be upgraded using `migrate` after backup. Original specification and schema are preserved as baseline documentation, not rewritten to pretend new features were original requirements.

## Acceptance evidence
See the test outputs and examples. Four distinct plans were generated from a persistent nine-operation registry, executed by the same engine, and verified with separate validators. The expense-report plan has a dependency fork/join. The text plan proves a different data domain. The code mapper was tested on source containing a top-level exception, which was not executed. The original 24 checks remain part of regression testing.

## Remaining architectural gaps
- Human intent interpretation and clarification, general goal matching and approved LLM prompt/response contracts integrated with live intake.
- Richer knowledge/resource graph semantics, cross-source lineage checks, multiple interchangeable executors, repository operation promotion with sandboxing and stronger verification.
- Conditional BPMN routing, true concurrency, bounded recovery tickets and re-entry, interrupted-process recovery, durable incremental state and external-action reconciliation.
- Access control, multi-user identity, secure secret store, external APIs, comprehensive schema invariants, transaction/outbox policies, approved immutable versioning and tamper-evident retention.
- Full production export coverage, formal verification and performance tests. The runtime is not certified production-ready. No user profile database or legacy repository was imported.
