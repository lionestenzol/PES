# PES V2 Runtime 0.7 — Coverage delta
| Component | Added implementation | Boundary |
|---|---|---|
| 3.15 Failure and troubleshooting | `resilience.inspect`, `propose`, `approve`, `execute` and recovery registry | One local CSV repair policy; explicit operator initiation |
| 4.15 Failure → new ticket → intake | Linked child run via existing generic engine | Whole-plan re-entry; reparsing ticket is troubleshooting ticket |
| 3.13 Proof | Ordinary registered validator gates plus successful full child lifecycle | No fabricated proof, no arbitrary repair |
| 3.14 State update | Current parent failure marked resolved after child completion | Original run stays failed; old receipt unchanged |
| 3.16 JSON payload | Child receipt recovery metadata, approval and outcome | Full lineage is queryable through linked receipts, not embedded recursively |
| 2.1 Experience | Existing 0.6 indexing learns outcomes of child and original runs | No recovery-policy selection learning |

Original component registry preserved. Prior release coverage documents remain applicable. General recovery and self-development remain outstanding.
