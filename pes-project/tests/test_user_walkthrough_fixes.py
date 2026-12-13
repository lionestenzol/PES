"""Three faults an end-to-end walkthrough found that the unit suite could not.

Each one passes every existing test and still ruins a real week, because each is
about the seam between two commands rather than the inside of either:

1. A card is born owned by ``user`` and a calendar is imported under whatever
   ``--resource`` the operator typed. Path D checks overlap per resource, so a
   mismatch meant the solve ignored the whole calendar and still said OPTIMAL.
2. The zone the export's wall-clock times were read in was a constant in the
   source, so every zoned calendar from outside US Central landed an hour or more
   out, silently, and the plan was built on it.
3. The completion gate asked its fourth question in the opposite polarity to the
   first three and printed all four without line breaks, so the natural answer
   failed the gate and the message did not say which answer blocked it.
"""
import datetime as dt

import pytest

from pes import database
from pes.database import get_db, init_db
from pes.path_d.calendar_import import read_calendar
from pes.path_d.service import validate_snapshot

WEEK = "2026-12-14"          # a Monday


@pytest.fixture(autouse=True)
def isolated_db(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_PATH", str(tmp_path / "walkthrough.db"))
    init_db()


# ---------------------------------------------------------------- fix 1: owner

def define(card_id, **flags):
    """Run `pes card define` the way the CLI does, through its own handler."""
    import argparse
    from pes.commands import card
    args = argparse.Namespace(
        card_action="define", id=card_id, name=flags.get("name", card_id),
        current="a", desired="b", proof="c", next_action="d",
        level="Task", parent=None,
        owner=flags.get("owner"), priority=flags.get("priority"),
        risk=flags.get("risk"))
    card.handle(args)
    conn = get_db()
    try:
        return dict(conn.execute(
            "SELECT owner, priority, risk_level FROM commitments WHERE id=?",
            (card_id,)).fetchone())
    finally:
        conn.close()


def test_card_define_accepts_owner_priority_and_risk():
    row = define("C1", owner="kevin", priority=70, risk="Medium")
    assert row["owner"] == "kevin"
    assert row["priority"] == 70
    assert row["risk_level"] == "Medium"


def test_card_define_still_defaults_owner_to_user():
    row = define("C2")
    assert row["owner"] == "user"
    assert row["priority"] == 0
    assert row["risk_level"] == "Low"


# ------------------------------------------------- fix 1: the mismatch is loud

def snapshot(card_owners, event_resources, *, blocking=True):
    return {
        "week_of": WEEK,
        "capacity": {"schedule_limit": 14.0},
        "commitments": [
            {"id": f"K{n}", "owner": owner, "planned_duration": 60}
            for n, owner in enumerate(card_owners)],
        "links": [],
        "card_states": {f"K{n}": "Ready" for n in range(len(card_owners))},
        "fixed_events": [
            {"id": 100 + n, "name": "Lunch", "event_date": WEEK,
             "start_time": "12:00", "end_time": "12:30", "resource": res,
             "blocks_time": 1 if blocking else 0}
            for n, res in enumerate(event_resources)],
    }


def mismatch_errors(errors):
    return [e for e in errors if "no fixed event belongs to any card being planned" in e]


def test_solve_is_refused_when_no_event_belongs_to_a_planned_card():
    errors = validate_snapshot(snapshot(["user"], ["kevin"]))
    found = mismatch_errors(errors)
    assert found, errors
    # the message has to name both sides and the way out, or it is just a refusal
    assert "kevin" in found[0] and "user" in found[0]
    assert "--resource" in found[0] and "--owner" in found[0]


def test_matching_resource_is_accepted():
    assert mismatch_errors(validate_snapshot(snapshot(["kevin"], ["kevin"]))) == []


def test_one_matching_owner_among_several_is_enough():
    assert mismatch_errors(
        validate_snapshot(snapshot(["kevin", "dana"], ["kevin"]))) == []


def test_a_week_with_no_fixed_events_is_not_a_mismatch():
    assert mismatch_errors(validate_snapshot(snapshot(["user"], []))) == []


def test_events_marked_free_cannot_cause_a_mismatch():
    """A free block is not defended, so it cannot be the thing a solve drove through."""
    assert mismatch_errors(
        validate_snapshot(snapshot(["user"], ["kevin"], blocking=False))) == []


def test_a_week_with_no_cards_is_not_a_mismatch():
    assert mismatch_errors(validate_snapshot(snapshot([], ["kevin"]))) == []


# ------------------------------------------------------------- fix 2: the zone

def ics(summary, start, end, tzid):
    head = ["BEGIN:VCALENDAR", "PRODID:-//PES//test//EN", "VERSION:2.0", "BEGIN:VEVENT",
            f"UID:{summary}@test", f"SUMMARY:{summary}", "DTSTAMP:20261214T000000Z"]
    if tzid is None:                       # floating: wall clock, no zone
        body = [f"DTSTART:{start}", f"DTEND:{end}"]
    elif tzid == "UTC":
        body = [f"DTSTART:{start}Z", f"DTEND:{end}Z"]
    else:
        body = [f"DTSTART;TZID={tzid}:{start}", f"DTEND;TZID={tzid}:{end}"]
    return ("\r\n".join(head + body + ["TRANSP:OPAQUE", "END:VEVENT", "END:VCALENDAR"])
            + "\r\n").encode()


def only_event(text, **kwargs):
    return read_calendar(text, WEEK, resource="kevin", **kwargs)["events"][0]


def test_explicit_time_zone_argument_is_honoured():
    """09:00 in New York is 08:00 in Chicago; the caller's zone decides, not the source."""
    body = ics("A", "20261214T090000", "20261214T100000", "America/New_York")
    assert only_event(body, time_zone="America/New_York")["start_time"] == "09:00"
    assert only_event(body, time_zone="America/Chicago")["start_time"] == "08:00"


def test_utc_export_lands_on_the_hour_the_zone_says():
    body = ics("B", "20261214T090000", "20261214T100000", "UTC")
    assert only_event(body, time_zone="UTC")["start_time"] == "09:00"
    assert only_event(body, time_zone="America/New_York")["start_time"] == "04:00"


def test_floating_times_are_wall_clock_in_any_zone():
    """A time written with no zone is already local, so no zone may move it."""
    body = ics("C", "20261214T090000", "20261214T100000", None)
    for zone in ("UTC", "America/New_York", "America/Chicago", "Asia/Tokyo"):
        assert only_event(body, time_zone=zone)["start_time"] == "09:00"


def test_the_zone_comes_from_config_when_the_caller_names_none(monkeypatch, tmp_path):
    from pes import config
    settings = tmp_path / "config.toml"
    settings.write_text('[pes]\ntime_zone = "America/New_York"\n')
    monkeypatch.setenv("PES_CONFIG_PATH", str(settings))
    assert config.planning_time_zone() == "America/New_York"
    body = ics("D", "20261214T090000", "20261214T100000", "America/New_York")
    assert only_event(body)["start_time"] == "09:00"


def test_report_says_which_zone_it_read(monkeypatch, tmp_path):
    body = ics("E", "20261214T090000", "20261214T100000", "America/New_York")
    report = read_calendar(body, WEEK, resource="kevin", time_zone="Asia/Tokyo")
    assert report["time_zone"] == "Asia/Tokyo"


def test_a_nonsense_zone_in_config_falls_back_rather_than_crashing(monkeypatch, tmp_path):
    from pes import config
    settings = tmp_path / "config.toml"
    settings.write_text('[pes]\ntime_zone = "Mars/Olympus"\n')
    monkeypatch.setenv("PES_CONFIG_PATH", str(settings))
    assert config.planning_time_zone() == config.DEFAULTS["time_zone"]


# ------------------------------------------------------- fix 3: the gate reads

def run_gate(answers, capsys, card_id="G1"):
    """Drive `pes verify` with the four answers a person would type.

    A refused verification explains itself on stdout and then raises Refused,
    which is what makes `pes verify` exit non-zero; the explanation is what
    these tests are about, so the refusal is caught here and the text returned.
    test_a_refused_verification_also_refuses is the one that holds the raise.
    """
    import argparse
    import builtins
    from pes.commands import Refused, verify
    conn = get_db()
    now = dt.datetime.now().isoformat()
    conn.execute(
        "INSERT INTO commitments (id,name,state,created_at,updated_at,level,"
        "current_state_desc,desired_state_desc,proof_of_completion,next_physical_action,"
        "result,proof_location,owner) VALUES (?,?,'Completed',?,?,'Task',"
        "'a','b','c','d','done','/tmp/p','user')", (card_id, card_id, now, now))
    conn.commit(); conn.close()
    supply = iter(answers)
    monkey = lambda _prompt="": next(supply)
    original, builtins.input = builtins.input, monkey
    try:
        verify.handle(argparse.Namespace(id=card_id))
    except Refused:
        pass
    finally:
        builtins.input = original
    return capsys.readouterr().out


def test_each_question_is_on_its_own_line(capsys):
    out = run_gate(["yes", "yes", "yes", "no"], capsys)
    for n in ("1.", "2.", "3.", "4."):
        assert any(line.strip().startswith(n) for line in out.splitlines()), out


def test_the_fourth_question_warns_that_yes_does_not_pass(capsys):
    out = run_gate(["yes", "yes", "yes", "no"], capsys)
    fourth = next(l for l in out.splitlines() if l.strip().startswith("4."))
    assert "NOT pass" in fourth


def test_failure_names_the_question_that_blocked_it(capsys):
    out = run_gate(["yes", "yes", "yes", "yes"], capsys, card_id="G2")
    assert "Verification failed on question 4" in out
    assert "still outstanding" in out
    assert "stays Completed" in out


def test_failure_names_every_blocking_question(capsys):
    out = run_gate(["no", "no", "yes", "yes"], capsys, card_id="G3")
    assert "1 (" in out and "2 (" in out and "4 (" in out
    assert "3 (" not in out


def test_a_refused_verification_also_refuses(capsys):
    """Naming the blocked question is half of it; the exit code is the other half.

    The gate used to print which question failed and then return normally, so
    `pes verify` said what was wrong and exited 0. Anything reading $? — a
    script, a cron job, the end-of-day wrapper — could not tell a card that
    passed from one that did not.
    """
    import argparse
    import builtins
    import pytest
    from pes.commands import Refused, verify
    conn = get_db()
    now = dt.datetime.now().isoformat()
    conn.execute(
        "INSERT INTO commitments (id,name,state,created_at,updated_at,level,"
        "current_state_desc,desired_state_desc,proof_of_completion,next_physical_action,"
        "result,proof_location,owner) VALUES ('G4','G4','Completed',?,?,'Task',"
        "'a','b','c','d','done','/tmp/p','user')", (now, now))
    conn.commit(); conn.close()
    supply = iter(["yes", "yes", "yes", "yes"])
    original, builtins.input = builtins.input, lambda _prompt="": next(supply)
    try:
        with pytest.raises(Refused):
            verify.handle(argparse.Namespace(id="G4"))
    finally:
        builtins.input = original
    assert "Verification failed on question 4" in capsys.readouterr().out


def test_a_verification_that_passes_does_not_refuse(capsys):
    import argparse
    import builtins
    from pes.commands import verify
    conn = get_db()
    now = dt.datetime.now().isoformat()
    conn.execute(
        "INSERT INTO commitments (id,name,state,created_at,updated_at,level,"
        "current_state_desc,desired_state_desc,proof_of_completion,next_physical_action,"
        "result,proof_location,owner) VALUES ('G5','G5','Completed',?,?,'Task',"
        "'a','b','c','d','done','/tmp/p','user')", (now, now))
    conn.commit(); conn.close()
    supply = iter(["yes", "yes", "yes", "no"])
    original, builtins.input = builtins.input, lambda _prompt="": next(supply)
    try:
        verify.handle(argparse.Namespace(id="G5"))
    finally:
        builtins.input = original
    assert "G5 Verified" in capsys.readouterr().out
