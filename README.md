# PES V2 — Canonical Database Specification
**Draft 0.1 · Architecture baseline: original PES V2, sections 1–30**

## Normative direction
PES transforms human intent into structured, executable, auditable work. The database is the canonical store for definitions and operational state; JSON is the interchange and receipt format. AI proposes interpretation and plans; an execution runtime validates and performs bounded operations. A successful execution is not completion until required proof is accepted. The original architecture remains authoritative; the physical schema and candidate mechanism assignments in this draft are proposals, not approved production contracts.

## Package
- `pes.db`: clean SQLite database seeded with architectural definitions, not personal or demo operational data.
- `schema.sql`: executable DDL, constraints, views and initial guardrails.
- `build.py`: reproducible architecture seed and database builder (Python standard library).
- `specification.md`: detailed component contracts, mappings and field dictionary.
- `test_schema.py`: reproducible, isolated in-memory demonstration and schema checks.
- `example_receipt.json`: actual output of the demonstration harness, not a production export.
- `test_results.json`: observed schema test results.

## Canonical ownership and boundaries
| Data | Authoritative owner |
|---|---|
| Architecture | Versioned component registry, sources, links, rules and prompt index |
| Intake | Original messages, parsed intents, item assertions, comparisons and gate evidence |
| Knowledge and resources | Facts with provenance, resource registry and captured run context |
| Planning | Versioned plans, work items with hierarchy, discovered prerequisites and explicit dependencies |
| Process | Explicit process nodes, directed flows and branch conditions |
| Execution | Tickets, operation definitions, executor registry, assignments and attempts |
| Verification | Evidence, requirements and proof checks |
| History | Events, transitions, updates, failures and resolutions |
| Outputs | Artifacts, export records and referenced JSON snapshots |

List and tree are separate projections of work items, not duplicated editable task stores. Dependency discovery is distinct from work and ticket dependency edges. A broader graph combines typed canonical relations, but the initial knowledge/resource graph views filter by object type and need richer graph membership semantics to support arbitrary entity relationships. Process flows contain additional routing semantics that cannot be inferred solely from hierarchy. The BPMN representation is a proposed subset, not a standards-compliant execution engine. Component relationships and storage mappings are separate from operational relationships.

## Database conventions
- Text IDs are stable; graph-addressable operational objects share an object ID with their typed table row. The registry is not a replacement for typed tables. Runtime must enforce subtype and run consistency until all constraints are hardened.
- SQLite foreign keys must be enabled on **every** connection. Use bound SQL parameters and a controlled write interface, not model-generated unrestricted SQL.
- JSON fields are structured payloads, not the primary representation of identity, dependency, state or relational joins. `json_valid` verifies syntax only, not semantic schemas.
- NULL is unknown or inapplicable where allowed. Facts distinguish asserted, verified, inferred and disputed. Resource availability is not authorization. Credentials are references, never raw tokens.
- `current_state` is a current projection; accepted transitions and events are historical records. The runtime must write them in one transaction. The included test harness demonstrates this pattern, but SQL does not yet automatically require an event on every write.
- Work dependency edges point from predecessor to successor. Directed prerequisite and hierarchy cycles are rejected in the covered cases; recovery loops in process flow are separate and need bounded retry policy.
- Version identifiers pin the architecture; plans carry revisions. Approved records must eventually be frozen or versioned through a controlled API. The draft does not enforce all version-consistency or immutability rules in SQL.
- Timestamps use SQLite UTC defaults. Event IDs order recorded events. A receipt should contain an event high-water mark and stable references/hashes, and should exclude raw secrets.

## State and execution contract
1. Store raw input before parsing; persist required missing information instead of inventing it.
2. Intake gate records pass/fail/unknown and required item resolution. Definitive resource authorization and feasibility are checked again before dispatch.
3. Persist knowledge and resource context; discover prerequisites, construct a plan revision, work hierarchy, dependency edges and process flows.
4. Generate a ticket contract with operation, inputs, destination, expected output, idempotency key and proof requirements. Resolve executor capability and permissions before dispatch.
5. Evaluate dependency eligibility. Eligibility is necessary, not sufficient for dispatch: process gateway, resource authorization, runtime availability and policy must also pass.
6. Route and record each execution attempt. Store outcome, evidence and independent proof checks. A completed ticket requires an accepted required proof for the latest successful attempt in this draft.
7. Commit state changes and audit records transactionally; reevaluate downstream eligibility. Unknown external outcomes require reconciliation before retrying, not blind replay.
8. Preserve failures and link troubleshooting runs/tickets to the affected process. Apply bounded retry and escalation policies. The schema supports links; automatic recovery is not implemented.
9. Export the run only after appropriate final-state checks, using a consistent database snapshot. The demo receipt is a partial example of this shape, not a complete production export.

## Prompt coverage method
A candidate coverage row exists per seeded component. It describes required input, expected output, stop conditions and next step; the corresponding component holds what it must know/do/produce, and links describe connections. Candidate mechanisms (AI, deterministic, hybrid, human, undecided) are proposed classifications. Further decomposition must establish atomic prompt slots, schemas, policy links, approval, prompt versions and invocation tracing. No prompt text has been invented or approved. Deterministic operations do not need an LLM prompt.

## Initial acceptance criteria / remaining work
The clean database must pass integrity and foreign-key checks, map every original numbered section and every component to a valid storage object, and keep operational rows empty. The provided isolated test covers validation, hierarchy/dependency cycles, proof gating, downstream unlock, transition logging and an actual simple arithmetic run. It does not prove the architecture is complete or production safe.

Before production: define typed-object/run/version integrity, immutable revisions, robust source/provenance and snapshot semantics, full process gateway execution and work-to-ticket consistency, authority and credential management, permission-safe operation registry, atomic scheduling/leases, retry/idempotency/reconciliation, validator trust and evidence immutability, resource-specific gates and state updates, nested troubleshooting, full export and tamper-evident external retention. SQLite triggers alone are not an immutable audit system; privileged access can alter a database. Multi-user deployment and concurrency requirements are not established. No existing repositories or personal database were inspected; legacy coverage remains unverified.

## Build and inspect
From this directory with Python 3 and SQLite JSON functions available:

```sh
python build.py new_pes.db
python test_schema.py
```

`build.py` refuses to overwrite an existing database. The test script uses an in-memory database and regenerates the two demo JSON files. The supplied `pes.db` remains clean.

```sql
SELECT code,name,origin,storage_count,prompt_candidate_count,verified_implementations
FROM v_component_coverage ORDER BY code;
SELECT c.code,c.name,s.storage_name FROM components c JOIN storage_map s USING(component_id);
SELECT * FROM v_eligible_tickets;
```

The next design milestone is approving the component contracts and physical schema before integrating an executor or importing historical code. The database, not this prose, is intended to be the editable canonical architecture registry once governance is implemented.
