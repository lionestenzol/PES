# PES V2 Runtime 0.5 — Connectivity

Extract the ZIP and enter `PES_V2_Runtime`. Python 3 with SQLite JSON support; standard library only. Use a separate working database. No credentials or public internet required for the demo.

## Run the new demo
```sh
python demo_connectivity.py --db connector-demo.db --out connector-receipt.json
```
Use a new filename for each demo. It creates synthetic data and an actual loopback HTTP server, grants two exact source permissions, builds and programmatically approves plans, and verifies file word frequencies and HTTP word count. It replays the HTTP receipt without a second request and revokes the demo HTTP grant. It does not touch your personal files or contact external services.

## Your own read-only source
```sh
python connectivity.py --db work.db init
python connectivity.py --db work.db grant-file sample /path/to/your/text.txt --approved-by operator > source.json
python intelligence.py --db work.db start words 'Please count the words'
python intelligence.py --db work.db attach words --inputs source.json
python intelligence.py --db work.db assess words
```
Replace the path with an actual authorized UTF-8 text file. Review the returned plan, review ID and SHA-256. Then replace REVIEW and HASH with those returned values:
```sh
python intelligence.py --db work.db approve REVIEW HASH
python intelligence.py --db work.db execute REVIEW
```
If you have a trusted HTTPS endpoint that returns text, create its grant with `grant-http sample https://YOUR-APPROVED-HOST/path --approved-by operator` instead. The endpoint must require no credentials, query string, or redirect. Only approve an endpoint you are authorized to read. This adapter does not execute a remote command, upload data, or authenticate to an API. Review the limitations in CONNECTIVITY_SPEC_0.5.md.

List grants with `python connectivity.py --db work.db grants`. Revoke with `python connectivity.py --db work.db revoke GRANT_ID REVISION --reason 'reason'`. Revocation prevents future reads, not historical receipt inspection. Changed pinned file requires an updated grant and new plan approval. The returned source JSON is a typed grant reference, not the raw file.

## Upgrade and verify
Back up your existing working database, then run:
```sh
python connectivity.py --db work.db migrate
python test_schema.py
python test_runtime.py
python test_capability_runtime.py
python test_intelligence.py
python test_connectivity.py
```
A clean database can be rebuilt with `python build_connectivity.py new.db`. Previous workflows and CLI instructions remain in START_HERE_0.4.md and earlier version guides. Do not run any of these on an existing canonical baseline if you intend to preserve it as supplied. The demo receipt and test outputs are included. A public API connection and write operations have not been demonstrated.
