import json

import pytest

from pes import database
from pes.database import get_db, init_db
from pes.path_d import pes_v2_bridge as bridge
from pes.path_d.pes_v2_bridge import (BLOCK_KEYS, CARD_OPTIONAL, CARD_REQUIRED, EVENT_KEYS,
                                      LINK_KEYS, BridgeError, build_plan, build_request,
                                      export_week, write_artifacts)
from pes.path_d.service import _snapshot, solve_week


WEEK = "2026-08-03"


@pytest.fixture(autouse=True)
def isolated_db(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_PATH", str(tmp_path / "bridge.db"))
    init_db()
    conn = get_db()
    conn.execute("INSERT INTO capacity(week_of,total_hours,fixed_commitments,meals_travel_transitions,recovery_reserve,available_capacity,schedule_limit) VALUES (?,?,?,?,?,?,?)",
                 (WEEK, 40, 12, 6, 6, 16, 11.2))
    conn.commit(); conn.close()


def card(card_id, duration=60, priority=0, owner="worker", **fields):
    conn = get_db()
    values = {"id": card_id, "name": card_id, "state": "Ready", "level": "Task", "owner": owner,
              "planned_duration": duration, "priority": priority, "risk_level": "Low",
              "current_state_desc": "not done", "desired_state_desc": f"{card_id} done",
              "proof_of_completion": "proof", "next_physical_action": "work"}
    values.update(fields)
    cols = ",".join(values); marks = ",".join("?" for _ in values)
    conn.execute(f"INSERT INTO commitments({cols}) VALUES ({marks})", tuple(values.values()))
    conn.commit(); conn.close()


def link(source, target, kind="blocks"):
    conn = get_db()
    conn.execute("INSERT INTO links(from_id,to_id,link_type) VALUES (?,?,?)", (source, target, kind))
    conn.commit(); conn.close()


def fixed(event_id="MEET", start="12:00", end="12:30", resource="worker", blocks_time=1):
    conn = get_db()
    conn.execute("INSERT INTO fixed_events(id,name,event_date,start_time,end_time,resource,blocks_time)"
                 " VALUES (?,?,?,?,?,?,?)",
                 (event_id, "Standup", WEEK, start, end, resource, blocks_time))
    conn.commit(); conn.close()


def bare_snapshot(**over):
    """A hand-built snapshot.

    The September schema declares NOT NULL on schedule_limit, owner and
    fixed_events.resource, so those rows cannot exist in a real database. The
    guards below still matter: build_request is a pure function and a caller
    can hand it a snapshot that never came from this schema.
    """
    snap = {"week_of": WEEK,
            "capacity": {"schedule_limit": 11.2},
            "commitments": [{"id": "A", "planned_duration": 60, "owner": "worker"}],
            "fixed_events": [], "links": [], "card_states": {"A": "Ready"}}
    snap.update(over)
    return snap


def snapshot():
    conn = get_db()
    try:
        return _snapshot(conn, WEEK, None)
    finally:
        conn.close()


# --- the shape of the handoff -------------------------------------------------

def test_export_of_a_real_solve_carries_exactly_the_keys_pes_v2_accepts():
    card("A", 120, 90); card("B", 60, 80); card("C", 45, 70)
    link("A", "B", "requires"); fixed()
    export = export_week(WEEK)

    assert export["status"] == "OPTIMAL"
    request, plan = export["request"], export["plan"]
    assert set(request) == {"week_of", "commitments", "fixed_events", "capacity", "links", "card_states"}
    assert request["week_of"] == WEEK
    assert request["capacity"] == {"schedule_limit_minutes": 672}
    for entry in request["commitments"]:
        assert set(entry) <= set(CARD_REQUIRED) | set(CARD_OPTIONAL)
        assert set(CARD_REQUIRED) <= set(entry)
    assert [set(e) for e in request["fixed_events"]] == [set(EVENT_KEYS)]
    assert [set(l) for l in request["links"]] == [set(LINK_KEYS)]
    assert all(set(b) == set(BLOCK_KEYS) for b in plan)
    assert {b["card_id"] for b in plan} == {"A", "B", "C"}


def test_full_database_rows_are_projected_not_forwarded():
    """PES V2 sets additionalProperties:False, so a forwarded row fails at type level."""
    card("A", 60); fixed()
    snap = snapshot()
    assert "schedule_status" in snap["commitments"][0] and "created_at" in snap["commitments"][0]
    assert "name" in snap["fixed_events"][0]

    request = build_request(snap)
    assert "schedule_status" not in request["commitments"][0]
    assert "created_at" not in request["commitments"][0]
    assert "name" not in request["fixed_events"][0]

    output = solve_week(WEEK)
    assert "planned_result" in output["blocks"][0]
    assert "planned_result" not in build_plan(output)[0]


def test_optional_bounds_are_forwarded_when_set_and_absent_when_null():
    card("WINDOW", 60, earliest_start="2026-08-04T13:00", deadline="2026-08-04T15:00")
    card("OPEN", 60)
    by_id = {c["id"]: c for c in build_request(snapshot())["commitments"]}
    assert by_id["WINDOW"]["earliest_start"] == "2026-08-04T13:00"
    assert by_id["WINDOW"]["deadline"] == "2026-08-04T15:00"
    assert "latest_end" not in by_id["WINDOW"]
    assert set(by_id["OPEN"]) == set(CARD_REQUIRED)


def test_every_link_kind_is_preserved_including_ones_pes_v2_ignores():
    card("A", 60); card("B", 60); card("C", 60)
    link("A", "B", "requires"); link("B", "C", "helps")
    kinds = {(l["from_id"], l["link_type"]) for l in build_request(snapshot())["links"]}
    assert kinds == {("A", "requires"), ("B", "helps")}


# --- the hours to minutes conversion -----------------------------------------

def test_whole_minute_limit_converts_exactly_and_says_so():
    card("A", 60)
    notes = []
    request = build_request(snapshot(), notes)
    assert request["capacity"]["schedule_limit_minutes"] == 672
    assert any("exact" in n for n in notes)


def test_fractional_minute_limit_floors_and_records_the_loss():
    conn = get_db(); conn.execute("UPDATE capacity SET schedule_limit=? WHERE week_of=?", (11.33, WEEK)); conn.commit(); conn.close()
    card("A", 60)
    notes = []
    request = build_request(snapshot(), notes)
    assert request["capacity"]["schedule_limit_minutes"] == 679  # 679.8 floored, never 680
    assert any("floored" in n and "tightens" in n for n in notes)


def test_flooring_only_ever_tightens_the_limit():
    for hours in (0.0, 1.5, 11.2, 11.33, 7.999):
        conn = get_db(); conn.execute("UPDATE capacity SET schedule_limit=? WHERE week_of=?", (hours, WEEK)); conn.commit(); conn.close()
        minutes = build_request(snapshot(), [])["capacity"]["schedule_limit_minutes"]
        assert minutes <= hours * 60 + 1e-9, (hours, minutes)
        assert isinstance(minutes, int)


# --- refusals, each loud ------------------------------------------------------

def test_week_with_no_capacity_row_is_refused():
    conn = get_db(); conn.execute("DELETE FROM capacity"); conn.commit(); conn.close()
    card("A", 60)
    with pytest.raises(BridgeError, match="no capacity row"):
        build_request(snapshot())


def test_null_schedule_limit_is_refused_rather_than_treated_as_zero():
    with pytest.raises(BridgeError, match="schedule_limit is NULL"):
        build_request(bare_snapshot(capacity={"schedule_limit": None}))


def test_negative_schedule_limit_is_refused():
    with pytest.raises(BridgeError, match="negative"):
        build_request(bare_snapshot(capacity={"schedule_limit": -1}))


@pytest.mark.parametrize("duration", [None, 0, -30])
def test_unusable_planned_duration_is_refused_by_card_name(duration):
    card("A", 60)
    conn = get_db(); conn.execute("UPDATE commitments SET planned_duration=? WHERE id='A'", (duration,)); conn.commit(); conn.close()
    with pytest.raises(BridgeError, match="A: planned_duration"):
        build_request(snapshot())


def test_missing_owner_is_refused_because_overlap_is_checked_per_resource():
    with pytest.raises(BridgeError, match="A: owner is required"):
        build_request(bare_snapshot(commitments=[{"id": "A", "planned_duration": 60, "owner": None}]))


def test_malformed_bound_is_refused_not_passed_through():
    card("A", 60, earliest_start="next tuesday")
    with pytest.raises(BridgeError, match="earliest_start must be YYYY-MM-DDTHH:MM"):
        build_request(snapshot())


def test_bound_missing_a_clock_time_is_refused():
    card("A", 60, deadline="2026-08-04")
    with pytest.raises(BridgeError, match="deadline must be YYYY-MM-DDTHH:MM"):
        build_request(snapshot())


def test_fixed_event_missing_a_resource_is_refused():
    event = {"id": "MEET", "event_date": WEEK, "start_time": "12:00", "end_time": "12:30", "resource": None}
    with pytest.raises(BridgeError, match="missing resource"):
        build_request(bare_snapshot(fixed_events=[event]))


def test_schema_already_forbids_the_rows_those_guards_catch():
    """Documents why the three guards above are tested on the pure function."""
    card("A", 60)
    conn = get_db()
    for sql, args in [("UPDATE capacity SET schedule_limit=NULL WHERE week_of=?", (WEEK,)),
                      ("UPDATE commitments SET owner=NULL WHERE id='A'", ()),
                      ("INSERT INTO fixed_events(id,name,event_date,start_time,end_time,resource) VALUES (?,?,?,?,?,?)", ("M", "S", WEEK, "12:00", "12:30", None))]:
        with pytest.raises(database.sqlite3.IntegrityError):
            conn.execute(sql, args)
    conn.close()


@pytest.mark.parametrize("status", ["INFEASIBLE", "UNKNOWN", "MODEL_INVALID"])
def test_unsolved_week_exports_nothing(status):
    with pytest.raises(BridgeError, match="carries no plan to prove"):
        build_plan({"status": status, "blocks": []})


def test_empty_week_is_refused_rather_than_proved_vacuously():
    """An empty plan satisfies every feasibility rule, so it must not reach PES V2."""
    with pytest.raises(BridgeError, match="proved vacuously"):
        export_week(WEEK)


def test_intake_drift_between_snapshot_and_solve_is_refused(monkeypatch):
    card("A", 60)
    real = bridge.solve_week

    def drifting(*args, **kwargs):
        card("LATE", 30)
        return real(*args, **kwargs)

    monkeypatch.setattr(bridge, "solve_week", drifting)
    with pytest.raises(BridgeError, match="intake drift"):
        export_week(WEEK)


# --- the artifacts on disk ----------------------------------------------------

def test_written_artifacts_are_canonical_json_plus_their_notes(tmp_path):
    card("A", 120, 90); card("B", 60, 80); link("A", "B", "requires")
    export = export_week(WEEK)
    paths = write_artifacts(export, tmp_path / "out")
    assert json.loads(paths["request"].read_text()) == export["request"]
    assert json.loads(paths["plan"].read_text()) == export["plan"]
    text = paths["request"].read_text()
    assert text.endswith("\n") and text.index('"capacity"') < text.index('"week_of"')  # sorted keys
    notes = (tmp_path / "out" / "export_notes.txt").read_text()
    assert "schedule_limit" in notes and "OPTIMAL" in notes


def test_unscheduled_cards_are_named_in_the_notes_and_absent_from_the_plan():
    conn = get_db(); conn.execute("UPDATE capacity SET schedule_limit=1 WHERE week_of=?", (WEEK,)); conn.commit(); conn.close()
    card("HIGH", 60, 100); card("LOW", 60, 1)
    export = export_week(WEEK)
    assert {b["card_id"] for b in export["plan"]} == {"HIGH"}
    assert any("unscheduled" in n for n in export["notes"])
    assert "LOW" in export["request"]["card_states"]


def test_a_free_block_crosses_the_bridge_as_blocks_time_false():
    """September stores SQLite 0/1; PES V2's type wants a JSON boolean."""
    card("A", 60); fixed("WORK-1", "09:00", "11:00", blocks_time=0)
    event = build_request(snapshot())["fixed_events"][0]
    assert event["blocks_time"] is False
    assert set(event) == set(EVENT_KEYS) | {"blocks_time"}


def test_an_ordinary_booking_is_the_request_the_bridge_always_built():
    """The field is sent only when it changes the meaning, so a week of real
    bookings is byte-for-byte the request this bridge produced before it existed."""
    card("A", 60); fixed("MEET", "12:00", "12:30")
    event = build_request(snapshot())["fixed_events"][0]
    assert "blocks_time" not in event
    assert set(event) == set(EVENT_KEYS)
