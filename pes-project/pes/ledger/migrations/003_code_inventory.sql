-- Read-only static discovery metadata. These candidates never authorize execution.
CREATE TABLE IF NOT EXISTS code_scans(
 scan_id TEXT PRIMARY KEY, root_label TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 file_count INTEGER NOT NULL, skipped_count INTEGER NOT NULL, error_count INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS code_symbols(
 scan_id TEXT NOT NULL REFERENCES code_scans(scan_id), symbol_id TEXT NOT NULL,
 relative_path TEXT NOT NULL, qualified_name TEXT NOT NULL, kind TEXT NOT NULL,
 line_no INTEGER NOT NULL, source_sha256 TEXT NOT NULL,
 signature_json TEXT NOT NULL CHECK(json_valid(signature_json)),
 calls_json TEXT NOT NULL CHECK(json_valid(calls_json)),
 imports_json TEXT NOT NULL CHECK(json_valid(imports_json)),
 status TEXT NOT NULL DEFAULT 'candidate' CHECK(status='candidate'),
 PRIMARY KEY(scan_id,symbol_id));
CREATE TABLE IF NOT EXISTS code_scan_errors(
 scan_id TEXT NOT NULL REFERENCES code_scans(scan_id), relative_path TEXT NOT NULL,
 error TEXT NOT NULL, PRIMARY KEY(scan_id,relative_path));
