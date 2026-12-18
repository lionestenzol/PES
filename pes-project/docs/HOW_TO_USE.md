**Start here** — Run `pes open` after installation. See the [Workspace guide](../../README.md). The commands below remain available.

# How to use PES

For a person. If you are an LLM working on this repo, read `AGENTS.md` at the
repository root instead.

PES holds you to what you said you would do. You write down a commitment, it
refuses to let you move it forward until the thing that makes it real is there,
and it keeps a record of what actually happened that you cannot quietly edit
later.

That is the whole idea. Everything below is how to drive it.

## Install

Python 3.10 or later.

```
cd pes-project
python -m pip install -e .
pes init
```

That is enough for day-to-day use. Two paths need extra packages, and you only
need them if you are going to use those paths:

```
python -m pip install -e ".[path-d]"    # the week planner
python -m pip install -e ".[path-c]"    # team work through Camunda
```

Your data lives in `~/.local/share/pes/pes.db`. Point `PES_DB_PATH` somewhere
else if you want it somewhere else.

## One command

Everything runs through `pes`. Type it with nothing after it and it tells you
the way in.

```
pes
```

There are other installed commands — `pes-worker`, `pes-path-e` and so on —
and they still work, but you never have to find them. Every one of them has
the same thing under `pes`.

## Your first week

This is a real run. The commands are in order and they work.

**Say how much time the week actually has.** Not how many hours are in it — how
many are yours after sleep, meals, commitments and recovery.

```
pes capacity set --week 2026-12-14 --total 45 --fixed 8 --meals 7 --recovery 5
```

It answers with what is left, and the limit it will hold you to. The limit is
less than what is left, on purpose.

**Register who may certify work.** The person who does a piece of work does not
get to be the person who signs it off.

```
pes user add reviewer --role verifier
```

**Write down the commitment.**

```
pes card define BRIEF \
  --name "Write the project brief" \
  --current "no brief exists" \
  --desired "an approved brief" \
  --proof "the approved PDF" \
  --action "draft the outline" \
  --owner kevin
```

Those four middle flags are not paperwork. Where you are, where you mean to be,
what would prove you got there, and the next thing you physically do. A card
without all four cannot leave Captured.

**Walk it forward.**

```
pes card move BRIEF --to ready
pes card schedule BRIEF --date 2026-12-15 --duration 90
pes start BRIEF
```

**Do the work. Then say what came of it, and where the proof is.**

```
pes stop BRIEF --result "brief approved" --proof-location /work/brief.pdf
```

**Get it certified.** PES asks you four questions. Answer them honestly; the
fourth one is reversed on purpose.

```
pes verify BRIEF --verified-by reviewer
```

**Close it.**

```
pes card move BRIEF --to done
```

**See what happened.**

```
pes week --week 2026-12-14
pes log --card BRIEF
pes proof show BRIEF
```

`pes week` with no `--week` shows the week you are in now, which is why the
examples name one.

## What will refuse you, and why

This is the part people are surprised by, so it is worth reading before it
happens.

**A card with an empty pillar will not go Ready.** All four have to say
something. Whitespace does not count.

**High-stakes work needs a fallback.** Priority 80 or above, or risk High. If
it matters that much, you have to have said what you will do if it fails.

**You cannot schedule into a week you have not sized.** Set capacity first.

**You cannot overfill a week.** The limit is in whole minutes and it floors —
11.33 hours is 679 minutes, not 680. The 680th minute is refused.

**Only one thing is Active at a time.** Start a second card and it tells you
which one is already running.

**You cannot start work that is waiting on something unfinished.** It names
what you are waiting on.

**You cannot certify your own high-stakes work** without saying why there was
nobody else, and that reason is kept with the proof. A person registered as a
worker cannot certify at all.

**You cannot un-verify something another card depends on.** It names the cards
that would be left hanging.

**You cannot rewrite the log.** Not edit it, not back-date it, not delete a
line. The refusal comes from the database itself, so it holds even against a
hand on the file. Deleting a card does not delete its history.

Every refusal exits non-zero, so a script can tell a refusal from a success.

## The five paths

Same system, same gates, five ways to run it. Pick one. You do not need the
others.

```
pes card / start / stop / verify     Path A — you, a terminal, one database
pes tui                              Path A on one screen
pes path-b ...                       durable workflows, survives a crash
pes path-c ...                       team work, tasks other people pick up
pes path-d solve --week ...          plans the week for you
pes path-e serve                     an HTTP API over the same database
```

Two of them have a process that stays running:

```
pes path-b worker
pes path-c worker
```

Path D is the one most worth trying. Give it your Ready cards and a sized week
and it comes back with a plan. Look at it, then take it or leave it:

```
pes path-d solve --week 2026-12-14
pes path-d import RUN_ID       # take it
pes path-d reject RUN_ID       # leave it
```

The same seed gives the same plan, so you can show someone why it chose what it
chose.

## When it refuses you and you think it is wrong

Read the message first — the gates say which field or which card is the
problem, by name. Then:

```
pes card show CARD_ID     everything PES knows about it
pes log --card CARD_ID    every move it has made
pes view blocked          what is stuck and what it is waiting on
pes week                  what the week is holding
```

If you still think the gate is wrong, that is a conversation about the rule,
not a bug to route around. The rules live in one file,
`pes/engine/constraint_engine.py`, and changing one there changes it for all
five paths at once.

## More

- `../README.md` — the command list
- `../setup.md` — the full setup and operating guide
- `REASSESS.md` — what is proven, what is open, what done means
- `PICKING_THIS_BACK_UP.md` — where the last session left off
- `SEPARATION_OF_DUTIES.md` — who may certify what, and why
- `PATH_B_OPERATIONS.md`, `PATH_C_OPERATIONS.md`, `PATH_D_OPERATIONS.md` — one
  path at a time, in depth
