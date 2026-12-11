# PES 1.0 — SQLite resource experiment (not a production release)

The base release already uses SQLite for canonical architecture and operational state. This opt-in experiment adds one registered read-only SQLite source capability, `connector.sqlite.expenses/v1`, routed to `external:sqlite/v1`. The generic engine only changes its connector import; the pre-existing local handlers and file/HTTP adapter source are unchanged. No CSV conversion occurs.

Run in the extracted `PES_V2_Runtime` directory:

    python demo_sqlite.py --directory sqlite-demo

Use a new directory (or one without the output files). Requires a Python SQLite build exposing `Connection.deserialize` and SQLite 3.37+ (STRICT fixture table and pragma_table_list). The demo uses synthetic data, programmatic approvals, and a separate working copy of the canonical database. It creates `business.db`, `pes_working.db` and `sqlite_acceptance.json`. The source database is temporarily modified deliberately in one negative test and restored; do not use this demo on an existing personal database.

The adapter uses the original pinned file grant mechanism (observations therefore have kind `file`), a distinct SQLite semantic input type, fixed SELECT statements and a separate executor. It reads the approved bytes into a query-only in-memory SQLite connection, checks integrity, denies unapproved SQL authorizer actions, verifies the hash, and reconciles rows/count/sum with a second SQL projection. Only clean standalone rollback-mode snapshots of up to 256 KiB and 1,000 rows from an ordinary `expenses(id, category, amount_cents)` table are supported. No writes, arbitrary SQL, live WAL databases, generic schema discovery, or arbitrary database joins are implemented. The proof verifies the observed data and arithmetic, not the factual correctness of entries. This is not a security audit of hostile SQLite files. The demo registers the adapter in its working copy only; the distributed `pes.db` is unchanged. It is not yet exposed as a separate workspace grant action.

The 26 acceptance assertions and 44 existing capability/connectivity regression checks passed in the authoring environment. Other regression suites and Termux compatibility were not re-tested for this experimental adapter. Historical pattern reuse for connectors remains excluded by the existing policy.

Original release records are retained as historical 1.0 documentation, not evidence of this experiment. Use the new acceptance receipt and test log for experiment results.
