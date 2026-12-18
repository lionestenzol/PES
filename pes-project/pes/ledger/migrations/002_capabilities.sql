-- Additive migration: preserve original PES V2 tables and records.
CREATE TABLE IF NOT EXISTS data_types(
 type_id TEXT PRIMARY KEY, description TEXT NOT NULL,
 schema_json TEXT NOT NULL CHECK(json_valid(schema_json)));
CREATE TABLE IF NOT EXISTS capability_contracts(
 operation_id TEXT PRIMARY KEY REFERENCES operations(operation_id),
 output_type_id TEXT NOT NULL REFERENCES data_types(type_id),
 validator_ref TEXT NOT NULL, proof_description TEXT NOT NULL,
 implementation_sha256 TEXT NOT NULL CHECK(length(implementation_sha256)=64),
 verification_status TEXT NOT NULL CHECK(verification_status IN ('verified','unverified','retired')),
 verification_ref TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS capability_ports(
 operation_id TEXT NOT NULL REFERENCES capability_contracts(operation_id),
 port_name TEXT NOT NULL, type_id TEXT NOT NULL REFERENCES data_types(type_id),
 PRIMARY KEY(operation_id,port_name));
CREATE TABLE IF NOT EXISTS plan_proposals(
 run_id TEXT PRIMARY KEY REFERENCES runs(run_id),
 proposal_json TEXT NOT NULL CHECK(json_valid(proposal_json)),
 fingerprint TEXT NOT NULL CHECK(length(fingerprint)=64));
CREATE TABLE IF NOT EXISTS run_outputs(
 run_id TEXT NOT NULL REFERENCES runs(run_id),
 output_name TEXT NOT NULL, ticket_id TEXT NOT NULL REFERENCES tickets(ticket_id),
 PRIMARY KEY(run_id,output_name));
