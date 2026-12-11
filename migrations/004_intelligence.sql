CREATE TABLE IF NOT EXISTS intake_sessions(
 session_id TEXT PRIMARY KEY, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS intake_dialogue(
 session_id TEXT NOT NULL REFERENCES intake_sessions, ordinal INTEGER NOT NULL,
 role TEXT NOT NULL CHECK(role IN ('human','system','model')), content TEXT NOT NULL,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(session_id,ordinal));
CREATE TABLE IF NOT EXISTS intake_sources(
 session_id TEXT NOT NULL REFERENCES intake_sessions, source_name TEXT NOT NULL,
 type_id TEXT NOT NULL REFERENCES data_types, value_json TEXT NOT NULL CHECK(json_valid(value_json)),
 sha256 TEXT NOT NULL CHECK(length(sha256)=64), PRIMARY KEY(session_id,source_name));
CREATE TABLE IF NOT EXISTS intelligence_decisions(
 decision_id INTEGER PRIMARY KEY, session_id TEXT NOT NULL REFERENCES intake_sessions,
 context_sha256 TEXT NOT NULL, mechanism TEXT NOT NULL, response_json TEXT NOT NULL CHECK(json_valid(response_json)),
 status TEXT NOT NULL CHECK(status IN ('clarification','unsupported','proposed','rejected')),
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS intake_plan_reviews(
 review_id INTEGER PRIMARY KEY REFERENCES intelligence_decisions(decision_id),
 plan_json TEXT NOT NULL CHECK(json_valid(plan_json)), plan_sha256 TEXT NOT NULL CHECK(length(plan_sha256)=64),
 catalog_sha256 TEXT NOT NULL CHECK(length(catalog_sha256)=64));
CREATE TABLE IF NOT EXISTS intake_approvals(
 review_id INTEGER PRIMARY KEY REFERENCES intake_plan_reviews, plan_sha256 TEXT NOT NULL,
 approved_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS intake_run_links(
 review_id INTEGER PRIMARY KEY REFERENCES intake_approvals, run_id TEXT NOT NULL UNIQUE REFERENCES runs,
 linked_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
