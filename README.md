# PES

## Open PES

From the repository root, install once with Python 3.10 or newer on Linux.

```sh
python -m pip install ./pes-project
pes open
```

Open http://127.0.0.1:8081 on the same device. Paste the token printed by PES.
Use Ctrl+C to stop. On later visits, run only `pes open`. The token changes on restart.

**Commitments** shows existing work. Choose New commitment, then Update to
define the result and proof. Set Weekly capacity before scheduling. History
and proof shows the source dialogue, observations, execution log and signatures.
To connect a request, create an Intake session first and select it when saving
the commitment. The Queue still requires separate approval for automated work.

**Storage** defaults to `~/.local/share/pes/pes.db`. Set `PES_DB_PATH` before
launch to use an existing V4 file. Back it up before upgrading. First launch
adds the ledger, indexes current cards and preserves prior execution history.
The bundled seed supplies reference data only. Separate V3 databases are not
automatically combined. Use the original branch to inspect those records.

**API** uses the same origin. POST JSON to `/api` with the exact Origin and
Authorization bearer token. Start with `{"action":"cards"}` or
`{"action":"trace","id":"task-id"}`. The existing Workspace actions remain
available. The compatibility CLI and workers share the execution rules.

## The three documents

- **[How to use PES](pes-project/docs/HOW_TO_USE.md)** — for a person. Install,
  your first week, and what will refuse you and why.
- **[Reassess](pes-project/docs/REASSESS.md)** — where the system actually
  stands. What is proven, what done means, and the four questions still open.
- **[AGENTS.md](AGENTS.md)** — for an LLM working on this repository. The
  invariants, the shared-rule discipline, and the gotchas that cost time.

Also: [the command list](pes-project/README.md), [the full setup and operating
guide](pes-project/setup.md), and per-path operations docs under
[pes-project/docs](pes-project/docs).
