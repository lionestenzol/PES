# PES V2 — Local foundation release
## Purpose
Use PES to turn a supported intention and approved inputs into verified, recorded work. SQLite is authoritative. JSON carries plans, requests, and receipts. The local operator approves exact plans before execution.
## Start
Requirements: Python 3 with SQLite JSON support, POSIX file locking (Linux, macOS, or Termux). No third-party packages or model key are required for local workflows.
Extract this ZIP. Open a terminal in PES_V2_Runtime. Run:
```sh
python pes_release.py --db workspace.db init
python pes_release.py --db workspace.db health
python pes_release.py --db workspace.db serve --port 8081
```
Open http://127.0.0.1:8081 on the same device. Enter the printed token. Stop the server with Ctrl+C. Use a separate working database; do not edit pes.db (the distributed baseline).
## First workflows
1. Open Intake. Create a session with "Count the words". Attach text. Select Interpret and plan. Review, approve, and queue the plan. Open Queue. Process the job. Inspect the receipt.
2. Repeat with "Prepare an expense report" and the demo.csv file contents. The workspace supports explicit output and source selection when wording is ambiguous.
3. Open Capabilities. Select Enable ingestion. Open Resources. Grant a SQLite snapshot or Python ZIP repository using its absolute local path. Copy the returned typed grant to Intake as JSON typed source. Explicitly select sqlite.schema/v1 or python.repository/v1 as the goal. Review, approve, queue, and execute. The source remains read-only.
4. For a repository receipt, open Capabilities and map the completed run. Inspect the candidate. Supply the verification contract with expected cases. Approve registration only after it passes. Example for a function double(x: int) -> int returning x*2:
```json
{"inputs":{"x":{"type":"integer"}},"output":{"type":"integer"},"cases":[{"inputs":{"x":2},"expected":4},{"inputs":{"x":-3},"expected":-6}],"approved_by":"operator","permission":"verification_only"}
```
5. Create a new session. Attach a typed integer using the registered operation's input type from the catalog. Select the operation's exact output type, review, approve and execute. Registration never executes the source module. The supported profile interprets only bounded integer expressions.
6. For a failed supported case, open Recovery. Diagnose the run. Supply corrected input if required. Review, approve and queue recovery. The original receipt remains historical.
7. Open Experience to refresh observed patterns. Open Health to inspect database integrity and component index coverage. Health covers structure; to check that the recorded values are still the values the approved plan produces, run `reconcile` from the CLI.
## Schedule a week from Path D
Path D, in the separate September PES project, solves a week with CP-SAT. This runtime neither solves nor imports it. The contract is two JSON documents, validated here as `schedule.request/v1` and `schedule.plan/v1`. A CP-SAT solve is not reproducible across solver versions, thread counts and time limits, so the search is never re-run: feasibility is re-derived from the plan with an independent overlap scan and independent minute arithmetic, and that re-derivation is the proof. The solver proposes; this ledger proves.

A fixed event claims its resource only if it blocks time. Each event in the request may
carry `blocks_time`; absent, it claims, so a request written before the field existed means
what it always meant. A calendar block marked free — a work block, an evening, a walk — is on
the week to be seen, not to be defended: it reports no conflict and absorbs none, and the
solver may place work across it. Marked free is not a licence, so two real bookings inside a
free block still collide with each other. September reads this from the calendar rather than
deciding for itself: `fixed_events.blocks_time` defaults to 1, `path-d fixed-add --free`
stores 0, and the bridge sends the field only when an event does not block, so a week of
ordinary bookings is the request it always built.

Export the week on the Path D side, with `PES_DB_PATH` naming its database:
```sh
PES_DB_PATH=path/to/pathd.db python -m pes.path_d.pes_v2_bridge 2026-08-03 --out handoff
```
That writes `request.json`, `plan.json` and `export_notes.txt`. The notes record how the weekly schedule limit became integer minutes and which solver version produced the blocks, so a receipt can be traced back to the solve that proposed it. September stores that limit as REAL hours and converts it in one place, flooring: flooring can only tighten the limit, so the solver cannot propose a week whose minutes this runtime would then refuse. A limit that is not a whole number of minutes is reported in the notes as floored.

Then run these request actions in order against a working database. `attach` carries the exported document itself as `value`, not a path, and `assess` must name both sources, because `schedule.check/v1` takes two and no single source can produce the goal:
```json
{"action":"start","session":"wk","text":"Plan my week"}
{"action":"attach","session":"wk","name":"request","type":"schedule.request/v1","value":<contents of request.json>}
{"action":"attach","session":"wk","name":"plan","type":"schedule.plan/v1","value":<contents of plan.json>}
{"action":"assess","session":"wk","goal":"schedule.report/v1","sources":["request","plan"]}
{"action":"approve","kind":"intake","target":"<review_id>","sha":"<plan_sha256>"}
{"action":"enqueue","kind":"intake","target":"<review_id>"}
{"action":"work"}
```
`assess` returns the `review_id` and the `plan_sha256`; `approve` must repeat that hash exactly. The same exported week always yields the same `plan_sha256`, so a repeated export that produces a different hash means the snapshot or the proposal changed. The receipt carries the rendered week, the blocks placed and the scheduled minutes against the limit, with one proof row per step.

Finish with `reconcile`. It recomputes both steps from the approved plan, so a later rewrite of the stored blocks, the rendered week or the receipt is caught even when every digest beside them was re-stamped.

A proposal that breaks a rule produces no output. The run is recorded as `failed` with no proof row, the render step is cancelled, and the recorded failure names every conflict, not the first one: each pair of blocks that claims the same resource at the same time is listed, including a long block that runs past the block after it and collides with the one beyond. A failure longer than the ledger keeps is stored cut and marked `[message truncated]`, so a shortened list never reads as the whole list. The recorded failure names the rule — for a card placed across a fixed event, `Schedule rejected: resource overlap for worker: fixed:MEET and C`. `reconcile` reports such a run as `pass`: it recomputes the rejection, checks it against the one on record, and checks the cancelled step behind it. Correcting the plan changes `plan_sha256`, so a rejected proposal cannot be approved as though it were the corrected one.

## CLI
`python pes_release.py --db workspace.db catalog` lists available operations.
`schedule.check/v1` and `schedule.render/v1` verify and render a proposed week. `schedule.check/v1` takes a `schedule.request/v1` snapshot (integer minutes) and a `schedule.plan/v1` block list, and either returns a `schedule.validated/v1` result or rejects the plan with the reasons it failed: duplicate or unknown cards, wrong durations, work outside the week or working hours, a start before a card's earliest start, an end past a hard limit, a resource double-booked against another block or a fixed event that blocks time, a dependency scheduled out of order or unmet, excluded cards both placed, and the total exceeding the schedule limit. Its verifier re-derives the overlaps and the arithmetic independently. Neither operation solves anything; the solver runs outside PES and its proposal is what gets proved. Both take two sources, so intake needs them named explicitly: `{"action":"assess","session":"...","goal":"schedule.report/v1","sources":["request","plan"]}`.

`python pes_release.py --db workspace.db reconcile` recomputes every run that carries an approved plan and compares the result against what is stored.

The approved plan is the anchor. `intake_plan_reviews` is append-only and holds the plan with its inputs inline, the append-only `intake_received` event holds that plan's digest, and `intake_approvals` binds the same digest, so the inputs of a recorded run cannot be rewritten. Local capabilities are pure and pinned by `implementation_sha256`, so every value downstream of the plan can be recomputed. `artifacts`, `attempts` and `evidence` carry no append-only trigger, and each artifact's digest sits in the same row as its content; this command is what establishes that their contents still agree with the plan, including when a rewrite re-stamped the digest beside it.

A recovery run carries its own anchor. `recovery_cases` is append-only and holds the corrected plan together with the digest of the whole reviewed case, the append-only `recovery_reentry` event carries that digest, and `recovery_approvals` binds it; the command recomputes the digest from the stored case the same way the engine does before it will re-enter a failed run. A case that was proposed and never executed names a child run that does not exist, so it anchors nothing and is not reported as a run. An operation registered from a verified candidate is recomputed through the registry that pinned it, not from the built-in catalog, so runs that used one are checked as well.

It exits 2 and reports `fail` when a stored attempt, evidence payload, output artifact or receipt disagrees with the recomputed value. It exits 0 otherwise. It writes nothing and invokes no connector.

A rejected proposal is a recorded outcome, not a disagreement. Where a handler refused the plan, the recorded rejection is checked against the one recomputation produces and listed under `rejected_as_recorded`, and the steps the run cancelled behind it are checked for being cancelled. So a stored attempt that records success for work the plan cannot produce is a failure, as is one that records a rejection the plan does not produce, and so is a receipt carrying output for a proposal the plan rejects.

Three conditions report `incomplete` rather than `pass`, because the run cannot be checked rather than being wrong. A step whose operation is not a pure local capability is listed under `not_rederivable`; a connector-backed step, such as the ingestion that reads a granted source, is always in this group, because recomputing it would mean reading that source again. A registered operation goes in the same group once its registry row is gone or the source it was verified against is no longer readable at the absolute locator its grant pinned. A step whose handler code no longer matches the fingerprint its ticket pinned is listed under `handler_code_changed`: `tickets` is append-only, so that fingerprint cannot be rewritten, and a mismatch means the module moved. Note the cost of that — once `capabilities.py` or `pes.py` changes, runs recorded before the change can no longer be recomputed, so tampering in them is no longer detectable; reconcile a working database before changing either module. Runs driven straight through the engine persist no plan, so nothing can be recomputed for them at all; they are listed under `unanchored_runs` and are not counted as passing.

`python pes_release.py --db workspace.db request request.json` takes the same allowlisted JSON action objects as the workspace. Example: {"action":"overview"}. See workspace.py and test_release_workflows.py for complete executable examples. Do not use the CLI concurrently with the browser worker.
## Verify and preserve
Run `sha256sum -c SHA256SUMS.txt` to confirm the distribution is the one that was released; the manifest covers every shipped file except itself. Run `python -m unittest discover -v` to test the installation. Capability fingerprints pin the bytes of `capabilities.py` and `pes.py`, so changing either module requires rebuilding the distributed baseline with `python build_baseline.py new-baseline.db`; otherwise initializing a working database fails with 'Installed code/registry mismatch'. Build to a new path and compare before replacing `pes.db`. Run `python pes_release.py --db workspace.db reconcile` on a working database to confirm its recorded runs still reconcile with their approved plans. Run `python foundation_acceptance.py new-experiment-directory` to reproduce ingestion, execution, proof, recovery and restart from scratch. Use a new directory. It drives every run through intake, exact approval and the queue, so each one carries an append-only plan and the script ends by reconciling its own output; it writes that result to `reconcile.json` and asserts no run is unanchored. Three of the four runs recompute exactly. The ingestion run reads the repository through a connector, so it reports as not re-derivable, which is the expected result and not a defect. The stored copy in `release-acceptance-demo/` is the output of an earlier run on another machine: its grant pins an absolute path that no longer exists, so reconciling that copy reports its registered steps as not re-derivable too. Keep the working database, source files and application version together. Stop all workers before copying the working database. Source grants pin absolute locators and content hashes; moving a source requires a new grant and new verification.
## Boundaries
The release is a single-operator local platform, not a universal autonomous agent. General model integration is optional and requires explicit provider setup and disclosure approval (intelligence.py). No arbitrary Python execution, unrestricted natural-language planning, arbitrary SQL, automated external writes, full BPMN semantics, or complete macro/micro prompt implementation. The component index is an initial coverage framework. The runtime executes supported contracts; it stops or requests clarification outside them. Browser HTML/JS is tested through HTTP and syntax checks, not a real-device browser click-through. Termux itself has not been tested. Local operator labels are not authenticated individual identity.

## Acceptance extensions
The CLI request interface also supports:
- `prepare-intents`: supply `batch`, `raw` and `items`. Each item has `goal`, `target`, `parameters`, `constraints` and `sources`. Each constraint is an exact equality on a named, supplied parameter. Each source is a typed value. The action returns separate intake session IDs and explicit gaps. Use a normal review and approval to execute a ready session.
- `review-conditional`: supply `spec` with `intent`, boolean `condition`, `true_plan`, and `false_plan`. Each branch is a valid typed plan for the same intent.
- `execute-conditional`: use the same specification, approved hash and actor. See workspace.py and test_acceptance_gaps.py for the exact contract and tested examples.

Prompt controls persist versioned input/output schemas, rule checks and transition destinations. The intake proposer uses a macro control. Ticket-scoped invocation is a programmatic interface, not a grant of execution authority. The receipt records declared source values as asserted and their computed hashes as verified. The runtime only marks a declared output available after its proof passes.
