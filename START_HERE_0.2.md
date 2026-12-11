# PES V2 Runtime 0.2: first working workflow

Your original 30-section architecture and SQLite foundation are preserved. Start with this guide; the original foundation documentation is in README.md and specification.md. ORIGINAL_SPEC.md contains the original 30-section specification from the ChatGPT conversation.

## Run it

Requires Python 3 with SQLite JSON support. No dependencies to install, API keys, or network requests. Unzip this package and run from the PES_V2_Runtime folder:

```sh
python3 pes.py --db working.db init
python3 pes.py --db working.db run --id example --intent "Summarize spend by category" --csv demo.csv > receipt.json
python3 pes.py --db working.db show --id example
python3 test_runtime.py
```

You can open runtime_example_receipt.json to inspect the example without running Python. Its four sample transactions total 4,000 cents. Food and Tools each total 2,000 cents, after a 500-cent Tools refund.

Use a UTF-8 CSV with columns `category,amount_cents`; amounts are integer cents, with negatives for refunds. Maximum input is 256 KiB. The only supported intent is “Summarize spend by category” (case and terminal punctuation are flexible). A missing CSV or unsupported intent stops before ticket creation. A malformed CSV records a failed attempt and stops the dependent ticket. CLI exit codes: 0 for success, 2 for a stopped run whose receipt was saved, 1 for a command/IO/runtime error. Inspect receipts with `show`, including failed runs.

## Which parts are working?

| PES stage | Runtime evidence |
|---|---|
| Intake → validated intent | Original message, required input checks, and a persisted pass or stop decision |
| Knowledge and resources | Source checksum, explicit supplied-input authorization, and a local runtime resource |
| List → tree → dependencies → graph → process | Views over the stored plan, plus a linear process that the runner follows |
| Tickets → execution | Two tickets bound to allowlisted local Python functions; SQLite gates eligibility |
| Proof → state → next ticket | A separate validator checks each result. Only accepted output updates state and feeds a successor |
| Failure → troubleshooting | The failed attempt or proof is retained, dependent work is cancelled, and the run records the next corrective action |
| Final JSON | The run and its evidence are exported inside SQLite with a checksum and can be retrieved by run ID |

A repeat of the same command with the same run ID reads the stored receipt without executing again. To correct input after a failure, use a new run ID; the failed run remains in history. The local run is transactional because operations are pure. This is not an external-action retry protocol or proof of tamper resistance against someone who can modify the database. The working database stores the supplied CSV and the receipts contain financial rows; share them accordingly. The included examples use synthetic data.

## What “finished” still requires

- **General intake and planner contracts:** validate structured intent and plan proposals beyond the one explicitly supported workflow. Keep the model outside the execution authority boundary. Resolve the prompt coverage candidates before treating prompts as approved.
- **Capability composition:** register and verify a second independently reusable capability workflow, then use typed input/output contracts to select and compose eligible operations rather than hardcoding the workflow builder. A source-code inventory can suggest functions; it must not automatically authorize their execution.
- **Routing and recovery:** add defined branch and join semantics, bounded troubleshooting with explicit re-entry, and authorization plus reconciliation for tools with side effects.
- **Release hardening:** version executable contracts and migrations, add independent verification fixtures, and test concurrent and interrupted execution before enabling external tools. Add a phone-friendly interface after the execution path is stable.

The runtime is a vertical slice, not a replacement for PES V2 or a finished general-purpose product.
