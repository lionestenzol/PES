# Repository ingestion v1
- REP-01: Require an approved, pinned ZIP file grant.
- REP-02: Parse Python files without extraction, import or execution.
- REP-03: Register file hashes, class and function names, import names and static call names.
- REP-04: Use the common proof, ingestion, state update and receipt path.
- REP-05: Reject changed sources, revoked grants, unsafe archive paths and failed proof.
- REP-06: Do not register discovered functions as executable operations.
- REP-07: Reuse a matching grant revision.

Run python demo_repository_ingestion.py fresh-directory. Install the discovery and repository connectors, then call ingestion_runtime.install(c,repository=True). The existing index_code Visitor supplies static function and call discovery. ZIP limits: 256 KiB compressed, 1 MiB declared uncompressed, 200 members, 256 KiB per Python file. Non-Python files are not mapped; malformed Python fails the scan. Imports and calls are syntactic names, not resolved dependencies. No Git access, live directory ingestion, function authorization, signature contracts or code execution. Static candidates are not verified behavioral capabilities. The base database remains unchanged. Termux untested.
