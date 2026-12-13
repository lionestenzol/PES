"""The TUI is the thing you reach for when nobody is around to read the source.

So these tests are not about widgets. They are about one claim: that a person
who knows no flags can run the whole lifecycle from this screen, and that the
screen can never let them past a gate the CLI would have stopped them at. Every
test drives the real app headlessly and then looks at the database.
"""
import asyncio
import datetime as dt

import pytest

from pes import database
from pes.database import get_db, init_db
from pes.engine.state_machine import VALID_TRANSITIONS, move_card
from pes.users import register_user
from pes.tui import (
    PESApp, facts_needed, fetch_cards, legal_moves, week_line, why_it_cannot_move)


@pytest.fixture(autouse=True)
def isolated_db(tmp_path, monkeypatch):
    path = tmp_path / "data" / "pes.db"
    monkeypatch.setattr(database, "DB_PATH", str(path))
    monkeypatch.setenv("PES_CONFIG_PATH", str(tmp_path / "missing.toml"))
    init_db()
    yield path


def add_card(card_id="T-001", state="Captured", **fields):
    values = {
        "name": card_id, "level": "Task", "current_state_desc": "before",
        "desired_state_desc": "after", "proof_of_completion": "proof",
        "next_physical_action": "act", "priority": 0, "risk_level": "Low",
    }
    values.update(fields)
    conn = get_db()
    cols = ["id", "state", *values]
    conn.execute(
        f"INSERT INTO commitments ({','.join(cols)}) VALUES ({','.join('?' for _ in cols)})",
        [card_id, state, *values.values()])
    conn.commit()
    conn.close()


def set_capacity(week, limit_hours=11.0):
    conn = get_db()
    conn.execute(
        "INSERT INTO capacity (week_of,total_hours,fixed_commitments,"
        "meals_travel_transitions,recovery_reserve,available_capacity,schedule_limit)"
        " VALUES (?,?,?,?,?,?,?)", (week, 40, 12, 6, 6, 16, limit_hours))
    conn.commit()
    conn.close()


def state_of(card_id):
    conn = get_db()
    try:
        return conn.execute("SELECT * FROM commitments WHERE id=?",
                            (card_id,)).fetchone()
    finally:
        conn.close()


def drive(steps):
    """Run the app headlessly, handing the pilot to one coroutine.

    The terminal is made tall on purpose: the forms scroll on a short one, and a
    scrolled-off Confirm button cannot be clicked by the pilot. That is a fact
    about the test driver, not about the screen.
    """
    async def run():
        app = PESApp()
        async with app.run_test(size=(120, 60)) as pilot:
            await steps(app, pilot)
    asyncio.run(run())


async def fill(app, pilot, **values):
    """Type into the modal on screen and press Confirm."""
    await pilot.pause()
    for key, value in values.items():
        app.screen.query_one(f"#f-{key}").value = value
    await pilot.click("#ok")
    await pilot.pause()


def message(app):
    return str(app.query_one("#message").content)


# ------------------------------------------------- what the screen offers you

def test_legal_moves_are_read_from_the_state_machine_not_a_copy():
    """A state machine stated twice is a state machine that drifts."""
    for state, targets in VALID_TRANSITIONS.items():
        assert legal_moves({"state": state}) == list(targets)


def test_a_finished_card_is_offered_nothing():
    add_card(state="Done")
    assert legal_moves(fetch_cards()[0]) == list(VALID_TRANSITIONS["Done"])


def test_ready_asks_only_for_the_pillars_that_are_missing():
    add_card(current_state_desc="", proof_of_completion="")
    asked = [key for key, _p, _d, _r in facts_needed(fetch_cards()[0], "Ready")]
    assert asked == ["current_state_desc", "proof_of_completion"]


def test_ready_asks_for_nothing_when_the_card_already_satisfies_the_gate():
    add_card()
    assert facts_needed(fetch_cards()[0], "Ready") == []


def test_high_stakes_work_is_asked_for_its_fallback_before_the_gate_refuses_it():
    add_card(risk_level="High")
    asked = [key for key, _p, _d, _r in facts_needed(fetch_cards()[0], "Ready")]
    assert asked == ["fallback_action"]


def test_an_ordinary_card_is_not_asked_for_a_fallback():
    add_card(priority=10)
    assert facts_needed(fetch_cards()[0], "Ready") == []


def test_scheduling_prefills_the_date_and_a_quarter_hour_duration():
    add_card(state="Ready")
    asked = dict((key, prefill) for key, _p, prefill, _r
                 in facts_needed(fetch_cards()[0], "Scheduled"))
    assert asked["planned_date"] == dt.date.today().isoformat()
    assert int(asked["planned_duration"]) % 15 == 0


def test_the_completion_gate_warns_that_outstanding_work_fails_it():
    add_card(state="Completed")
    asked = dict((key, prompt) for key, prompt, _d, _r
                 in facts_needed(fetch_cards()[0], "Verified"))
    assert "outstanding" in asked["__q4"]
    assert "__verified_by" not in asked


def test_high_stakes_verification_asks_who_certified_it():
    add_card(state="Completed", risk_level="High")
    asked = [key for key, _p, _d, _r in facts_needed(fetch_cards()[0], "Verified")]
    assert "__verified_by" in asked


def test_the_single_active_rule_is_explained_before_a_form_is_offered():
    add_card("T-001", state="Active")
    add_card("T-002", state="Scheduled")
    reason = why_it_cannot_move(state_of("T-002"), "Active")
    assert reason is not None and "T-001" in reason


def test_nothing_is_in_the_way_when_no_card_is_active():
    add_card("T-002", state="Scheduled")
    assert why_it_cannot_move(state_of("T-002"), "Active") is None


# ------------------------------------------------------- the header's numbers

def test_the_header_floors_the_limit_the_way_every_guard_does():
    monday = dt.date.today() - dt.timedelta(days=dt.date.today().weekday())
    set_capacity(monday.isoformat(), 11.33)
    assert "planned 0 of 679 min" in week_line()


def test_the_header_says_so_when_the_week_has_no_capacity():
    assert "capacity not set" in week_line()


def test_the_header_names_the_active_card():
    add_card(state="Active")
    assert "active: T-001" in week_line()


# ------------------------------------------------------- driving the lifecycle

def test_a_card_can_be_made_and_readied_without_typing_a_flag():
    async def steps(app, pilot):
        await pilot.press("n")
        await fill(app, pilot, id="T-900", name="Fix the gate",
                   current_state_desc="broken", desired_state_desc="fixed",
                   proof_of_completion="a passing test",
                   next_physical_action="open the file")
        await pilot.press("m")
        await fill(app, pilot, __target="Ready")
        # Every pillar was filled in on the way, so the gate asks nothing more
        # and the screen only asks whether you meant it.
        await pilot.click("#ok")
        await pilot.pause()
    drive(steps)
    row = state_of("T-900")
    assert row["state"] == "Ready"
    assert row["proof_of_completion"] == "a passing test"


def test_the_pillars_are_written_before_the_ready_gate_reads_them():
    """move_card writes its arguments after the gates, so this has to pre-write."""
    add_card(state="Captured", current_state_desc="", desired_state_desc="",
             proof_of_completion="", next_physical_action="")

    async def steps(app, pilot):
        await pilot.press("m")
        await fill(app, pilot, __target="Ready")
        await fill(app, pilot, current_state_desc="nothing yet",
                   desired_state_desc="done", proof_of_completion="the file",
                   next_physical_action="write it")
    drive(steps)
    row = state_of("T-001")
    assert row["state"] == "Ready"
    assert row["current_state_desc"] == "nothing yet"


def test_a_refused_move_leaves_the_card_and_its_facts_exactly_as_they_were():
    """A gate that refuses should cost nothing, not half a card."""
    add_card(state="Ready")  # no capacity for any week, so Scheduled is refused

    async def steps(app, pilot):
        await pilot.press("m")
        await fill(app, pilot, __target="Scheduled")
        await fill(app, pilot, planned_date="2026-08-05", planned_start="09:00",
                   planned_duration="60")
        assert "Capacity not set" in message(app)
    drive(steps)
    row = state_of("T-001")
    assert row["state"] == "Ready"
    assert row["planned_date"] is None
    assert row["planned_duration"] is None


def test_the_weekly_limit_refusal_is_shown_in_the_guards_own_words():
    set_capacity("2026-08-03", 1.0)  # 60 minutes for the whole week

    async def steps(app, pilot):
        await pilot.press("m")
        await fill(app, pilot, __target="Scheduled")
        await fill(app, pilot, planned_date="2026-08-05", planned_start="09:00",
                   planned_duration="90")
        assert "Weekly limit" in message(app)
        assert "90 min" in message(app)
    add_card(state="Ready")
    drive(steps)
    assert state_of("T-001")["state"] == "Ready"


def test_scheduling_fills_in_the_end_time_from_the_start_and_the_minutes():
    set_capacity("2026-08-03")
    add_card(state="Ready")

    async def steps(app, pilot):
        await pilot.press("m")
        await fill(app, pilot, __target="Scheduled")
        await fill(app, pilot, planned_date="2026-08-05", planned_start="09:00",
                   planned_duration="90")
    drive(steps)
    row = state_of("T-001")
    assert row["state"] == "Scheduled"
    assert row["planned_start"] == "09:00" and row["planned_end"] == "10:30"


def test_an_illegal_move_is_named_rather_than_attempted():
    add_card(state="Captured")

    async def steps(app, pilot):
        await pilot.press("m")
        await fill(app, pilot, __target="Done")
        assert "not a legal move" in message(app)
    drive(steps)
    assert state_of("T-001")["state"] == "Captured"


def test_starting_a_card_records_when_it_started():
    set_capacity("2026-08-03")
    add_card(state="Scheduled", planned_date="2026-08-05", planned_duration=60)

    async def steps(app, pilot):
        await pilot.press("m")
        await fill(app, pilot, __target="Active")
        await fill(app, pilot)  # the start time is already filled in
    drive(steps)
    row = state_of("T-001")
    assert row["state"] == "Active" and row["actual_start"]


def test_the_four_completion_answers_are_written_as_the_gate_reads_them():
    add_card(state="Completed", result="did it", proof_location="/proof.txt")

    async def steps(app, pilot):
        await pilot.press("m")
        await fill(app, pilot, __target="Verified")
        await fill(app, pilot, __q1="yes", __q2="yes", __q3="yes", __q4="no")
    drive(steps)
    row = state_of("T-001")
    assert row["state"] == "Verified"
    assert (row["desired_result_made"], row["proof_exists"],
            row["proof_stored"], row["required_action_remains"]) == (1, 1, 1, 0)


def test_outstanding_work_is_refused_and_the_card_stays_completed():
    add_card(state="Completed", result="half done", proof_location="/proof.txt")

    async def steps(app, pilot):
        await pilot.press("m")
        await fill(app, pilot, __target="Verified")
        await fill(app, pilot, __q1="yes", __q2="yes", __q3="yes", __q4="yes")
        assert "Completion gate" in message(app)
    drive(steps)
    assert state_of("T-001")["state"] == "Completed"


def test_a_verified_card_names_who_certified_it_in_the_proof_index():
    add_card(state="Completed", result="did it", proof_location="/proof.txt",
             risk_level="High", fallback_action="retry", owner="kevin")
    register_user("dana", "verifier")

    async def steps(app, pilot):
        await pilot.press("m")
        await fill(app, pilot, __target="Verified")
        await fill(app, pilot, __q1="yes", __q2="yes", __q3="yes", __q4="no",
                   __verified_by="dana", __self_verify_reason="")
    drive(steps)
    conn = get_db()
    row = conn.execute("SELECT * FROM proof_index WHERE card_id='T-001'").fetchone()
    conn.close()
    assert row["verified_by"] == "dana"


def test_a_worker_cannot_certify_high_stakes_work_from_the_tui_either():
    add_card(state="Completed", result="did it", proof_location="/proof.txt",
             risk_level="High", fallback_action="retry", owner="kevin")
    register_user("kevin", "worker")

    async def steps(app, pilot):
        await pilot.press("m")
        await fill(app, pilot, __target="Verified")
        await fill(app, pilot, __q1="yes", __q2="yes", __q3="yes", __q4="no",
                   __verified_by="kevin", __self_verify_reason="")
        assert "verifier" in message(app)
    drive(steps)
    assert state_of("T-001")["state"] == "Completed"


# ----------------------------------------------------------- the week's facts

def test_capacity_can_be_set_from_the_screen_and_shows_in_the_header():
    monday = dt.date.today() - dt.timedelta(days=dt.date.today().weekday())

    async def steps(app, pilot):
        await pilot.press("c")
        await fill(app, pilot, total="40", fixed="12", meals="6", recovery="6")
        assert "11.00h" in message(app)
        assert "660 min" in message(app)
    drive(steps)
    conn = get_db()
    row = conn.execute("SELECT * FROM capacity WHERE week_of=?",
                       (monday.isoformat(),)).fetchone()
    conn.close()
    assert row["available_capacity"] == 16


def test_impossible_capacity_is_refused_in_the_engines_words():
    async def steps(app, pilot):
        await pilot.press("c")
        await fill(app, pilot, total="10", fixed="20", meals="0", recovery="0")
        assert "cannot exceed total hours" in message(app)
    drive(steps)
    conn = get_db()
    count = conn.execute("SELECT COUNT(*) FROM capacity").fetchone()[0]
    conn.close()
    assert count == 0


def test_end_of_day_records_the_change_it_was_given():
    async def steps(app, pilot):
        await pilot.press("e")
        await fill(app, pilot, must_happen="Start T-001")
    drive(steps)
    conn = get_db()
    row = conn.execute("SELECT * FROM review_runs").fetchone()
    conn.close()
    assert row["must_happen"] == "Start T-001"


def test_a_new_card_must_have_minutes_the_planner_can_use():
    async def steps(app, pilot):
        await pilot.press("n")
        await fill(app, pilot, id="T-901", name="odd", planned_duration="37")
        assert "quarter hours" in str(app.screen.query_one("#dialog-error").content)
        await pilot.click("#cancel")
        await pilot.pause()
    drive(steps)
    assert state_of("T-901") is None


def test_a_card_id_is_not_quietly_reused():
    add_card("T-001")

    async def steps(app, pilot):
        await pilot.press("n")
        await fill(app, pilot, id="T-001", name="second")
        assert "already exists" in message(app)
    drive(steps)
    conn = get_db()
    count = conn.execute("SELECT COUNT(*) FROM commitments").fetchone()[0]
    conn.close()
    assert count == 1


def test_a_null_priority_does_not_bring_the_screen_down():
    conn = get_db()
    conn.execute("INSERT INTO commitments (id,name,state,priority,risk_level)"
                 " VALUES ('T-002','hand written','Captured',NULL,NULL)")
    conn.commit()
    conn.close()
    card = fetch_cards()[0]
    assert card["priority"] == 0 and card["risk_level"] == "Low"
    drive(lambda app, pilot: pilot.pause())


def test_the_header_counts_the_minutes_the_gate_charges_you_for():
    """A started card still spends the week. The gate knows; the header must too."""
    monday = dt.date.today() - dt.timedelta(days=dt.date.today().weekday())
    set_capacity(monday.isoformat(), 14.0)
    add_card("A-1", state="Active", planned_date=monday.isoformat(),
             planned_duration=90, schedule_status="scheduled")
    add_card("S-1", state="Scheduled", planned_date=monday.isoformat(),
             planned_duration=45, schedule_status="scheduled")
    assert "planned 135 of 840 min" in week_line()


def test_the_gate_and_the_header_refuse_at_the_same_minute():
    monday = dt.date.today() - dt.timedelta(days=dt.date.today().weekday())
    set_capacity(monday.isoformat(), 1.0)  # 60 minutes for the week
    add_card("A-1", state="Active", planned_date=monday.isoformat(),
             planned_duration=45, schedule_status="scheduled")
    add_card("T-001", state="Ready")
    assert "(+15 min left)" in week_line()

    async def steps(app, pilot):
        for i in range(app.query_one("#cards").row_count):
            if app.query_one("#cards").get_row_at(i)[0] == "T-001":
                app.query_one("#cards").move_cursor(row=i)
                break
        await pilot.pause()
        await pilot.press("m")
        await fill(app, pilot, __target="Scheduled")
        await fill(app, pilot, planned_date=monday.isoformat(),
                   planned_start="09:00", planned_duration="30")
        assert "Weekly limit" in message(app)
    drive(steps)
    assert state_of("T-001")["state"] == "Ready"
