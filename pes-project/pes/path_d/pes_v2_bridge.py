"""Export a solved Path D week as PES V2 scheduling artifacts.

Path D answers "what is a good week?" with CP-SAT. PES V2 answers "can this
week be proved feasible, and is the proof worth trusting?" with a hash-bound,
append-only ledger. The two systems share no code: this module is the only
place that knows both, and the dependency points one way. Nothing in PES V2
imports anything from here; this module imports nothing from PES V2. The
contract between them is the pair of JSON documents produced below, validated
against the PES V2 type registry on the far side.

Produces, for one week:

    request -> schedule.request/v1   (the snapshot the solver was given)
    plan    -> schedule.plan/v1      (the blocks the solver proposed)

Both are then fed to the PES V2 operations ``schedule.check/v1`` and
``schedule.render/v1``, which re-derive feasibility independently rather than
trusting the solver. That is the whole point of the handoff: a CP-SAT solve is
not reproducible across solver versions, thread counts or time limits, so the
plan is proved rather than the search.

Three conversions are not merely mechanical, and each is recorded in ``notes``:

* ``capacity.schedule_limit`` is stored as REAL hours; PES V2 takes integer
  minutes, matching its integer-cent discipline. Conversion is exact where it
  can be and floors otherwise, which can only tighten the limit, never widen
  it. A widened limit would let an infeasible week pass.
* Snapshot rows are full database rows. The PES V2 types set
  ``additionalProperties: False``, so every field is projected explicitly.
  Nothing is forwarded that the far side did not ask for.
* Optional bounds are NULL in SQLite and must be absent, not null, because
  the PES V2 schema types them as non-empty strings.

The request and the plan are bound together by ``input_version``, the snapshot
content hash. The snapshot is read once and the solve is checked against it; if
the database moved in between, the export is refused rather than exported as a
matching pair that never matched.
"""

import argparse
import datetime as dt
import json
from decimal import Decimal
from pathlib import Path

from pes.database import get_db
from pes.engine.time_engine import schedule_limit_minutes
from pes.path_d.service import _blocks_time, _snapshot, solve_week

#: Statuses whose blocks are worth exporting. INFEASIBLE and UNKNOWN carry no
#: plan to prove, and exporting an empty plan as if it were an answer would
#: hand PES V2 a vacuously valid week.
SOLVED = ("OPTIMAL", "FEASIBLE")

#: Keys PES V2 accepts on a block, in schema order.
BLOCK_KEYS = ("card_id", "date", "start", "end", "duration", "owner")

#: Required and optional keys PES V2 accepts on a commitment.
CARD_REQUIRED = ("id", "planned_duration", "owner")
CARD_OPTIONAL = ("earliest_start", "latest_end", "deadline")

#: Keys PES V2 accepts on a fixed event. ``name`` is deliberately dropped: it
#: is a human label and plays no part in feasibility.
EVENT_KEYS = ("id", "event_date", "start_time", "end_time", "resource")

LINK_KEYS = ("from_id", "to_id", "link_type")


class BridgeError(ValueError):
    """An export that cannot be made faithfully. Never downgraded to a warning."""


def _minutes(hours, notes):
    """Convert REAL hours to integer minutes, flooring and recording any loss."""
    # The arithmetic itself lives in pes.engine.time_engine, so this bridge, the
    # solver and every other guard refuse at the same minute.
    try:
        floored = schedule_limit_minutes(hours)
    except ValueError as exc:
        raise BridgeError(str(exc)) from None
    exact = Decimal(str(float(hours))) * 60
    if exact != floored:
        notes.append(
            f"schedule_limit {hours}h is not a whole number of minutes; "
            f"floored {exact} -> {floored} (tightens the limit)")
    else:
        notes.append(f"schedule_limit {hours}h -> {floored} minutes (exact)")
    return floored


def _text(value, field, card_id):
    """PES V2 types bounds as non-empty strings; reject anything else loudly."""
    if not isinstance(value, str) or not value:
        raise BridgeError(f"{card_id}: {field} must be a non-empty string, got {value!r}")
    try:
        date, clock = value.split("T")
        dt.datetime.strptime(date + " " + clock, "%Y-%m-%d %H:%M")
    except ValueError as exc:
        raise BridgeError(f"{card_id}: {field} must be YYYY-MM-DDTHH:MM, got {value!r}") from exc
    return value


def build_request(snapshot, notes=None):
    """Project a Path D snapshot onto schedule.request/v1. Pure."""
    notes = notes if notes is not None else []
    capacity = snapshot.get("capacity")
    if not capacity:
        raise BridgeError(f"no capacity row for week {snapshot['week_of']}; nothing to schedule against")

    commitments = []
    for row in snapshot["commitments"]:
        cid = row.get("id")
        if not isinstance(cid, str) or not cid:
            raise BridgeError(f"commitment has no usable id: {row!r}")
        duration = row.get("planned_duration")
        if not isinstance(duration, int) or isinstance(duration, bool) or duration < 1:
            raise BridgeError(f"{cid}: planned_duration must be a positive whole number of minutes, got {duration!r}")
        owner = row.get("owner")
        if not isinstance(owner, str) or not owner:
            raise BridgeError(f"{cid}: owner is required; PES V2 checks overlap per resource")
        card = {"id": cid, "planned_duration": duration, "owner": owner}
        for key in CARD_OPTIONAL:
            if row.get(key) is not None:
                card[key] = _text(row[key], key, cid)
        commitments.append(card)

    events = []
    for row in snapshot["fixed_events"]:
        missing = [k for k in EVENT_KEYS if not row.get(k)]
        if missing:
            raise BridgeError(f"fixed event {row.get('id')!r} is missing {', '.join(missing)}")
        event = {k: row[k] for k in EVENT_KEYS}
        # Carried separately from EVENT_KEYS because the check above treats a falsy
        # value as absent, and "does not block time" is exactly the falsy case. PES V2
        # wants a JSON boolean; September stores the SQLite integer 0 or 1. Sent only
        # when the event does not block, so a request for a week of ordinary bookings
        # is byte-for-byte the request this bridge built before the field existed.
        if "blocks_time" in row and not _blocks_time(row):
            event["blocks_time"] = False
        events.append(event)

    links = []
    for row in snapshot["links"]:
        missing = [k for k in LINK_KEYS if not row.get(k)]
        if missing:
            raise BridgeError(f"link {row!r} is missing {', '.join(missing)}")
        links.append({k: row[k] for k in LINK_KEYS})

    states = {}
    for cid, state in snapshot["card_states"].items():
        if not isinstance(state, str) or not state:
            raise BridgeError(f"{cid}: card state must be a non-empty string, got {state!r}")
        states[cid] = state

    return {
        "week_of": snapshot["week_of"],
        "commitments": commitments,
        "fixed_events": events,
        "capacity": {"schedule_limit_minutes": _minutes(capacity.get("schedule_limit"), notes)},
        "links": links,
        "card_states": states,
    }


def build_plan(output):
    """Project solver blocks onto schedule.plan/v1. Pure."""
    if output.get("status") not in SOLVED:
        raise BridgeError(
            f"solver status {output.get('status')!r} carries no plan to prove; "
            f"exporting one would hand PES V2 an empty week as an answer")
    if not output["blocks"]:
        raise BridgeError(
            "solve produced no blocks; an empty plan satisfies every feasibility rule "
            "and would be proved vacuously, so it is not exported")
    plan = []
    for block in output["blocks"]:
        missing = [k for k in BLOCK_KEYS if block.get(k) in (None, "")]
        if missing:
            raise BridgeError(f"block {block.get('card_id')!r} is missing {', '.join(missing)}")
        duration = block["duration"]
        if not isinstance(duration, int) or isinstance(duration, bool) or duration < 1:
            raise BridgeError(f"{block['card_id']}: block duration must be positive whole minutes, got {duration!r}")
        plan.append({k: block[k] for k in BLOCK_KEYS})
    return plan


def export_week(week_of, *, conn=None, time_limit=10.0, seed=1, card_ids=None):
    """Snapshot, solve, and project one week into PES V2 artifacts.

    The snapshot is read before the solve and its content hash compared with
    the one the solve reports, so the exported pair is known to describe the
    same database state.
    """
    notes = []
    owned = conn is None
    connection = conn or get_db()
    try:
        snapshot = _snapshot(connection, week_of, card_ids)
    finally:
        if owned:
            connection.close()

    output = solve_week(week_of, time_limit=time_limit, seed=seed, card_ids=card_ids)
    if output["input_version"] != snapshot["input_version"]:
        raise BridgeError(
            "intake drift: the week changed between snapshot and solve "
            f"({snapshot['input_version'][:12]} -> {output['input_version'][:12]}); solve again")

    request = build_request(snapshot, notes)
    plan = build_plan(output)
    notes.append(f"{len(plan)} blocks from {output['status']} solve by "
                 f"{output['solver']} {output.get('solver_version')}")
    if output.get("unscheduled"):
        notes.append(f"{len(output['unscheduled'])} cards left unscheduled by the solver and absent from the plan")
    return {
        "request": request,
        "plan": plan,
        "notes": notes,
        "input_version": snapshot["input_version"],
        "status": output["status"],
        "run_id": output.get("run_id"),
    }


def write_artifacts(export, directory):
    """Write request.json and plan.json for the PES V2 ``attach`` step."""
    out = Path(directory)
    out.mkdir(parents=True, exist_ok=True)
    paths = {}
    for name in ("request", "plan"):
        path = out / f"{name}.json"
        path.write_text(json.dumps(export[name], indent=2, sort_keys=True) + "\n")
        paths[name] = path
    (out / "export_notes.txt").write_text("\n".join(export["notes"]) + "\n")
    return paths


def main(argv=None):
    parser = argparse.ArgumentParser(description="Export a solved week as PES V2 scheduling artifacts.")
    parser.add_argument("week_of", help="Monday of the week, YYYY-MM-DD")
    parser.add_argument("--out", required=True, help="directory to write request.json and plan.json into")
    parser.add_argument("--time-limit", type=float, default=10.0)
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args(argv)
    export = export_week(args.week_of, time_limit=args.time_limit, seed=args.seed)
    paths = write_artifacts(export, args.out)
    for note in export["notes"]:
        print("note:", note)
    print("request:", paths["request"])
    print("plan:", paths["plan"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
