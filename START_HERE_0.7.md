# PES V2 Runtime 0.7 — Resilience
Extract and enter PES_V2_Runtime. Python 3 with SQLite JSON support; standard library only.

```sh
python demo_resilience.py --db recovery-demo.db --out recovery-receipt.json
```
The demo runs two actual synthetic failures through intake, approval, execution, diagnosis, proposed correction, separate approval, linked child execution and proof. It preserves both original failed receipts. No keys or network required.

## Upgrade and use a working database
Back up your database first. Do not modify the distributed clean `pes.db` directly.

```sh
python resilience.py --db work.db migrate
python resilience.py --db work.db diagnose FAILED_RUN_ID
python resilience.py --db work.db propose FAILED_RUN_ID
```
If values or CSV structure are ambiguous, supply a corrected file:

```sh
python resilience.py --db work.db propose FAILED_RUN_ID --corrected-csv corrected.csv
```
Inspect the returned plan, diagnosis, case_id and review_sha256. Approve the exact reviewed case, then run it:

```sh
python resilience.py --db work.db approve CASE_ID REVIEW_SHA256 --actor operator
python resilience.py --db work.db execute CASE_ID
python experience.py --db work.db refresh
python experience.py --db work.db stats
```
Recovery is an explicitly invoked workflow for pure local CSV input failures, not an automatic general retry. No in-place ticket resume. See RESILIENCE_SPEC_0.7.md and COVERAGE_0.7.md.

## Rebuild and verify
```sh
python build_resilience.py fresh.db
python test_schema.py
python test_runtime.py
python test_capability_runtime.py
python test_intelligence.py
python test_connectivity.py
python test_experience.py
python test_resilience.py
```
Prior commands are documented in START_HERE_0.2.md through START_HERE_0.6.md.
