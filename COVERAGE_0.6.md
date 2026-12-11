# Runtime 0.6 coverage delta

| Original PES component | New implementation | Boundary |
|---|---|---|
| 2.1 Knowledge | Evidence-backed historical plan retrieval | Exact typed matching only |
| 2.3 Resource mapping | Per-operation attempt statistics | Registered local operations |
| 3.7 Ticket generation | Reusable plan templates passed to existing engine | No historical tickets replayed |
| 3.13 Proof | Verified receipt and accepted attempt checks at capture | New runs still require fresh proof |
| 3.14 Update | New committed runs become indexed observations on refresh | Not automatic after every direct runner call |
| 4.9 Update to knowledge | Accumulated pattern and reliability records | No autonomous fact or code edits |
| 1.1–1.7 Intake | Selection rationale retained in decision record | Existing approval and interpretation limits unchanged |

The architecture and 69 component definitions remain unchanged. No full BPMN engine, automatic troubleshooting, general-purpose live LLM planning or autonomous self-development is claimed.
