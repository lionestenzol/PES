# Runtime 0.4 coverage delta
Read alongside COVERAGE_0.3.md. Original architecture and 0.3 capabilities are preserved.

| Component | New verified scope | Remaining |
|---|---|---|
| Conversational intake | Persistent dialogue, sources, missing-information questions | General conversation and resolution of arbitrary constraints |
| Intent parsing and sorting | Bounded local rules, external proposal interface | Live model semantics not tested; compound goals need explicit decomposition |
| Has/wants | Typed inputs, single output goal, explicit source selection | General facts, resources and permissions |
| Validation | Goal/source checks, typed plan verification, exact approval | Semantic verification and concurrency hardening |
| Prompt architecture | One constrained proposer prompt, model decision history | Complete prompt index/version governance |
| Planning | Existing deterministic discovery driven by interpretation | Multi-goal optimization and experience reuse |
| Execution / proof | Existing 0.3 engine and tests preserved | External tools, crash-durable scheduling |
| History / JSON | Linked session, review, approval and terminal receipt | Fully unified receipt and immutable external audit |

24 new automated tests plus the previous 48 regression checks pass. No live LLM invocation was performed; HTTP adapter was mocked. Two natural-language demos were executed offline. No user data was imported. The prior code inventory is retained as historical 0.3 evidence, not a fresh 0.4 scan.
