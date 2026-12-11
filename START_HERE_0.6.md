# PES V2 Runtime 0.6 — Experience

Extract ZIP and enter PES_V2_Runtime. Python 3 with SQLite JSON support; standard library only.

```sh
python demo_experience.py --db experience-demo.db --out experience-receipt.json
```

The demo creates a fresh working database. Four synthetic conversational sessions run through actual approval, execution, verification and historical indexing. The first discovers a plan; the next uses a historical template with new input. A failed input contributes a failure observation. The final session reuses the eligible pattern and verifies a new result. The baseline `pes.db` remains clean. No public network or keys required.

## Use your own existing working database
Back it up before migrating.

```sh
python experience.py --db work.db migrate
python experience.py --db work.db refresh
python experience.py --db work.db stats
```

The normal `intelligence.py ... assess` command now retrieves eligible history before fresh discovery, records the selection strategy and requires approval as before. See START_HERE_0.5.md and START_HERE_0.4.md for prior interfaces. For direct typed plans:

```sh
python experience.py --db work.db plan --intent 'Calculate net expenditure' --inputs inputs.json --goal expense.net/v1
```

This outputs a plan plus its selection rationale. Inspect and save the `plan` object alone before submitting it to `pes_next.py ... run`. See PLANNER_CONTRACT.md. Direct typed execution is operator-controlled; the conversational path adds the explicit approval gate. Never use the supplied clean pes.db as the live working database.

## Rebuild and verify
```sh
python build_experience.py fresh.db
python test_schema.py
python test_runtime.py
python test_capability_runtime.py
python test_intelligence.py
python test_connectivity.py
python test_experience.py
```

Read EXPERIENCE_SPEC_0.6.md for scope, ranking policy and limitations. Historical templates never carry old source values; original operational data remains in the database. Refresh is incremental for successfully indexed runs and reports excluded runs. External read workflows still work but are not reusable experience patterns in this release.
