# Capability mapping v1
Input: completed repository discovery run, successful proof, committed ingestion application and snapshot, active pinned source grant.
Operation: read the approved ZIP again; reconcile the inventory hash; parse Python AST without imports or execution; identify each function by snapshot, path, qualified name and line.
Output: immutable capability_candidates rows and linked canonical facts. Annotations are syntax, not validated runtime types. Missing annotations remain null. Call expressions are unresolved dependencies, not a complete dependency graph. Execution and proof requirements are prerequisites, not proof of behavior.
Gate: deny failed runs, revoked grants, changed source or missing evidence. Roll back all mapping changes on error. Replay is idempotent.
No operation or executor registration. Candidate status remains discovered. No execution authorization.
Run: python capability_mapping.py DATABASE RUN_ID
Next: governed capability contract verification and registration.
