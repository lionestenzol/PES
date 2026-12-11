# Coverage delta 0.5

| Component | Implementation | Evidence / boundary |
|---|---|---|
| 2.2 Resources, 2.3 Mapping | Versioned connector grants and revocations | Explicit exact file and HTTP locators, operator-attributed permissions; no automatic credential discovery |
| 3.7 Ticket generation | Typed connector bindings in existing plan validation | Unknown/revoked revision and arbitrary URLs rejected |
| 3.9 Routing | Per-operation executor selection | Three executor identities: pure local, file, HTTP; one sequential scheduler |
| 3.11 Middle Box | Read-only connector dispatch | Actual local file and HTTP server execution; no write or general remote tools |
| 3.13 Proof | Observation hash, size, policy and HTTP status reconciliation | Not independent authentication or semantic verification of content |
| 3.12/3.14 Logs and state | Observations, attempts, accepted output and failure records | Existing transaction model; crash recovery not complete |
| 3.16 JSON | Connector observations and grant summaries added | Locator remains in database, not receipt; no complete immutable external audit store |
| 1.7 Intake approval | Exact grant revision as a typed plan input | Existing review and approval system; no authenticated multi-user permissions |
| 0.6 Experience reuse (future milestone) | Not implemented | Existing history provides basis for pattern retrieval and evaluation |

No original components were removed. This is a bounded connectivity expansion, not a declaration of full external orchestration or A–Z completion. See earlier coverage files for previous limitations.
