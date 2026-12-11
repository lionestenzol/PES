# Automatic ingestion — integration increment
Scope: approved SQLite schema discovery. Enable using ingestion_runtime.install(c) in an existing PES working database. Default runtime remains unchanged until installation.

Requirements:
- AUTO-01: Apply ingestion after passing proof and before ticket completion. Record the snapshot application in the receipt and state updates.
- AUTO-02: Reuse the snapshot for the same source grant revision. Preserve application records for each ticket.
- AUTO-03: Do not ingest failed proof.
- AUTO-04: Roll back partial graph writes if projection fails. Record the failed run.
- AUTO-05: Commit receipt and snapshot ledger in the same run transaction.

Evidence: test_ingestion_runtime.py (three tests). The full regression log records the suite results. The demo creates a separate synthetic database. Run python demo_ingestion_runtime.py fresh-directory.

The integration adds one application table to the previous snapshot ledger. Historical snapshots do not confer access. Source metadata is checked again after proof. A projection failure rolls back the ticket dispatch savepoint and uses the existing orchestration-failure path. Accepted earlier tickets in a multi-ticket run may retain their ingested metadata even if later work fails. No arbitrary query, row ingestion, automatic resource authorization, or general ingestion type support. The base database remains unchanged. Termux and browser not tested.
