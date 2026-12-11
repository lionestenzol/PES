# PES V2 Runtime 0.4 — Intelligence and approval

Preserves 0.3, including its CLI, registered capabilities, execution engine, static code mapper, tests, original spec and canonical database. This release adds persistent intake and a constrained planning interface. Python standard library only; offline demo needs no key, network or model.

## Run the demo
Extract, enter the `PES_V2_Runtime` directory, then:

```sh
python demo_intelligence.py --db intake-demo.db
```

Use a fresh filename if you repeat the demo. The program uses synthetic data, demonstrates missing-information detection and programmatically approves the two demo plans. It does not operate on your real files.

## Interactive CLI sequence
```sh
python intelligence.py --db work.db init
python intelligence.py --db work.db start expenses "Prepare an expense report"
python intelligence.py --db work.db assess expenses
python intelligence.py --db work.db attach expenses --csv demo.csv
python intelligence.py --db work.db assess expenses
```
Inspect the returned decision, plan, `review_id` and `plan_sha256`. Replace REVIEW and HASH below with the exact returned values, and approve only if the plan fulfills your intent.
```sh
python intelligence.py --db work.db approve REVIEW HASH
python intelligence.py --db work.db execute REVIEW
python intelligence.py --db work.db history expenses
```
For clarification, use `say expenses "your answer"`, then reassess. If ambiguous or unsupported locally, choose an explicit approved goal and source with `assess expenses --goal expense.net/v1 --source source`. Use `attach --text-file file.txt` or `attach --inputs typed-inputs.json` for other data. Names cannot be overwritten; corrections require a new source name or session. An approval is invalidated by changed human dialogue, sources, catalog or newer review before dispatch. For already linked runs, execute returns the original receipt without new attempts.

## Optional model bridge
Export the metadata-only model request with `context expenses`. You can submit the resulting model JSON decision as `assess expenses --response decision.json`. See `INTELLIGENCE_SPEC_0.4.md` for the response contract. Alternatively, configure a compatible chat-completions HTTP endpoint and model name you control:
```sh
python intelligence.py --db work.db assess expenses --model-url YOUR_ENDPOINT --model YOUR_MODEL --allow-model-disclosure
```
An optional bearer token is read from `PES_MODEL_TOKEN` in your environment; never include a token in the message or source. The model sees human dialogue, source names/types/hashes and capability metadata, not attachment values. Human text may itself contain sensitive data; review exported context before sharing. Use HTTPS or HTTP loopback only. No live provider was tested; adapter request/response behavior was tested with a mocked endpoint. No model is required for local rules or explicit selection. Model proposals are untrusted; the model cannot dispatch operations. Model integration is optional and does not imply access to your ChatGPT subscription or Dots.

## Existing database
Back up your working SQLite database using a proper SQLite backup, then migrate a copy: `python intelligence.py --db old-copy.db migrate`. Existing runs and receipts are preserved. Build a fresh canonical database with `python build_intelligence.py new-pes.db`. The original 0.3 CLI guide is `START_HERE_0.3.md`. Use one writer/process for this draft; don't edit SQLite directly or concurrently dispatch/change approvals. Run `python test_intelligence.py` plus the three previous test suites for verification.
