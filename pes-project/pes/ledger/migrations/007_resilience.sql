CREATE TABLE IF NOT EXISTS recovery_cases(
 case_id TEXT PRIMARY KEY, parent_run_id TEXT NOT NULL UNIQUE REFERENCES runs, failure_id TEXT NOT NULL REFERENCES failures,
 root_run_id TEXT NOT NULL REFERENCES runs, depth INTEGER NOT NULL CHECK(depth BETWEEN 1 AND 2),
 child_run_id TEXT NOT NULL UNIQUE, parent_receipt_sha256 TEXT NOT NULL CHECK(length(parent_receipt_sha256)=64),
 policy TEXT NOT NULL, diagnosis_json TEXT NOT NULL CHECK(json_valid(diagnosis_json)),
 plan_json TEXT NOT NULL CHECK(json_valid(plan_json)), revisions_json TEXT NOT NULL CHECK(json_valid(revisions_json)),
 review_sha256 TEXT NOT NULL CHECK(length(review_sha256)=64), created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS recovery_approvals(
 case_id TEXT PRIMARY KEY REFERENCES recovery_cases, review_sha256 TEXT NOT NULL, approved_by TEXT NOT NULL, approved_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS recovery_outcomes(
 case_id TEXT PRIMARY KEY REFERENCES recovery_cases, child_run_id TEXT NOT NULL UNIQUE REFERENCES runs,
 outcome TEXT NOT NULL CHECK(outcome IN ('completed','failed')), resolution_id TEXT REFERENCES resolutions,
 recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, CHECK((outcome='completed')=(resolution_id IS NOT NULL)));
