# PES V2 — Verified local foundation
## Release boundary
This release preserves a usable local foundation. The original PES V2 architecture remains authoritative. The initial atomic requirement register is a traceability aid; it is not a complete clause-level decomposition of that architecture.
## Acceptance gates
- Run all regression tests from the release directory.
- Run the independent, empty-database acceptance experiment.
- Check SQLite integrity, foreign keys and component index.
- Reconcile every initial atomic requirement to actual scoped test evidence.
- Record remaining breadth limitations without changing the original specification.
## Stop condition
The local release gate passes only if the above checks pass. This does not pass full original-spec certification. See RELEASE_ACCEPTANCE.json and requirement_audit.json. Preserve the open scope, not a new feature backlog. Do not label untested behavior verified.
## Scope
The runtime supports a single local operator, typed inputs and capability contracts, explicit approval, dependency-based ordered dispatch, proof-gated state changes, reviewable recovery and JSON receipts. A source grant and verification contract permit restricted capability registration from ingested code. No source module runs during ingestion.
The acceptance experiment starts with a pinned Python ZIP, verifies a pure integer expression, registers it after explicit approval, selects the typed goal, executes a ticket, verifies the result, recovers from a failed input and checks receipts after reopening SQLite.
## Limits
No arbitrary Python execution or unrestricted natural-language planning. The supplied structured-intent interface preserves fields and splits explicit items; it does not independently parse every raw request. Versioned prompt control runs in intake and supports ticket-associated invocation; there is no complete library of stage-specific prompts. Rule checks are supplied by the caller or bounded intake checks. Exclusive routing evaluates an approved explicit boolean before dispatch; it is not a general BPMN execution engine. Unknown typed bindings stop; general dependency discovery is not implemented. Proof is contract-specific, not exhaustive mathematical correctness. Operator labels are local assertions, not authenticated identity. The local workspace has no production-grade multi-user security certification. Termux and live device browser interaction are not verified.
