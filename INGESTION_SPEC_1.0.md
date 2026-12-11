# SQLite schema ingestion — v1
Scope: approved SQLite schema metadata only. Use existing objects, facts, resources, object_links and graph views. Add one snapshot ledger with a unique grant/revision key.

| ID | Requirement | Acceptance evidence |
|---|---|---|
| ING-01 | Accept only a completed schema discovery run with passing proof. Recheck the receipt and canonical output against the approved source. | test_failed_run, test_receipt_tamper |
| ING-02 | Register the snapshot and its verified tables and columns. Link declared foreign keys. | test_ingest_graph_and_provenance |
| ING-03 | Keep source provenance and distinguish knowledge from authorization. | test_ingest_graph_and_provenance, test_revoked |
| ING-04 | Return the existing snapshot for an identical grant revision. | test_duplicate_and_restart |
| ING-05 | Reject changed bytes until approval and new discovery. Retain previous snapshots. | test_changed_source_requires_approval |
| ING-06 | Commit projection and ledger in one transaction. Preserve ledger history. | test_integrity_and_immutable_ledger; negative tests |
| ING-07 | Preserve source bytes. | test_ingest_graph_and_provenance |

Run the synthetic demonstration: python demo_ingestion.py fresh-directory
For an existing working database with the discovery adapter installed:
    python ingestion.py working.db install
    python ingestion.py working.db ingest discovery-run-id
    python ingestion.py working.db history grant-id

Ingestion is an explicit post-proof service, not an automatic part of the discovery ticket. The original terminal receipt stays unchanged; the snapshot ledger links to it. The demo exports a combined evidence file. Snapshot identities apply to a grant revision; no cross-grant equivalence or stable table identities across revisions. Foreign key edges represent declarations, not data integrity. Unresolved targets remain in table metadata. Metadata is historical and does not grant execution access. Existing read limits apply. Universal ingestion, automatic runtime integration, current graph selection and hostile-file security verification remain open. Distributed base pes.db is unchanged.
