# Incremental coverage 0.9

| Area | Evidence | Boundary |
|---|---|---|
| Unified interface | control.py commands | Legacy interfaces retained; not a single enforced security gateway |
| Durable scheduling | control_jobs / control_events | One cooperating worker, one job per invocation |
| Approval binding | enqueue and dispatch checks | Local trusted operator |
| Crash reconciliation | process-death and commit-gap tests | Run boundary only; uncertain jobs never blindly replayed |
| Cross-layer integration | demo_control.py | Bounded registered capabilities |
| Receipt retrieval | control.show | Original receipt hash plus queue checkpoints; no signed consolidated export |
| System audit | control.audit | Storage/DB checks; not complete semantic verification |
| Production hardening | partial | Per-ticket checkpointing, authenticated approvals, distributed execution, external-action reconciliation outstanding |
