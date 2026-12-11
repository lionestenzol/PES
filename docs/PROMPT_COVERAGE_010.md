# Data migration 010 — compartment prompt specifications

Imports the 14 compartment prompt specifications from `PES-Gemini-Remixed`
(`src/lib/pes-v2-engine.ts`, `MASTER_PROMPT_INDEX`) into the canonical PES V2
prompt index. Addresses the open limit recorded in `RELEASE_ACCEPTANCE.json`:

> **REQ-0.14-01 / REQ-0.14-02** — "Only initial component index; complete
> clause-level A-to-Z prompt coverage is open."

## Install

Drop all four files into `PES_V2_Runtime/`, then:

    python prompt_coverage.py --db pes.db
    python prompt_coverage.py --db pes.db --report-only
    python -m pytest test_prompt_coverage.py -q

## Files

| File | Role |
| --- | --- |
| `prompt_coverage.py` | The migration. `install(path)`, idempotent, parameterized SQL |
| `prompt_specs.json` | The 14 extracted specifications (the data) |
| `test_prompt_coverage.py` | 9 scoped tests |
| `extract.py` | Re-extracts `prompt_specs.json` from the Gemini repo |

Re-extract with:

    python extract.py /path/to/PES-Gemini-Remixed/src/lib/pes-v2-engine.ts prompt_specs.json

## What it writes

No DDL — `prompt_index` and `prompt_versions` already exist, so there is no
`.sql` file. (A `.sql` file would also be unsafe here: the runtime's migration
loaders use `read_text().split(';')`, and the specification text contains
semicolons.)

Per specification:

- one `prompt_index` row, `role='compartment prompt specification'`,
  `status='candidate'`, parented to the component's existing `SLOT:<code>` and
  inheriting that slot's `mechanism`
- one `prompt_versions` row, `status='draft'`, carrying the full specification
  body; `input_schema_json` and `output_schema_json` are **NULL**
- `storage_map` entries for the component
- `schema_migrations` version 10

The new `role` value is what lets these coexist with the original 69
`initial component coverage` slots despite `UNIQUE(component_id, role)`.

## What it deliberately does not do

It registers **no** `prompt_controls`. An executable control additionally needs
an input/output contract, policy rules from the `rules` table and a `failure`
route — design decisions that have not been made or tested. Register those
through `prompt_control.register()` when the contracts exist. Nothing here is
marked approved.

## Mapping

| Prompt | Component |
| --- | --- |
| P-01 Intake conversational script & extraction | 1.1 Conversational script |
| P-02 Intent sorting & multi-intent binning | 1.3 Intent sorting and binning |
| P-03 Has↔Wants delta & validation gate | 1.7 Validation gate |
| P-04 Knowledge graph & resource affordance | 2.4 Knowledge graph |
| P-05 Dependency discovery matrix & gating | 2.7 Dependency discovery |
| P-06 The List | 3.1 List |
| P-07 The Tree | 3.2 Tree |
| P-08 BPMN routing & decision gates | 3.6 BPMN |
| P-09 Ticket generation, packaging, routing | 3.7 Ticket generation |
| P-10 The Middle Box — hardened execution | 3.11 Middle Box execution |
| P-11 Proof gate & telemetry verification | 3.13 Proof |
| P-12 State update & dependency unlock | 3.14 Update |
| P-13 Failure isolation & re-entry | 3.15 Failure and troubleshooting |
| P-14 Terminal JSON payload compiler | 3.16 JSON payload |

Each prompt spans more components than the one it is filed under (P-04 covers
2.1–2.6, P-03 covers 1.4–1.7). The primary component is the filing point;
`UNIQUE(component_id, role)` permits one specification row per component, so
widening the mapping means adding roles, not rows.

## Verified

- Applied to a copy of the Run1 evidence database: integrity `ok`, no FK
  violations, `unmapped_storage` empty, `index_status` pass, and the existing
  `intake04-2` receipt still reconciles **identically**
- Applied to a fresh database before a full run: same `plan_sha256`
  (`adf703e4…16c7`), same output, 4/4 proof checks pass
- Idempotent: second apply inserts 0 rows
- Regression suite: **236 passed** (227 stock + 9 new)

## Note on the release manifest

Running the stock test suite rewrites `example_receipt.json`
(`test_schema.py:79`), and that file contains timestamps — so
`sha256sum -c SHA256SUMS.txt` reports it FAILED afterwards (161 OK before,
160 OK + 1 FAILED after). This predates this migration; it reproduces on a
clean extraction with none of these files present. If the acceptance gates run
in the order "tests, then checksums," the release looks tampered with. Either
write that artifact to a temp directory, omit it from the manifest, or
regenerate the manifest after the suite.

The four files here are not in `SHA256SUMS.txt`; regenerate it on release.
