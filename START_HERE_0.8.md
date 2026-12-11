# PES V2 Runtime 0.8 — Governed recursive development
Extract the release and enter PES_V2_Runtime. Python 3 with SQLite JSON support; standard library only.

```sh
python demo_development.py --db development-demo.db --out development-receipt.json
```
The demo audits the installed PES source, verifies two local capabilities through real execution tickets, registers four implementation references and audits again. It uses synthetic fixtures and programmatic approvals. No keys or network required.

## Existing working database
Back up your database first. Do not modify distributed clean `pes.db` directly.

```sh
python development.py --db work.db migrate
python development.py --db work.db audit
python development.py --db work.db propose AUDIT_ID words.count/v1
```
Review the exact returned plan, fixed expected result, references and review hash. Then:

```sh
python development.py --db work.db approve PROPOSAL_ID REVIEW_SHA256 --actor operator
python development.py --db work.db execute PROPOSAL_ID
python development.py --db work.db audit
```
Use `show PROPOSAL_ID` to inspect the proposal or `execute PROPOSAL_ID` to retrieve its existing receipt. Use a fresh audit if code or registry state has changed. This policy never edits source or installs new capabilities.

## Rebuild and verify
```sh
python build_development.py fresh.db
python test_schema.py
python test_runtime.py
python test_capability_runtime.py
python test_intelligence.py
python test_connectivity.py
python test_experience.py
python test_resilience.py
python test_development.py
```
See DEVELOPMENT_SPEC_0.8.md for trust assumptions, coverage and limitations. Earlier commands remain documented in START_HERE_0.2.md through START_HERE_0.7.md.
