# Incremental coverage 1.0

| Area | Evidence | Boundary |
|---|---|---|
| Unified local workspace | workspace.py, webui assets | Local single operator only |
| Persistent conversational intake | HTTP tests and demo | Existing bounded recognizer |
| Review and approvals | exact review hash tests | Local token, no individual authentication |
| Plan visualization | dependency listing in app.js | JS syntax checked; browser rendering unverified |
| Queue and receipts | actual loopback HTTP execution | Synchronous, run-boundary checkpoints |
| Capability/resource explorer | catalog and grant/revoke tests | Read-only approved connectors |
| Experience and recovery | HTTP integration tests | Existing restricted policies |
| Development | fixture-verification HTTP test | No autonomous code edits |
| Health | integrity, foreign keys and component mappings | Mapping is not semantic proof |
| Operational readiness | 189 passed automated checks | Browser and actual Termux acceptance pending |
