# PES V2 Runtime 0.9 — Integrated control plane
Python 3 with SQLite JSON support on POSIX (Linux, macOS, Termux). Standard library only. Extract the release and enter PES_V2_Runtime.

## Run the integrated demo
```sh
python demo_control.py --db integration-demo.db --out integration-receipt.json
```
Uses a fresh working database, synthetic inputs, programmatic approvals and a real interrupted worker process. No network or keys needed.

## Unified command line
```sh
python control.py --db work.db init
python control.py --db work.db start example "Please count the words"
python control.py --db work.db attach example examples/control_input.json
python control.py --db work.db assess example
```
Inspect the returned plan and exact hash. Then substitute the actual review ID and hash:
```sh
python control.py --db work.db approve REVIEW_ID PLAN_SHA256
python control.py --db work.db enqueue intake REVIEW_ID
python control.py --db work.db work
python control.py --db work.db show JOB_ID
```
`work` reconciles interrupted claims and executes at most one queued job. Run again to drain the next job. A finished job means a terminal receipt exists; its run may have failed. An uncertain job is never automatically replayed. Investigate before creating a new reviewed request. Do not delete or replace the worker lock file while a worker is running.

Other commands: `history SESSION`, `audit`, `refresh`, `stats`, `grant KIND GRANT_ID LOCATOR ACTOR`, `revoke GRANT_ID REVISION REASON`, `diagnose RUN_ID`, `recover RUN_ID [--corrected-file PATH]`, `approve-recovery CASE SHA ACTOR`, `enqueue recovery CASE`, `self-audit`, `develop AUDIT OPERATION`, `approve-development PROPOSAL SHA ACTOR`, `enqueue development PROPOSAL`. For file/HTTP resources attach the typed grant returned by `grant` under a source name. Use `--help` on each command. Legacy CLIs remain available; do not use their dispatch paths concurrently with the control worker.

## Migrate or rebuild
Back up a working database before migration. Do not edit distributed pes.db.
```sh
python control.py --db work.db migrate
python build_control.py fresh.db
```
Run `python test_control.py` for integration checks; earlier tests and guides remain available. Read CONTROL_SPEC_0.9.md for scope and limitations.
