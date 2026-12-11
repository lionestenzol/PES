# PES V2 Runtime 0.4 — Intelligence boundary

## Architectural decision
Maintain the 30-section original spec and 69-component registry. Add the conversational layer upstream of existing validated plan execution. It is not an agent loop and does not move execution authority into a model. The intelligence milestone is bounded to installed semantic types and one output goal per intake review. General multi-output plans remain available through the 0.3 interface.

## Pipeline
Session -> original human dialogue -> explicit typed sources (Has) -> interpretation (Wants) -> clarification/unsupported/proposed -> validated catalog-compatible source and goal -> deterministic capability search -> structured plan review -> human approval of exact SHA-256 -> 0.3 generic runtime -> proof-gated result -> receipt link. Human messages and sources are persistent; decisions and reviews are append-only. New human messages and sources invalidate stale unexecuted reviews, as does a newer decision or changed catalog. Every execution uses the original engine, which validates the exact plan again. Approval is explicit within the new intake path, not a global authorization boundary for the retained trusted 0.3 CLI.

## Mechanisms
- Local rules: bounded pattern matching for expense report/summary/net/categories/count and text frequency/count. Unknown or compound wording asks for clarification; explicit goal IDs can resolve ambiguity. Heuristics can misinterpret language and do not understand arbitrary constraints. Human review is mandatory.
- Human selection: explicit goal and source names. Type compatibility does not establish semantic suitability.
- External proposal: consume structured decision from external model or human; no raw SQL, code, shell or tool calls accepted.
- Optional HTTP model adapter: generic chat-completions-compatible shape, explicitly configured URL/model and disclosure flag; HTTPS or loopback HTTP, no redirects, bounded response and timeout. Provider interoperability requires separate testing. No live model was used in this release. Mocked adapter is not a real provider integration test.

Model response exactly:
```json
{"format":"pes/intake-decision/v1","status":"proposed","goal":"expense.net/v1","sources":["source"],"question":null,"reason":"The requested output is net spend."}
```
Other statuses `clarification` (requires question) or `unsupported` require null goal and empty sources. Unknown goals/sources, extra fields and malformed responses are rejected and recorded. A schema-valid proposal is not proof of the user's intent. Model sees human messages and metadata only; not the values of attached sources. Human dialogue can itself be sensitive. A source name and fingerprint may also disclose information. No automatic model requests. Model errors are recorded in decision history, but transport response bodies are not retained on errors. Current model request includes human messages only, not prior system clarification text, so explicit answers may be required.

## New tables
- intake_sessions: persistent session identity.
- intake_dialogue: ordered original human and system messages.
- intake_sources: immutable named typed input values and hashes.
- intelligence_decisions: context fingerprint, interpretation mechanism, structured response/status.
- intake_plan_reviews: exact validated plan, fingerprint, catalog fingerprint.
- intake_approvals: exact approved plan hash and timestamp.
- intake_run_links: review to canonical run/receipt linkage.

Migration 004 adds seven tables and fourteen append-only triggers. All original tables remain. The clean release DB has no sessions, sources, approvals or runs. System version remains PES-V2-DRAFT-01; runtime release version is 0.4. The model bridge prompt is a versioned source constant, not approved full prompt index coverage. New storage mappings connect intake responsibilities to physical tables. The receipt remains 0.3's terminal execution receipt; intake history is accessible separately by session and linked by run ID, not embedded in the receipt hash.

## Limits and unresolved decisions
Single operator and sequential local execution; approval check and engine dispatch are not one transaction, and run receipt and session link commit separately. Recovery after a crash in that gap needs explicit reconciliation; idempotent engine run ID prevents repeated identical attempts in the ordinary replay path. Concurrent writers could race approval checks, so this release is not a multi-user authorization boundary. No external action capability, credential store, general knowledge retrieval, learning from previous runs, full BPMN, multi-source lineage proof, automated troubleshooting or self-modification. Capability registrations are still fixture-tested local handlers only. The local matcher is deliberately limited; model mode requires human verification of goals and constraints. Do not trust direct database writes. The original execution and audit limitations remain. Production should include atomic approval/dispatch, session/run link reconciliation, versioned prompt records, semantic constraint handling and complete lifecycle receipts. Next proposed milestone: external capability connectivity under explicit permissions and reconciliation policies.
