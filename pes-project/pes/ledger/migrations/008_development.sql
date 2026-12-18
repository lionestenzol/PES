CREATE TABLE IF NOT EXISTS development_audits(
 audit_id TEXT PRIMARY KEY, scan_id TEXT NOT NULL REFERENCES code_scans(scan_id),
 report_json TEXT NOT NULL CHECK(json_valid(report_json)), report_sha256 TEXT NOT NULL CHECK(length(report_sha256)=64),
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS development_proposals(
 proposal_id TEXT PRIMARY KEY, audit_id TEXT NOT NULL REFERENCES development_audits,
 run_id TEXT NOT NULL UNIQUE, review_json TEXT NOT NULL CHECK(json_valid(review_json)),
 review_sha256 TEXT NOT NULL CHECK(length(review_sha256)=64), created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS development_approvals(
 proposal_id TEXT PRIMARY KEY REFERENCES development_proposals, review_sha256 TEXT NOT NULL,
 approved_by TEXT NOT NULL, approved_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS development_outcomes(
 proposal_id TEXT PRIMARY KEY REFERENCES development_proposals, run_id TEXT NOT NULL UNIQUE REFERENCES runs,
 outcome TEXT NOT NULL CHECK(outcome IN ('applied','rejected')), reason TEXT NOT NULL,
 refs_json TEXT NOT NULL CHECK(json_valid(refs_json)), recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
