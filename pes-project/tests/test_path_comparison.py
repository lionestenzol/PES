import pytest

from pes import database
from pes.database import get_db, init_db, rewriting_the_log
from pes.engine.state_machine import VALID_TRANSITIONS as PATH_A_TRANSITIONS
from pes.temporal.models import VALID_TRANSITIONS as PATH_B_TRANSITIONS
from tests import test_path_a as path_a
from tests import test_path_b as path_b


@pytest.fixture(autouse=True)
def isolated_comparison_db(tmp_path, monkeypatch):
    db_path = tmp_path / "comparison" / "pes.db"
    monkeypatch.setattr(database, "DB_PATH", str(db_path))
    init_db()


def reset_control_store():
    conn = get_db()
    conn.execute("PRAGMA foreign_keys=OFF")
    # The log is append-only in SQLite itself, so clearing a scratch database
    # between phases of one test has to say that is what it is doing. The guards
    # go back on when the block ends.
    with rewriting_the_log(conn, "clearing a scratch database between test phases"):
        conn.execute("DELETE FROM log")
    for table in (
        "links", "proof_index", "projection_events",
        "schedule_reservations", "active_lock", "review_runs",
        "commitments", "capacity", "inbox",
    ):
        conn.execute(f"DELETE FROM {table}")
    conn.commit()
    conn.close()


PAIRS = [
    ("AT-001", path_a.test_at_001_all_new_input_enters_one_inbox,
     path_b.test_path_b_at_001_all_new_input_enters_one_inbox),
    ("AT-002", path_a.test_at_002_controlled_commitment_has_one_unique_card_id,
     path_b.test_path_b_at_002_each_commitment_has_unique_workflow_id),
    ("AT-003", path_a.test_at_003_ready_requires_all_four_front_fields,
     path_b.test_path_b_at_003_ready_requires_four_front_fields),
    ("AT-004", path_a.test_at_004_only_one_card_can_be_active,
     path_b.test_path_b_at_004_no_more_than_one_active),
    ("AT-005", path_a.test_at_005_scheduled_cards_count_against_week_capacity,
     path_b.test_path_b_at_005_scheduled_cards_count_against_capacity),
    ("AT-006", path_a.test_at_006_planned_work_cannot_exceed_seventy_percent_limit,
     path_b.test_path_b_at_006_planning_stays_within_seventy_percent),
    ("AT-007", path_a.test_at_007_blocked_card_requires_review_date,
     path_b.test_path_b_at_007_blocked_card_has_review_date),
    ("AT-008", path_a.test_at_008_high_priority_or_risk_requires_fallback,
     path_b.test_path_b_at_008_high_priority_or_risk_has_fallback),
    ("AT-009", path_a.test_at_009_done_requires_verified_checked_proof,
     path_b.test_path_b_at_009_done_passed_verified_proof_gate),
    ("AT-010", path_a.test_at_010_each_review_records_a_system_change,
     path_b.test_path_b_at_010_each_review_makes_system_change),
    ("AT-011", path_a.test_at_011_each_mapped_task_links_to_a_card,
     path_b.test_path_b_at_011_each_mapped_task_links_to_card),
    ("AT-012", path_a.test_at_012_each_work_block_makes_a_log_entry,
     path_b.test_path_b_at_012_each_work_block_makes_log_entry),
    ("AT-013", path_a.test_at_013_each_open_card_has_a_valid_state_and_place,
     path_b.test_path_b_at_013_open_card_has_valid_state_and_place),
    ("AT-014", path_a.test_at_014_closed_card_stays_in_records_after_reopen,
     path_b.test_path_b_at_014_closed_card_stays_in_records),
    ("AT-015", path_a.test_at_015_completed_result_has_findable_proof_location,
     path_b.test_path_b_at_015_completed_result_has_findable_proof),
]


@pytest.mark.parametrize("gate,path_a_test,path_b_test", PAIRS, ids=[p[0] for p in PAIRS])
def test_path_a_path_b_acceptance_parity(gate, path_a_test, path_b_test):
    path_a_test()
    reset_control_store()
    path_b_test()


def test_path_a_path_b_transition_laws_are_identical():
    normalized_a = {
        state: frozenset(targets) for state, targets in PATH_A_TRANSITIONS.items()
    }
    normalized_b = {
        state: frozenset(targets) for state, targets in PATH_B_TRANSITIONS.items()
    }
    assert normalized_a == normalized_b


# --- one rule, every path ----------------------------------------------------
#
# A rule that each path writes out for itself is a rule that can drift, and it
# has: the weekly limit was converted in six places and round() disagreed with
# floor() by a minute, so the solver could propose a week the bridge refused.
# The fix each time is the same — the rule goes in pes.engine and each path
# shapes its own refusal from the answer — and the only thing that keeps it
# fixed is a test that fails when a path restates the rule instead of calling
# it. Each row below is one shared rule: the name every path must call, and the
# literals none of them may spell out again. A new shared rule is a new row.

PATH_MODULES = (
    "pes/engine/state_machine.py",
    "pes/camunda/services.py",
    "pes/temporal/activities.py",
)

SHARED_RULES = [
    ("separation of duties", "guard_separation_of_duties", ("HIGH_PRIORITY",)),
    ("unfinished blockers", "unfinished_blockers",
     ("link_type IN ('blocks','requires')",
      "link_type IN ('blocks', 'requires')")),
    # Four places across three paths wrote the same proof_index upsert, and all
    # four overwrote the row, so a card verified twice lost the first verifier's
    # name. verified_by=excluded.verified_by is the part only a verification
    # record writes: Camunda's store_proof files the proof artifact without
    # claiming a verifier, and is allowed to keep its own upsert.
    ("verification record", "record_verification",
     ("verified_by=excluded.verified_by",
      "verified_by = excluded.verified_by")),
]


def _path_module_source(module):
    from pathlib import Path
    root = Path(database.__file__).resolve().parent.parent
    return (root / module).read_text(encoding="utf-8")


@pytest.mark.parametrize("rule,shared_name,restatements", SHARED_RULES,
                         ids=[r[0] for r in SHARED_RULES])
def test_no_path_restates_a_shared_rule(rule, shared_name, restatements):
    callers = [m for m in PATH_MODULES if shared_name in _path_module_source(m)]
    assert callers, f"no path calls {shared_name}; the {rule} rule has no shared home"
    for module in PATH_MODULES:
        source = _path_module_source(module)
        for literal in restatements:
            assert literal not in source, (
                f"{module} restates the {rule} rule ({literal!r}); "
                f"call {shared_name} from pes.engine instead")


def test_the_dependency_rule_is_declared_once():
    from pes.engine import constraint_engine
    assert constraint_engine.FINISHED_STATES == ("Verified", "Done")
    assert constraint_engine.BLOCKING_LINKS == ("blocks", "requires")
    # The guard is now a thin wrapper, so the query it used to carry is gone.
    import inspect
    body = inspect.getsource(constraint_engine._guard_dependencies)
    assert "SELECT" not in body, "_guard_dependencies still carries its own query"
    assert "unfinished_blockers" in body


def test_a_verification_is_recorded_once_and_never_overwritten():
    """Three verifications of one card keep three rows, oldest first.

    proof_index answers "who certified this card now" and is what `pes proof`
    reads, so it is still a single row per card. The trail behind it is what
    makes the separation-of-duties gate worth having: without it, a card
    re-verified by its owner is indistinguishable from one independently
    reviewed, because the reviewer's name was overwritten.
    """
    from pes.engine.constraint_engine import record_verification
    reset_control_store()
    conn = get_db()
    conn.execute("DELETE FROM proof_history")
    conn.execute(
        "INSERT INTO commitments (id, name, state, owner) VALUES ('AT-PH', 'proof trail', 'Completed', 'kevin')")
    for who, result in (("reviewer-1", "first pass"),
                        ("reviewer-2", "second pass"),
                        ("reviewer-1", "third pass")):
        record_verification(conn, "AT-PH", result, "/proof/at-ph.pdf",
                            f"2026-12-14T0{len(result)}:00:00",
                            verified_by=who, recorded_by="test")
    conn.commit()

    trail = conn.execute(
        "SELECT verified_by, result FROM proof_history WHERE card_id='AT-PH' ORDER BY id"
    ).fetchall()
    assert [tuple(row) for row in trail] == [
        ("reviewer-1", "first pass"),
        ("reviewer-2", "second pass"),
        ("reviewer-1", "third pass"),
    ]

    current = conn.execute(
        "SELECT verified_by, result FROM proof_index WHERE card_id='AT-PH'").fetchall()
    assert len(current) == 1, "proof_index stays one row per card"
    assert tuple(current[0]) == ("reviewer-1", "third pass")

    # The trail is evidence about the card, so deleting the card must not take
    # it: commitments cascades, and proof_history deliberately has no key into it.
    conn.execute("DELETE FROM commitments WHERE id='AT-PH'")
    conn.commit()
    assert conn.execute(
        "SELECT COUNT(*) FROM proof_history WHERE card_id='AT-PH'").fetchone()[0] == 3
    conn.close()


@pytest.mark.parametrize("argv,expected", [
    (["card", "move", "AT-EX", "--to", "done"], "Invalid transition"),
    (["card", "move", "NO-SUCH-CARD", "--to", "ready"], "not found"),
    (["start", "AT-EX"], "Invalid transition"),
    (["done", "AT-EX"], "Invalid transition"),
    (["card", "move", "AT-EX", "--to", "ready"], "fallback_action"),
])
def test_a_refused_command_exits_non_zero(argv, expected, capsys):
    """The exit code has to disagree with the happy path, or scripts cannot read it.

    Every command handler used to catch the gate's refusal, print it, and return
    normally, so `pes card move ... --to done` printed "Error: Invalid
    transition" and exited 0. pes_cli.main already had the handler that prints
    and returns 1; the fix was to stop intercepting it first.
    """
    from pes.pes_cli import main
    reset_control_store()
    conn = get_db()
    conn.execute(
        "INSERT INTO commitments (id, name, state, owner, priority, risk_level, "
        "current_state_desc, desired_state_desc, proof_of_completion, next_physical_action) "
        "VALUES ('AT-EX', 'exit code', 'Captured', 'kevin', 90, 'High', 'a', 'b', 'c', 'd')")
    conn.commit()
    conn.close()

    assert main(argv) == 1
    assert expected in capsys.readouterr().err


def test_a_command_that_works_still_exits_zero():
    from pes.pes_cli import main
    reset_control_store()
    conn = get_db()
    conn.execute(
        "INSERT INTO commitments (id, name, state, owner, current_state_desc, "
        "desired_state_desc, proof_of_completion, next_physical_action) VALUES "
        "('AT-OK', 'exit code', 'Captured', 'kevin', 'a', 'b', 'c', 'd')")
    conn.commit()
    conn.close()
    assert main(["card", "move", "AT-OK", "--to", "ready"]) == 0


def test_one_verification_leaves_one_signature_on_every_path():
    """A card verified once must have one row in the trail, whatever path ran it.

    The trail counts certifications, so anything that replays a verification
    must not add to it. Three things replay one: the move on to Done carries the
    same proof, Camunda's projection runs again for that move, and a Temporal
    rebuild replays its whole event log. Each of those calls
    refresh_verification, which writes the current answer only; the write that
    certifies calls record_verification.
    """
    from pes.camunda import services as camunda_services
    from pes.temporal import activities as temporal_activities
    from pes.temporal.models import CommitmentState, ProjectionEvent
    reset_control_store()
    conn = get_db()
    conn.execute("DELETE FROM proof_history")
    conn.execute("DELETE FROM camunda_instances")
    conn.execute("INSERT INTO pes_users (user_id, role, active) VALUES ('reviewer','verifier',1)")
    for card_id, workflow_id in (("AT-C1", None), ("AT-B1", "wf-at-b1")):
        conn.execute(
            "INSERT INTO commitments (id, name, current_state_desc, desired_state_desc, "
            "proof_of_completion, next_physical_action, owner, priority, risk_level, state, "
            "result, proof_location, desired_result_made, proof_exists, proof_stored, "
            "required_action_remains, projection_version, workflow_id) VALUES "
            "(?, 'trail', 'a', 'b', 'c', 'd', 'kevin', 90, 'High', 'Completed', 'r', '/p', "
            "1, 1, 1, 0, 1, ?)", (card_id, workflow_id))
    conn.commit()
    conn.close()

    # Path C: the certifying projection, the move on to Done, then a stale replay.
    for index, (state, version) in enumerate([("Verified", 5), ("Done", 6), ("Done", 6)]):
        camunda_services.project_state(
            f"at-ck{index}", "proc",
            {"card_id": "AT-C1", "pes_state": state, "projection_version": version,
             "result": "r", "proof_location": "/p", "verified_by": "reviewer"})

    # Path B: store_proof certifies, then both events project, then a rebuild
    # replays both of them.
    def state_at(state):
        return CommitmentState(
            card_id="AT-B1", name="trail", current_state_desc="a", desired_state_desc="b",
            proof_of_completion="c", next_physical_action="d", owner="kevin", priority=90,
            risk_level="High", state=state, result="r", proof_location="/p",
            desired_result_made=True, proof_exists=True, proof_stored=True,
            required_action_remains=False, verified_by="reviewer")
    temporal_activities.store_proof(state_at("Completed"))
    events = [("Verified", 1, "Completed"), ("Done", 2, "Verified")]
    for _pass in range(2):
        for index, (state, version, came_from) in enumerate(events):
            temporal_activities.project_event(ProjectionEvent(
                event_id=f"at-ev{index}", workflow_id="wf-at-b1", version=version,
                action="move", accepted=True, state=state_at(state), state_from=came_from))

    conn = get_db()
    signatures = dict(conn.execute(
        "SELECT card_id, COUNT(*) FROM proof_history GROUP BY card_id").fetchall())
    conn.close()
    assert signatures == {"AT-C1": 1, "AT-B1": 1}, (
        f"one verification each, but the trail holds {signatures}")
