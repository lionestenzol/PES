# Common ingestion contract — v1
Scope: approved SQLite schema and UTF-8 text-file metadata.
- IC-01: Select an allowlisted contract by the registered operation ID.
- IC-02: Check the registered output type and contract configuration.
- IC-03: Require passing proof, an active source grant and matching source bytes.
- IC-04: Project verified metadata into existing canonical objects, facts and links.
- IC-05: Reuse matching snapshots; reject conflicting type or metadata for the same grant revision.
- IC-06: Record application, state update and receipt using the common execution transaction.
- IC-07: Enable text metadata explicitly; do not change existing SQLite-only installations.

Install the discovery adapter, then call ingestion_runtime.install(c,text_metadata=True). Run python demo_ingestion_contract.py fresh-directory. Tests: test_ingestion_contract.py and test_ingestion_runtime.py.
Text facts hold byte count, Unicode character count, splitlines count and SHA-256, not text content. The underlying existing file-read ticket still stores its text output in execution evidence and receipts. The legacy schema_sha256 field stores the canonical metadata digest for both types. Grant revision identity remains shared; conflicting interpretations are rejected. No content semantics, PDF/office ingestion, HTTP ingestion or executable capability registration. The base database is unchanged. Termux not tested.
