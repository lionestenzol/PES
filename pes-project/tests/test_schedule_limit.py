"""The weekly schedule limit has one definition, in whole minutes.

capacity.schedule_limit is REAL hours; every guard that spends against it counts
whole minutes. These tests pin the conversion to one function and prove the guards
no longer disagree about which minute is too many.
"""
import math
import re
from pathlib import Path

import pytest

from pes import database
from pes.database import get_db, init_db
from pes.engine.time_engine import compute_capacity, schedule_limit_minutes
from pes.path_d.pes_v2_bridge import build_request
from pes.path_d.service import _snapshot, solve_week

WEEK = "2026-08-03"


@pytest.fixture(autouse=True)
def isolated_db(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_PATH", str(tmp_path / "limit.db"))
    init_db()


def set_limit(hours):
    conn = get_db()
    conn.execute(
        "INSERT INTO capacity(week_of,total_hours,fixed_commitments,"
        "meals_travel_transitions,recovery_reserve,available_capacity,schedule_limit)"
        " VALUES (?,?,?,?,?,?,?) ON CONFLICT(week_of) DO UPDATE SET"
        " schedule_limit=excluded.schedule_limit",
        (WEEK, 40, 0, 0, 0, 40, hours))
    conn.commit(); conn.close()


def card(card_id, duration, priority=50):
    conn = get_db()
    conn.execute(
        "INSERT INTO commitments(id,name,state,level,owner,planned_duration,priority,"
        "risk_level,current_state_desc,desired_state_desc,proof_of_completion,"
        "next_physical_action) VALUES (?,?,'Ready','Task','worker',?,?,'Low',"
        "'not done',?,'proof','work')", (card_id, card_id, duration, priority, card_id + " done"))
    conn.commit(); conn.close()


# --- the conversion itself ----------------------------------------------------

def test_a_fractional_limit_floors_and_never_rounds_up():
    """11.33h is 679.8 minutes. Rounding made it 680 and loosened the limit."""
    assert schedule_limit_minutes(11.33) == 679
    assert round(11.33 * 60) == 680, "the old arithmetic really did round up"


def test_flooring_only_ever_tightens():
    for hours in (0.0, 1.5, 7.999, 11.2, 11.33, 14.0, 17.0833333333, 40.0):
        minutes = schedule_limit_minutes(hours)
        assert isinstance(minutes, int)
        assert minutes <= hours * 60 + 1e-9, (hours, minutes)


def test_a_limit_compute_capacity_produced_loses_nothing():
    """It snaps to a quarter hour, which is always a whole number of minutes."""
    for total in (0.0, 1.0, 16.0, 20.0, 28.0, 39.5, 112.0):
        _, limit = compute_capacity(total, 0.0, 0.0, 0.0, 0.25)
        assert schedule_limit_minutes(limit) == pytest.approx(limit * 60), limit
        assert schedule_limit_minutes(limit) == round(limit * 60)


@pytest.mark.parametrize("bad,match", [
    (None, "NULL"), (-1, "negative"), (-0.5, "negative"),
    (float("nan"), "finite"), (float("inf"), "finite"),
])
def test_a_limit_that_cannot_be_spent_against_is_refused(bad, match):
    with pytest.raises(ValueError, match=match):
        schedule_limit_minutes(bad)


# --- the guards agreeing ------------------------------------------------------

def test_the_solver_and_the_bridge_cap_at_the_same_minute():
    """The disagreement that mattered: the solver may not propose what V2 refuses."""
    for hours in (11.2, 11.33, 17.0833333333, 14.0, 7.999):
        set_limit(hours)
        card("A", 60)
        request = build_request(_snapshot_now())
        assert request["capacity"]["schedule_limit_minutes"] == schedule_limit_minutes(hours)
        conn = get_db(); conn.execute("DELETE FROM commitments"); conn.commit(); conn.close()


def _snapshot_now():
    conn = get_db()
    try: return _snapshot(conn, WEEK)
    finally: conn.close()


def test_a_solve_at_a_fractional_limit_is_one_the_bridge_can_export():
    """A limit of 11.245h is 674.7 minutes: 674 floored, 675 rounded.

    Path D plans in 15-minute units, so that one minute decides whether nine
    75-minute cards fit: 675 is allowed by the rounded limit and refused by the
    floored one. Under the old arithmetic the solver planned all nine, the bridge
    then exported the week with a 674-minute limit, and PES V2 rejected a plan PES
    itself had accepted. compute_capacity never produces such a limit; a number
    written straight into the capacity table does.
    """
    set_limit(11.245)
    for n in range(9):
        card("C%d" % n, 75)
    result = solve_week(WEEK, time_limit=30)
    planned = sum(b["duration"] for b in result["blocks"])
    exported = build_request(_snapshot_now())["capacity"]["schedule_limit_minutes"]
    assert exported == 674
    assert round(11.245 * 60) == 675, "the old arithmetic really did admit 675"
    assert planned <= exported, (planned, exported)
    assert planned == 600, "eight cards fit under 674; nine would have been 675"
    assert result["status"] == "OPTIMAL" and result["hard_score"] == 0


def test_the_proposal_guard_refuses_at_the_same_minute_as_the_solver():
    set_limit(11.33)
    for n in range(8):
        card("C%d" % n, 85)
    snapshot = _snapshot_now()
    over = {"blocks": [
        {"card_id": "C%d" % n, "date": "2026-08-%02d" % (3 + n // 5),
         "start": "%02d:00:00" % (9 + (n % 5)), "end": "%02d:25:00" % (10 + (n % 5)),
         "duration": 85, "owner": "worker", "planned_result": "done"}
        for n in range(8)]}
    errors = [e for e in _validate(snapshot, over) if "schedule limit" in e]
    assert errors == ["proposal exceeds PES schedule limit"], errors


def _validate(snapshot, output):
    from pes.path_d.service import _validate_proposal
    return _validate_proposal(snapshot, output)


# --- nothing converts the limit by itself any more ----------------------------

def test_no_module_converts_the_limit_with_its_own_arithmetic():
    """Covers every guard by source, including the Temporal activity, whose tests
    need a Temporal server this environment has no route to."""
    root = Path(database.__file__).resolve().parent
    offenders = []
    pattern = re.compile(r"schedule_limit[\"']\]\s*(\*|/)|[*/]\s*60\s*[<>].*schedule_limit"
                         r"|round\(\s*float\(\s*[^)]*schedule_limit")
    for path in sorted(root.rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        for lineno, line in enumerate(text.splitlines(), 1):
            if "schedule_limit" not in line or "schedule_limit_minutes" in line:
                continue
            if re.search(r"(\*|/)\s*60|round\(|/\s*60\.0", line):
                offenders.append("%s:%d: %s" % (path.relative_to(root), lineno, line.strip()))
    assert offenders == [], "these convert the limit themselves:\n" + "\n".join(offenders)


def test_every_guard_that_spends_against_the_limit_uses_the_shared_conversion():
    """Named explicitly, so a new guard that rolls its own arithmetic is noticed.

    Covers the Temporal activity too, whose own tests need a Temporal server this
    environment has no route to. Modules that only display the limit in hours, such
    as commands/views.py, are not guards and are deliberately absent.
    """
    root = Path(database.__file__).resolve().parent
    guards = ("engine/constraint_engine.py", "camunda/services.py",
              "temporal/activities.py", "path_d/service.py", "path_d/pes_v2_bridge.py")
    for name in guards:
        text = (root / name).read_text(encoding="utf-8")
        assert "schedule_limit_minutes" in text, name

    spenders = set()
    for path in sorted(root.rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        for line in text.splitlines():
            if "schedule_limit" not in line or "schedule_limit_minutes" in line:
                continue
            # A line that only reports the limit is not spending it: views.py prints
            # "Planned: ...h / limit: ...h", where the slash is text, not division.
            stripped = line.strip()
            if stripped.startswith(("print(", "#", '"""')) or "f\"" in line or "f'" in line:
                continue
            if "SELECT" in line:
                continue
            if any(op in line for op in (">", "<", "*", "/", "round(")):
                spenders.add(path.relative_to(root).as_posix())
    assert spenders <= set(guards), "unlisted module spends against the limit: %s" % (
        sorted(spenders - set(guards)),)
