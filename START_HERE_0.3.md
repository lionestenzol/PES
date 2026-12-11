# PES V2 Runtime 0.3 — Capability-driven execution

This is an additive development of the supplied PES V2 Runtime 0.2, not a replacement architecture. The original 30-section specification and all 69 architecture component records remain. The old CLI and tests are retained. The new entry point is `pes_next.py`.

## Quick start (Python 3, standard library only)
Unzip the package and open the `PES_V2_Runtime` folder. No API keys or network requests are needed. Python needs SQLite JSON function support.

```sh
python pes_next.py --db working.db init
python demo_runtime.py --db working.db
```

The demo runs four distinct capability-composed workflows using the **same** engine. The data is synthetic. `demo_runtime.py` will not overwrite an existing database; if it already exists, it uses it, and replaying the same demo IDs will read the original receipts.

## Use your own data

```sh
python pes_next.py --db working.db catalog
python pes_next.py --db working.db plan --intent "Prepare an expense report" --csv demo.csv --goal expense.report/v1 > my_plan.json
python pes_next.py --db working.db run --id my-report --plan my_plan.json > my_receipt.json
python pes_next.py --db working.db show --id my-report
```

The planner selects registered operations using **explicit semantic input and goal types**. It does not understand arbitrary natural language by itself. Review the plan before authorizing `run`; the free-text intent is recorded but not independently semantically verified. For a different domain, submit typed inputs:

```sh
python pes_next.py --db working.db plan --intent "Count token frequencies" --inputs examples/text_inputs.json --goal text.frequency/v1 > text_plan.json
python pes_next.py --db working.db run --id text1 --plan text_plan.json
```

To map an existing local Python repository without executing it:

```sh
python index_code.py /path/to/repository --db working.db > code_inventory.json
```

The mapper records candidates only. It scans up to 1,000 Python files, each up to 256 KiB, skips hidden/environment/build directories and symlinks, and records parse failures. Imports and calls are syntactic hints, not proven call-graph edges or resolved dependencies. It does not index other languages. Do not share generated inventories or receipts containing private data without reviewing them.

## Upgrade an existing 0.2 working database
Back up the database first (including SQLite WAL data via a proper SQLite backup if applicable). Keep the old package and working copy. On a separate copy:

```sh
python pes_next.py --db old-working-copy.db migrate
python pes_next.py --db old-working-copy.db catalog
```

Migrations add tables and registry records; they do not delete original tables or runs. A conflicting capability identity or changed implementation fingerprint is rejected rather than silently overwritten. The migration regression test proves preservation of one existing 0.2 run and receipt. No other user database has been migrated or tested.

## Files
- `ORIGINAL_SPEC.md`: original PES V2 definition, unchanged.
- `README.md`, `specification.md`, `schema.sql`, `build.py`: original foundation, retained as historical baseline. Runtime changes are in the additive migrations and `RUNTIME_SPEC_0.3.md`.
- `pes.db`: clean architecture and installed capability registry. No user data, operational runs or code scan records.
- `pes.py`: compatible 0.2 runtime, with a receipt-extension hook and a connection cleanup fix.
- `pes_next.py`: generic plan validation, bounded typed capability discovery, database-backed work/ticket materialization, sequential DAG scheduler and extended receipts.
- `capabilities.py`: explicitly approved local implementations, input/output contracts, proof validators, version fingerprints and installation fixtures.
- `index_code.py`: static Python symbol discovery and SQLite inventory.
- `migrations/`: additive database structures.
- `PLANNER_CONTRACT.md`: structured handoff for human or LLM plan proposals; not a live LLM integration.
- `test_schema.py`, `test_runtime.py`, `test_capability_runtime.py`: regression and new tests.
- `examples/`: actual executed plan and receipt pairs, failure receipt and code map.
- `COVERAGE_0.3.md`: scope/limitations by PES component; not a production certification.

Rebuild a fresh canonical DB from source: `python build_runtime.py new-pes.db`. Run the three test programs separately. The schema tests regenerate their own example JSON, and runtime tests use temporary copies. `run` exit codes: 0 completed, 2 failed with a persisted receipt, 1 command or infrastructure error. `show` retrieves an existing receipt and validates its stored hash.

## Important limits
This is a functioning local capability-driven core, not complete general-purpose PES. It has no live LLM intake, no external API or credential integrations, no side-effecting operations, no full BPMN gateway interpreter, no automatic troubleshooting re-entry, no guaranteed crash-durable per-attempt logging, and no production sandbox. Plans are bounded and executed serially in a SQLite transaction. A hard process kill, disk failure or receipt serialization/commit failure can roll back the run. Hash checks detect ordinary changes to receipt content, not an adversary who can rewrite the database and hashes. Use only trusted installed code, never dynamically execute scanned repositories. See the runtime specification for limitations and next acceptance gates.
