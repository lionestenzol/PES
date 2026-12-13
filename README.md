# PES

A commitment execution and control system. You write down what you said you
would do, it refuses to let you move it forward until the thing that makes it
real is there, and it keeps a record of what happened that you cannot quietly
edit later.

The lifecycle is Captured, Ready, Scheduled, Active, Completed, Verified, Done,
plus Paused, Blocked and Canceled. Every move is gated.

One system, five ways to run it — a CLI and terminal screen, durable workflows,
team workflows, a week-planning solver, and an HTTP API. The rules live in one
place and all five call them.

## Start here

```
cd pes-project
python -m pip install -e .
pes init
pes
```

`pes` with nothing after it prints the way in.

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
