# PES Version Index

Use main → pes-project → `pes open`. This is the operational product.
The entries below describe the history before consolidation.

## Archive candidates

Keep the V0 zip, V1 and V2 engines as historical references. Preserve the
standalone V3 branch at 9d9088a for provenance and prior databases. The
Workspace, API, migrations and knowledge modules now live in pes/ledger
with package-relative imports and seed fingerprints for those imports.
V4 controls commitments. V5 remains a client. Keep the workers and CLI for
compatibility. No branches, repositories or historical snapshots were removed.

---

## V0 — September Seed

- **Branch**: `main` (before Dec 15 merge)
- **Commit**: `3ca5022` (Sep 15 2026)
- **Repo**: `lionestenzol/pes` → `pes-project/`
- **Language**: Python
- **What it is**: Original unzipped PES package. State machine, 5 paths (A–E),
  CLI, 21 SQLite tables. The starting point everything else builds from.
- **Tests**: 57 pass (core + A + E + protocol)
- **Status**: Superseded by V4. Kept as history on `main` prior to merge.

---

## V1 — TypeScript V2 Scaffold

- **Repo**: `lionestenzol/pes-gemini`
- **Commit**: `db0f631` (Sep 16 2026)
- **Language**: TypeScript + React (Vite), Python (embedded `pes-project/`)
- **What it is**: Web UI for PES with two engines:
  - `src/lib/pes-engine.ts` — same state machine as V0, in TypeScript
  - `src/lib/pes-v2-engine.ts` — full V2 pipeline: intake → knowledge →
    list → tree → deps → graph → BPMN → tickets → execution → proof →
    logs → state → terminal JSON payload. 1,352 lines. Has the complete
    prompt index (26+ prompts with interrogation structures).
  - `src/types.ts` — full V2 type definitions (431 lines)
  - `server/gemini-agent.ts` — Gemini AI agent backend
- **Database**: None. All V2 data is in-memory, lost on reload.
- **Tests**: Python only (same September set). No TypeScript tests.
- **Status**: Snapshot. The V2 pipeline visualization and type definitions are
  useful reference. The embedded Python engine is 3 months behind V4.

---

## V2 — Firebase Fork

- **Repo**: `lionestenzol/pes-gemini-remixed`
- **Commit**: `fe993d1` (Sep 20 2026)
- **Language**: TypeScript + React (Vite)
- **What it is**: V1 plus Firebase/Firestore persistence, execution meeting
  protocol, meeting itinerary protocol, paper-first view. Drops the Python
  backend entirely.
- **Additional files**:
  - `src/lib/firebase.ts`, `src/lib/firestore-service.ts`
  - `src/types/execution-protocol.ts`, `src/types/itinerary.ts`
  - `src/components/ExecutionMeetingProtocolView.tsx`
  - `src/components/MeetingItineraryProtocolView.tsx`
  - `src/components/PaperFirstView.tsx`
  - `server/execution-protocol-agent.ts`
  - `firebase-applet-config.json`, `firebase-blueprint.json`, `firestore.rules`
- **Database**: Firebase/Firestore (cloud dependency)
- **Tests**: None
- **Status**: Snapshot. Adds real persistence but through an external cloud
  service. No Python engine.

---

## V3 — V2 Database Foundation

- **Branch**: `pes-v2-verified-local-foundation` on `lionestenzol/pes`
- **Commit**: `9d9088a` (Dec 12 2026)
- **Language**: Python
- **What it is**: The full PES V2 spec built into SQLite. 80 tables covering
  the entire V2 architecture: intents, validations, plans, processes, tickets,
  assignments, attempts, evidence, proof checks, artifacts, facts, resources,
  state transitions, prompt index, recovery cases, connectors, intelligence
  decisions, experience patterns, development proposals. Plus 8 SQL migrations
  (capabilities, code inventory, intelligence, connectivity, experience,
  resilience, development, control). Has `pes_release.py` command system,
  acceptance demos, and a release acceptance test suite.
- **Database**: `pes.db` (80 tables, populated: 69 components, 69 prompt index
  slots, 60 transition rules, 224 storage mappings, 138 atomic requirements).
  `implementation_register.db` (11 tables, 138 requirements, 174 tests, 53
  code inventory entries). `release-acceptance-demo/pes_working.db` (88 tables,
  actual runs with 83 events and 68 state transitions).
- **Tests**: 22 test files
- **Status**: The V2 ledger. V4's bridge exports into this. Unmerged branch.

---

## V4 — Execution foundation

- **Branch**: `main` on `lionestenzol/pes` (merged Dec 15 2026)
- **Commit**: `c645eea` (Dec 14 2026)
- **Language**: Python
- **What it is**: The hardened PES engine. Everything in V0 plus:
  - Separation of duties (verifier role, user register, `pes user add`)
  - Append-only audit log (SQLite triggers refuse UPDATE/DELETE on `log`)
  - Proof history trail (`proof_history` append-only, separate from `proof_index`)
  - V2 bridge (`pes_v2_bridge.py` exports Path D solver results as
    `schedule.request/v1` and `schedule.plan/v1` for V3's ledger)
  - TUI (`pes tui` runs the full lifecycle on one screen)
  - Calendar import (Path D reads free/busy from calendar exports)
  - Blocked from Scheduled (work can be blocked before its planned day)
  - Non-zero exit on refusal (scripts can tell a refusal from success)
  - One door (`pes` with no arguments shows the way in; `test_one_door.py`
    enforces every path is reachable from `pes`)
  - Full documentation (HOW_TO_USE.md, AGENTS.md, PICKING_THIS_BACK_UP.md,
    PES_V2_BRIDGE.md, SEPARATION_OF_DUTIES.md, REASSESS.md)
- **Database**: 21+ tables (commitments lifecycle + proof_history +
  log_maintenance enforced by triggers)
- **Tests**: 342 pass (39 fail: 20 Temporal server blocked, 19 need OR-Tools)
- **Status**: Active. This is the canonical PES.

---

## V5 — DropList Bridge

- **Repo**: `lionestenzol/pre-avalanche`
- **Path**: `ORGANIZE/04_INTERFACES/src/pes-link.js`
- **Language**: JavaScript (51 lines)
- **What it is**: Thin bridge from DropList to PES Path E HTTP API. Replays
  job lifecycle through PES states on job completion/skip. Consumer only —
  calls PES, does not implement it.
- **Database**: None (reads `localStorage` for PES API base URL and token)
- **Tests**: `ORGANIZE/06_TESTS/t8_pes_link.js`, `test_pes_link.py`
- **Status**: Active. Exactly the thin-bridge architecture intended.

---

## Lineage

```
V0 (Sep 15) ─── V1 (Sep 16, adds TS V2 scaffold)
    │                └── V2 (Sep 20, adds Firebase)
    │
    ├── V3 (Dec 11-12, V2 database foundation) ← unmerged branch
    │
    └── V4 (Dec 12-14, hardened engine + V2 bridge) ← merged to main
                │
                └── V5 (pes-link.js, thin bridge from DropList)
```

V4 is the engine. V3 is the ledger. V5 is the bridge. V1 and V2 are snapshots
with useful UI work that wraps a stale engine.
