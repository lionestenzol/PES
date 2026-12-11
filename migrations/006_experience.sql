CREATE TABLE IF NOT EXISTS experience_patterns(
 pattern_id TEXT PRIMARY KEY CHECK(length(pattern_id)=64), goal_type TEXT NOT NULL REFERENCES data_types,
 template_json TEXT NOT NULL CHECK(json_valid(template_json)), created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS experience_observations(
 run_id TEXT PRIMARY KEY REFERENCES runs, pattern_id TEXT NOT NULL REFERENCES experience_patterns,
 receipt_sha256 TEXT NOT NULL CHECK(length(receipt_sha256)=64), outcome TEXT NOT NULL CHECK(outcome IN ('completed','failed')),
 step_count INTEGER NOT NULL CHECK(step_count>0), failure_codes_json TEXT NOT NULL CHECK(json_valid(failure_codes_json)), recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS experience_operation_observations(
 attempt_id TEXT PRIMARY KEY REFERENCES attempts, run_id TEXT NOT NULL REFERENCES experience_observations,
 operation_id TEXT NOT NULL REFERENCES operations, revision_sha256 TEXT NOT NULL CHECK(length(revision_sha256)=64),
 outcome TEXT NOT NULL CHECK(outcome IN ('accepted','execution_failed','proof_failed','unaccepted')));
CREATE INDEX IF NOT EXISTS idx_experience_goal ON experience_patterns(goal_type);
CREATE INDEX IF NOT EXISTS idx_experience_pattern ON experience_observations(pattern_id);
CREATE INDEX IF NOT EXISTS idx_experience_operation ON experience_operation_observations(operation_id,revision_sha256);
