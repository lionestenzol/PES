CREATE TABLE IF NOT EXISTS connector_grants(
 grant_id TEXT NOT NULL, revision TEXT NOT NULL CHECK(length(revision)=64),
 kind TEXT NOT NULL CHECK(kind IN ('file','http')), locator TEXT NOT NULL,
 expected_sha256 TEXT, max_bytes INTEGER NOT NULL CHECK(max_bytes BETWEEN 1 AND 262144),
 approved_by TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 PRIMARY KEY(grant_id,revision));
CREATE TABLE IF NOT EXISTS connector_revocations(
 grant_id TEXT NOT NULL, revision TEXT NOT NULL, reason TEXT NOT NULL,
 revoked_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 PRIMARY KEY(grant_id,revision), FOREIGN KEY(grant_id,revision) REFERENCES connector_grants);
CREATE TABLE IF NOT EXISTS connector_observations(
 observation_id INTEGER PRIMARY KEY, run_id TEXT NOT NULL REFERENCES runs,
 ticket_id TEXT NOT NULL REFERENCES tickets, attempt_id TEXT NOT NULL REFERENCES attempts,
 grant_id TEXT NOT NULL, revision TEXT NOT NULL, kind TEXT NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('observed','failed')), byte_count INTEGER,
 body_sha256 TEXT, http_status INTEGER, error TEXT, observed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(grant_id,revision) REFERENCES connector_grants);
