# PES V2 0.3 — Planner interface (draft)

The planner is a proposer, not the execution authority. It may be a human, a deterministic type search, or an external LLM using this documented contract. An LLM is not bundled or called by this runtime. No model may execute raw SQL, shell commands, or arbitrary code through this interface.

## Required input to the planner
- Original human intent and any clarified requirements.
- Explicitly supplied named typed inputs, their provenance, and requested result type(s).
- Current approved capability catalog (`pes_next.py --db working.db catalog`).
- Applicable PES rules (particularly no invented missing data, and proof before completion).

If requirements or semantic intent are ambiguous, ask the user or return a missing-information result outside the plan interface. Do not invent an input, goal or operation. A type-compatible plan can still fail to fulfill the user's real objective; the submitter must check that it does.

## Plan format
```json
{
  "format": "pes/plan/v1",
  "intent": "Summarize spend by category",
  "inputs": {
    "source": {"type": "expense.csv/v1", "value": "category,amount_cents\nFood,100\n"}
  },
  "steps": [
    {"id": "parse", "operation": "csv.normalize/v1", "bindings": {"csv": {"input": "source"}}},
    {"id": "summarize", "operation": "rows.summary/v1", "bindings": {"rows": {"step": "parse"}}}
  ],
  "outputs": {"summary": {"step": "summarize"}}
}
```

IDs are 1–48 characters (letter first, then letters/digits/underscore/hyphen). The full plan file is limited to 256 KiB; at most 64 inputs, steps and outputs. No arbitrary expressions or executable code. Bindings are exactly one declared input or predecessor step. Ports must match the approved operation signature and semantic type. Every step must contribute to a named output. The engine checks the DAG, registry revision, enabled executor, input shapes and output schemas, and builds canonical list/tree/dependencies/graph/routing/tickets itself. Only the accepted, proof-checked result of a completed predecessor may be consumed. The submitter authorizes the exact plan when running it. No LLM participates during local execution.

## Boundaries
This interface does not implement general-purpose conversational clarification, plan optimality, formal semantic goal verification, multi-source lineage constraints, or external action authorization. Deterministic discovery selects one representative per type; if multiple distinct inputs share a type, specify explicit bindings rather than trusting automatic choice. The built-in schema validator supports a narrow fail-closed subset of JSON Schema; it is not a full standards implementation. Prompt-index records in the canonical architecture remain candidate coverage slots, not approved prompts. This document is a proposed interface contract, not a claim of full A–Z prompt coverage.
