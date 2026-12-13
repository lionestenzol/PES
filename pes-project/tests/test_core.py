import pytest
import os
import tempfile
import datetime
from pes.database import init_db, get_db
from pes.engine.state_machine import move_card
from pes.engine.time_engine import compute_capacity

@pytest.fixture(autouse=True)
def setup_db(monkeypatch):
    tmp = tempfile.NamedTemporaryFile(delete=False)
    db_path = tmp.name
    tmp.close()
    monkeypatch.setattr("pes.database.DB_PATH", db_path)
    monkeypatch.setattr("pes.database.get_db_path", lambda: db_path)
    init_db()
    yield
    os.unlink(db_path)

def set_capacity(conn, week, total=40, fixed=12, meals=6, recovery=6):
    avail, limit = compute_capacity(total, fixed, meals, recovery)
    conn.execute(
        "INSERT OR REPLACE INTO capacity (week_of, total_hours, fixed_commitments, "
        "meals_travel_transitions, recovery_reserve, available_capacity, schedule_limit) "
        "VALUES (?,?,?,?,?,?,?)",
        (week, total, fixed, meals, recovery, avail, limit)
    )
    conn.commit()

def _add_card(conn, card_id, **kwargs):
    defaults = {
        "name": f"Card {card_id}",
        "state": "Captured",
        "level": "Task",
        "current_state_desc": "not started",
        "desired_state_desc": "done",
        "proof_of_completion": "proof",
        "next_physical_action": "act",
        "planned_date": None,
        "planned_duration": 60,
        "schedule_status": "unscheduled",
        "result": None,
        "proof_location": None,
        "desired_result_made": 0,
        "proof_exists": 0,
        "proof_stored": 0,
        "required_action_remains": 1,
    }
    defaults.update(kwargs)

    conn.execute(
        """
        INSERT INTO commitments (
            id, name, state, level, current_state_desc, desired_state_desc,
            proof_of_completion, next_physical_action, planned_date, planned_duration,
            schedule_status, result, proof_location,
            desired_result_made, proof_exists, proof_stored, required_action_remains,
            created_at, updated_at
        ) VALUES (
            ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
            ?, ?, ?, ?, ?, ?,
            datetime('now'), datetime('now')
        )
        """,
        (
            card_id,
            defaults["name"],
            defaults["state"],
            defaults["level"],
            defaults["current_state_desc"],
            defaults["desired_state_desc"],
            defaults["proof_of_completion"],
            defaults["next_physical_action"],
            defaults["planned_date"],
            defaults["planned_duration"],
            defaults["schedule_status"],
            defaults["result"],
            defaults["proof_location"],
            defaults["desired_result_made"],
            defaults["proof_exists"],
            defaults["proof_stored"],
            defaults["required_action_remains"],
        ),
    )
    conn.commit()

# Test 1: missing required field blocks Ready
def test_ready_requires_current_state():
    conn = get_db()
    _add_card(conn, "T-001", current_state_desc="", desired_state_desc="desired", proof_of_completion="proof", next_physical_action="act")
    with pytest.raises(ValueError, match="Ready gate"):
        move_card("T-001", "Ready")
    conn.close()

# Test 2: open dependency blocks Scheduled
def test_schedule_blocked_by_dependency():
    conn = get_db()
    set_capacity(conn, "2026-08-03")
    _add_card(conn, "A", state="Captured")
    _add_card(conn, "B", state="Ready", planned_date="2026-08-05", planned_duration=60)
    conn.execute("INSERT INTO links (from_id, to_id, link_type) VALUES ('A', 'B', 'blocks')")
    conn.commit()
    with pytest.raises(ValueError, match="Dependencies not met"):
        move_card("B", "Scheduled")
    conn.close()

# Test 3: open dependency blocks Active
def test_active_blocked_by_dependency():
    conn = get_db()
    set_capacity(conn, "2026-08-03")
    _add_card(conn, "A", state="Captured")
    _add_card(conn, "B", state="Scheduled", planned_date="2026-08-05", planned_duration=60, schedule_status="scheduled")
    conn.execute("INSERT INTO links (from_id, to_id, link_type) VALUES ('A', 'B', 'blocks')")
    conn.commit()
    with pytest.raises(ValueError, match="Dependencies not met"):
        move_card("B", "Active")
    conn.close()

# Test 4: only one Active card allowed
def test_single_active():
    conn = get_db()
    set_capacity(conn, "2026-08-03")
    _add_card(conn, "X", state="Scheduled", planned_date="2026-08-05", planned_duration=60, schedule_status="scheduled")
    _add_card(conn, "Y", state="Scheduled", planned_date="2026-08-05", planned_duration=60, schedule_status="scheduled")
    move_card("X", "Active", actual_start=datetime.datetime.now().isoformat())
    with pytest.raises(ValueError, match="Another card"):
        move_card("Y", "Active")
    conn.close()

# Test 5: capacity limit enforced via schedule_status
def test_capacity_limit():
    conn = get_db()
    set_capacity(conn, "2026-08-03", total=40, fixed=12, meals=6, recovery=6)
    _add_card(conn, "C1", state="Scheduled", planned_date="2026-08-05", planned_duration=600, schedule_status="scheduled")
    _add_card(conn, "C2", state="Ready", planned_date="2026-08-05", planned_duration=120)
    with pytest.raises(ValueError, match="Weekly limit"):
        move_card("C2", "Scheduled")
    conn.close()

# Test 6: Completed without proper verify facts cannot become Verified
def test_verify_gate_must_pass():
    conn = get_db()
    _add_card(conn, "T", state="Completed", result="done", proof_location="/proof",
              desired_result_made=0, proof_exists=0, proof_stored=0, required_action_remains=1)
    with pytest.raises(ValueError, match="Completion gate"):
        move_card("T", "Verified")
    conn.execute("UPDATE commitments SET desired_result_made=1, proof_exists=1, proof_stored=1, required_action_remains=0 WHERE id='T'")
    conn.commit()
    move_card("T", "Verified")  # should now succeed
    conn.close()

# Test 7: one proof row per Verified card
def test_proof_index_unique():
    conn = get_db()
    _add_card(conn, "P", state="Completed", result="done", proof_location="/proof",
              desired_result_made=1, proof_exists=1, proof_stored=1, required_action_remains=0)
    move_card("P", "Verified")
    move_card("P", "Completed", note="rework")
    conn.execute("UPDATE commitments SET desired_result_made=1, proof_exists=1, proof_stored=1, required_action_remains=0 WHERE id='P'")
    conn.commit()
    move_card("P", "Verified")
    proof_count = conn.execute("SELECT COUNT(*) as cnt FROM proof_index WHERE card_id='P'").fetchone()['cnt']
    assert proof_count == 1
    conn.close()

# Test 8: every move creates exactly one log entry
def test_log_entry_count():
    conn = get_db()
    set_capacity(conn, "2026-08-03")
    _add_card(conn, "L", state="Ready", planned_date="2026-08-05", planned_duration=60)
    log_before = conn.execute("SELECT COUNT(*) as cnt FROM log").fetchone()['cnt']
    move_card("L", "Scheduled")
    log_after = conn.execute("SELECT COUNT(*) as cnt FROM log").fetchone()['cnt']
    assert log_after - log_before == 1
    conn.close()

# Test 9: a failed guard changes no data
def test_failed_guard_changes_no_data():
    conn = get_db()
    _add_card(conn, "A1", state="Ready", planned_date=None, planned_duration=60)
    before = dict(conn.execute("SELECT * FROM commitments WHERE id = ?", ("A1",)).fetchone())
    log_before = conn.execute("SELECT COUNT(*) as cnt FROM log").fetchone()['cnt']
    with pytest.raises(ValueError, match="planned_date not set"):
        move_card("A1", "Scheduled")
    after = dict(conn.execute("SELECT * FROM commitments WHERE id = ?", ("A1",)).fetchone())
    log_after = conn.execute("SELECT COUNT(*) as cnt FROM log").fetchone()['cnt']
    assert after == before
    assert log_after == log_before
    conn.close()

# Test 10: regression from Verified blocked if dependents active
def test_verified_regression_blocked():
    conn = get_db()
    _add_card(conn, "V", state="Verified", desired_result_made=1, proof_exists=1, proof_stored=1, required_action_remains=0)
    _add_card(conn, "D", state="Scheduled", planned_date="2026-08-05", planned_duration=60, schedule_status="scheduled")
    conn.execute("INSERT INTO links (from_id, to_id, link_type) VALUES ('V', 'D', 'blocks')")
    conn.commit()
    with pytest.raises(ValueError, match="depend on it"):
        move_card("V", "Canceled")
    conn.close()

# Test 11: init creates database folder
def test_init_creates_database_folder(tmp_path, monkeypatch):
    db_path = tmp_path / "new-folder" / "pes.db"
    monkeypatch.setattr("pes.database.DB_PATH", str(db_path))
    init_db()
    assert db_path.exists()


# --- the log records what happened ------------------------------------------
#
# A record that can be edited afterwards records what someone last decided it
# should say. Nothing in PES writes to the log except the move itself, so
# anything that rewrites it is either a mistake or someone covering a week.
# SQLite enforces this rather than the application, so it holds against a hand
# on the database file and not only against the code paths that were remembered.

def _a_card_with_history(conn, card_id="LG-1"):
    conn.execute(
        "INSERT INTO commitments (id, name, current_state_desc, desired_state_desc, "
        "proof_of_completion, next_physical_action, owner) VALUES "
        "(?, 'logged', 'a', 'b', 'c', 'd', 'kevin')", (card_id,))
    conn.commit()
    move_card(card_id, "Ready")
    return card_id


@pytest.mark.parametrize("statement,refusal", [
    ("UPDATE log SET note='rewritten'", "cannot be rewritten"),
    ("UPDATE log SET state_to='Done'", "cannot be rewritten"),
    ("UPDATE log SET timestamp='1999-01-01'", "cannot be rewritten"),
    ("UPDATE log SET card_id='somebody-else'", "cannot be rewritten"),
    ("DELETE FROM log", "cannot be removed"),
])
def test_the_log_cannot_be_rewritten(statement, refusal):
    conn = get_db()
    _a_card_with_history(conn)
    with pytest.raises(Exception) as refused:
        conn.execute(statement)
    assert refusal in str(refused.value)
    conn.close()


def test_the_log_still_accepts_new_lines():
    """INSERT is deliberately not guarded: appending is what a log is for."""
    conn = get_db()
    card_id = _a_card_with_history(conn)
    before = conn.execute("SELECT COUNT(*) FROM log").fetchone()[0]
    move_card(card_id, "Captured")
    assert conn.execute("SELECT COUNT(*) FROM log").fetchone()[0] == before + 1
    conn.close()


def test_deleting_a_card_leaves_its_history():
    """The log used to cascade, so a delete erased the evidence about the card.

    Nothing else in PES answers what a deleted card did, which is exactly the
    question a deletion invites.
    """
    conn = get_db()
    card_id = _a_card_with_history(conn)
    lines = conn.execute(
        "SELECT COUNT(*) FROM log WHERE card_id=?", (card_id,)).fetchone()[0]
    assert lines > 0
    conn.execute("DELETE FROM commitments WHERE id=?", (card_id,))
    conn.commit()
    assert conn.execute(
        "SELECT COUNT(*) FROM log WHERE card_id=?", (card_id,)).fetchone()[0] == lines
    conn.close()


def test_maintenance_can_clear_the_log_but_has_to_say_so():
    from pes.database import rewriting_the_log
    conn = get_db()
    card_id = _a_card_with_history(conn)

    for no_reason in (None, "", "   "):
        with pytest.raises(ValueError, match="stated reason"):
            with rewriting_the_log(conn, no_reason):
                pass

    with rewriting_the_log(conn, "clearing a scratch database"):
        conn.execute("DELETE FROM log")
    conn.commit()
    assert conn.execute("SELECT COUNT(*) FROM log").fetchone()[0] == 0

    # and the guard is back. A BEFORE DELETE trigger never fires on nothing, so
    # the probe needs a line to delete.
    move_card(card_id, "Captured")
    with pytest.raises(Exception, match="cannot be removed"):
        conn.execute("DELETE FROM log")
    conn.close()


def test_a_failure_inside_maintenance_does_not_leave_the_log_open():
    """A rollback must take the permission with it, not the guard.

    The first version of this dropped the triggers and recreated them in a
    finally. SQLite commits a DROP TRIGGER outside the caller's transaction
    while the recreate lands inside it, so one rollback left the log
    permanently unguarded. The permission is a row instead, written in the
    caller's own transaction, and the triggers never leave the schema.
    """
    from pes.database import rewriting_the_log
    conn = get_db()
    card_id = _a_card_with_history(conn)
    guards = lambda: conn.execute(
        "SELECT COUNT(*) FROM sqlite_master WHERE type='trigger' AND "
        "name LIKE 'log_is_append_only%'").fetchone()[0]
    assert guards() == 2

    with pytest.raises(RuntimeError):
        with rewriting_the_log(conn, "a repair that goes wrong"):
            assert guards() == 2, "the guards must stay in the schema throughout"
            conn.execute("DELETE FROM log")
            raise RuntimeError("the repair failed half way")
    conn.rollback()

    assert guards() == 2
    assert conn.execute("SELECT COUNT(*) FROM log_maintenance").fetchone()[0] == 0
    with pytest.raises(Exception, match="cannot be removed"):
        conn.execute("DELETE FROM log")
    conn.close()


def test_init_closes_maintenance_a_dead_process_left_open():
    """The one window left: a crash between committing the permission and
    clearing it. `pes init` closes it, which is also what every other command
    runs first."""
    conn = get_db()
    _a_card_with_history(conn)
    conn.execute("INSERT INTO log_maintenance(reason) VALUES ('a process that died')")
    conn.commit()
    conn.execute("DELETE FROM log")       # permitted while that row stands
    conn.commit()
    conn.close()

    init_db()

    conn = get_db()
    assert conn.execute("SELECT COUNT(*) FROM log_maintenance").fetchone()[0] == 0
    _a_card_with_history(conn, "LG-2")
    with pytest.raises(Exception, match="cannot be removed"):
        conn.execute("DELETE FROM log")
    conn.close()


def test_an_older_database_keeps_every_line_through_the_migration(tmp_path, monkeypatch):
    """A database written before the log was protected must not lose a line.

    The cascade cannot be dropped in place, so the table is rebuilt; this is the
    test that the rebuild carries ids, timestamps and orphaned lines across
    rather than quietly starting a fresh log.
    """
    import sqlite3
    db_path = tmp_path / "older" / "pes.db"
    db_path.parent.mkdir(parents=True)
    old = sqlite3.connect(str(db_path))
    old.executescript("""
        CREATE TABLE commitments (id TEXT PRIMARY KEY, name TEXT NOT NULL, state TEXT);
        CREATE TABLE log (
            id INTEGER PRIMARY KEY AUTOINCREMENT, card_id TEXT NOT NULL,
            timestamp TEXT NOT NULL DEFAULT (datetime('now')),
            state_from TEXT, state_to TEXT NOT NULL, note TEXT,
            actual_start TEXT, actual_end TEXT,
            FOREIGN KEY (card_id) REFERENCES commitments(id) ON DELETE CASCADE);
    """)
    old.execute("INSERT INTO commitments VALUES ('OLD-1', 'an old card', 'Done')")
    old.execute("INSERT INTO log(card_id,timestamp,state_from,state_to,note) VALUES "
                "('OLD-1','2026-01-01T09:00:00','Captured','Ready','the first line')")
    # a line whose card is already gone: it is still what the record says
    old.execute("INSERT INTO log(card_id,timestamp,state_from,state_to,note) VALUES "
                "('GONE-9','2025-06-01T09:00:00','Captured','Ready','a card long deleted')")
    old.commit()
    before = [tuple(row) for row in old.execute(
        "SELECT id,card_id,timestamp,state_from,state_to,note FROM log ORDER BY id")]
    old.close()

    monkeypatch.setattr("pes.database.DB_PATH", str(db_path))
    monkeypatch.setattr("pes.database.get_db_path", lambda: str(db_path))
    init_db()

    conn = get_db()
    after = [tuple(row) for row in conn.execute(
        "SELECT id,card_id,timestamp,state_from,state_to,note FROM log ORDER BY id")]
    assert after == before, "the rebuild changed the record"
    table = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='log'").fetchone()[0]
    assert "REFERENCES commitments" not in table
    with pytest.raises(Exception, match="cannot be removed"):
        conn.execute("DELETE FROM log WHERE card_id='OLD-1'")
    conn.close()

    init_db()  # idempotent: a second run must not rebuild or duplicate anything
    conn = get_db()
    assert [tuple(row) for row in conn.execute(
        "SELECT id,card_id,timestamp,state_from,state_to,note FROM log ORDER BY id")] == before
    assert conn.execute(
        "SELECT COUNT(*) FROM sqlite_master WHERE type='trigger'").fetchone()[0] == 2
    conn.close()


# --- blocking work that has not started -------------------------------------
#
# What you are waiting on usually goes quiet before the day you planned to do
# the work, not in the middle of it. Blocked used to be reachable only from
# Active, so a vendor who stopped replying on Monday meant sending Thursday's
# card back to Ready, which lost the day it was planned for and left no record
# of what it was waiting on.

def _scheduled_card(conn, card_id="BK-1", week="2026-12-14", minutes=30, **columns):
    extra = "".join(f", {name}" for name in columns)
    marks = "".join(", ?" for _ in columns)
    conn.execute(
        f"INSERT INTO commitments (id, name, current_state_desc, desired_state_desc, "
        f"proof_of_completion, next_physical_action, owner, planned_date, "
        f"planned_duration{extra}) VALUES (?, 'blocked work', 'a', 'b', 'c', 'd', "
        f"'kevin', ?, ?{marks})",
        (card_id, week, minutes, *columns.values()))
    set_capacity(conn, week)
    conn.commit()
    move_card(card_id, "Ready")
    move_card(card_id, "Scheduled")
    return card_id


def test_scheduled_work_can_be_blocked_before_it_starts():
    conn = get_db()
    card_id = _scheduled_card(conn)
    move_card(card_id, "Blocked", block_reason="the vendor has not replied",
              waiting_for="the vendor", review_date="2026-12-18")
    card = conn.execute(
        "SELECT state, planned_date, block_reason, waiting_for, review_date "
        "FROM commitments WHERE id=?", (card_id,)).fetchone()
    assert card["state"] == "Blocked"
    assert card["planned_date"] == "2026-12-14", "the planned day survives the block"
    assert card["block_reason"] == "the vendor has not replied"
    assert card["waiting_for"] == "the vendor"
    assert card["review_date"] == "2026-12-18"
    conn.close()


@pytest.mark.parametrize("missing,refusal", [
    ("block_reason", "block_reason required"),
    ("review_date", "review_date required"),
    ("waiting_for", "waiting_for required"),
])
def test_blocking_scheduled_work_still_asks_for_everything(missing, refusal):
    """The new route in does not weaken the gate at the end of it."""
    conn = get_db()
    card_id = _scheduled_card(conn)
    facts = {"block_reason": "the vendor has not replied",
             "waiting_for": "the vendor", "review_date": "2026-12-18"}
    del facts[missing]
    with pytest.raises(ValueError, match=refusal):
        move_card(card_id, "Blocked", **facts)
    assert conn.execute(
        "SELECT state FROM commitments WHERE id=?", (card_id,)).fetchone()[0] == "Scheduled"
    conn.close()


def test_blocking_high_stakes_scheduled_work_needs_a_fallback():
    conn = get_db()
    # High-stakes work cannot reach Ready without a fallback either, so the card
    # is built with one and then has it taken away: this is the block gate being
    # tested, not the ready gate.
    card_id = _scheduled_card(conn, priority=90, fallback_action="push the deadline a week")
    conn.execute("UPDATE commitments SET fallback_action=NULL WHERE id=?", (card_id,))
    conn.commit()
    facts = {"block_reason": "r", "waiting_for": "w", "review_date": "2026-12-18"}
    with pytest.raises(ValueError, match="fallback_action required"):
        move_card(card_id, "Blocked", **facts)
    assert conn.execute(
        "SELECT state FROM commitments WHERE id=?", (card_id,)).fetchone()[0] == "Scheduled"
    move_card(card_id, "Blocked", fallback_action="push the deadline a week", **facts)
    assert conn.execute(
        "SELECT state FROM commitments WHERE id=?", (card_id,)).fetchone()[0] == "Blocked"
    conn.close()


@pytest.mark.parametrize("state", ["Captured", "Ready"])
def test_work_that_has_not_been_scheduled_still_cannot_be_blocked(state):
    """Only work with a day on it can stall: there is nothing yet to wait on."""
    conn = get_db()
    conn.execute(
        "INSERT INTO commitments (id, name, current_state_desc, desired_state_desc, "
        "proof_of_completion, next_physical_action, owner) VALUES "
        "('BK-2', 'not scheduled', 'a', 'b', 'c', 'd', 'kevin')")
    conn.commit()
    if state == "Ready":
        move_card("BK-2", "Ready")
    with pytest.raises(ValueError, match="Invalid transition"):
        move_card("BK-2", "Blocked", block_reason="r", waiting_for="w",
                  review_date="2026-12-18")
    conn.close()


def test_blocked_scheduled_work_keeps_holding_the_weeks_minutes():
    """Documents what blocking does to the plan, because it is easy to assume
    otherwise.

    A blocked card keeps schedule_status 'scheduled', so its minutes stay spent
    until it is unblocked. That is what Active -> Blocked has always done and
    this route behaves the same; whether a card waiting on someone else should
    go on holding the week is a planning decision, not a gate, and nothing here
    decides it.
    """
    conn = get_db()
    week = "2026-12-14"
    card_id = _scheduled_card(conn, "BK-3", week=week, minutes=90)
    set_capacity(conn, week, total=40, fixed=36, meals=2, recovery=0)  # 2h of work
    conn.execute("UPDATE capacity SET schedule_limit=2.0 WHERE week_of=?", (week,))
    conn.commit()
    move_card(card_id, "Blocked", block_reason="r", waiting_for="w",
              review_date="2026-12-18")
    spent = lambda: conn.execute(
        "SELECT COALESCE(SUM(planned_duration),0) FROM commitments "
        "WHERE schedule_status='scheduled'").fetchone()[0]
    assert spent() == 90, "a blocked card still holds the time it was given"

    conn.execute(
        "INSERT INTO commitments (id, name, current_state_desc, desired_state_desc, "
        "proof_of_completion, next_physical_action, owner, planned_date, planned_duration) "
        "VALUES ('BK-4', 'other work', 'a', 'b', 'c', 'd', 'kevin', ?, 45)", (week,))
    conn.commit()
    move_card("BK-4", "Ready")
    with pytest.raises(ValueError, match="exceeded"):
        move_card("BK-4", "Scheduled")

    move_card(card_id, "Ready")          # unblocking gives the minutes back
    assert spent() == 0
    move_card("BK-4", "Scheduled")
    conn.close()
