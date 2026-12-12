"""Separation of duties on Paths B and C, not only on Path A.

Path A enforces it in the state machine. Paths B and C reach Verified by their own
routes — a Temporal activity and a Camunda projection — and each used to write
proof_index with verified=1 and no record of who certified anything. Both now call
the one gate in pes.engine.constraint_engine, so the threshold is declared once.

The Temporal activities here are called directly. They are plain functions under
@activity.defn, so the enforcement point is testable without a Temporal server,
which this environment has no route to.
"""
import pytest
from temporalio.exceptions import ApplicationError

from pes import database
from pes.camunda.services import completion_gate, project_state
from pes.database import get_db, init_db
from pes.engine.constraint_engine import HIGH_PRIORITY, is_high_stakes
from pes.temporal import activities
from pes.temporal.models import CommitmentState, ProjectionEvent


@pytest.fixture(autouse=True)
def isolated_db(tmp_path, monkeypatch):
    path = str(tmp_path / "sod-paths.db")
    monkeypatch.setattr(database, "DB_PATH", path)
    monkeypatch.setattr(activities.database, "DB_PATH", path, raising=False)
    init_db()


def proof_row(card_id):
    conn = get_db()
    try:
        return conn.execute("SELECT * FROM proof_index WHERE card_id=?", (card_id,)).fetchone()
    finally:
        conn.close()


def card_row(card_id):
    conn = get_db()
    try:
        return conn.execute("SELECT * FROM commitments WHERE id=?", (card_id,)).fetchone()
    finally:
        conn.close()


# --- Path C: the Camunda projection that applies the move ---------------------

def variables(card_id, **over):
    data = {"card_id": card_id, "name": f"Card {card_id}", "owner": "user",
            "priority": 0, "risk_level": "Low", "result": "did it",
            "proof_location": "/proof/out.txt", "desired_result_made": True,
            "proof_exists": True, "proof_stored": True,
            "required_action_remains": False}
    data.update(over)
    return data


def to_completed(card_id, *, owner="user", priority=0, risk="Low"):
    project_state("%s-v1" % card_id, "instance-%s" % card_id,
                  variables(card_id, pes_state="Completed", projection_version=1,
                            owner=owner, priority=priority, risk_level=risk))


def verify_c(card_id, *, version=2, **over):
    return project_state("%s-v%d" % (card_id, version), "instance-%s" % card_id,
                         variables(card_id, pes_state="Verified",
                                   projection_version=version, **over))


def test_path_c_ordinary_work_verifies_with_no_verifier_named():
    to_completed("LOW")
    assert verify_c("LOW")["pes_state"] == "Verified"
    assert proof_row("LOW")["verified"] == 1
    assert proof_row("LOW")["verified_by"] is None


@pytest.mark.parametrize("priority,risk", [(HIGH_PRIORITY, "Low"), (0, "High")])
def test_path_c_high_stakes_work_cannot_be_verified_anonymously(priority, risk):
    to_completed("HOT", owner="user", priority=priority, risk=risk)
    with pytest.raises(ValueError, match="Separation of duties"):
        verify_c("HOT", priority=priority, risk_level=risk)
    assert card_row("HOT")["state"] == "Completed", "the refused move left no trace"
    assert proof_row("HOT") is None


def test_path_c_independent_verifier_passes_and_is_recorded():
    to_completed("HOT", owner="kevin", priority=95)
    verify_c("HOT", owner="kevin", priority=95, verified_by="reviewer")
    row = proof_row("HOT")
    assert row["verified_by"] == "reviewer"
    assert row["self_verify_reason"] is None
    assert card_row("HOT")["state"] == "Verified"


def test_path_c_owner_cannot_silently_self_verify_high_stakes_work():
    to_completed("HOT", owner="kevin", priority=95)
    with pytest.raises(ValueError, match="cannot self-verify"):
        verify_c("HOT", owner="kevin", priority=95, verified_by="kevin")
    assert card_row("HOT")["state"] == "Completed"


def test_path_c_self_verification_with_a_reason_passes_and_the_waiver_is_kept():
    to_completed("HOT", owner="kevin", priority=95)
    verify_c("HOT", owner="kevin", priority=95, verified_by="kevin",
             self_verify_reason="sole operator, reviewed against the proof file")
    row = proof_row("HOT")
    assert row["verified_by"] == "kevin"
    assert row["self_verify_reason"] == "sole operator, reviewed against the proof file"


def test_path_c_a_card_projected_straight_to_verified_is_gated_too():
    """There is no prior row to read the stakes from, so the gate reads the payload."""
    with pytest.raises(ValueError, match="Separation of duties"):
        project_state("NEW-v1", "instance-NEW",
                      variables("NEW", pes_state="Verified", projection_version=1,
                                owner="kevin", priority=95))
    assert card_row("NEW") is None, "the insert rolled back with the refusal"


def test_path_c_verifying_an_already_verified_card_is_not_re_gated():
    """Replaying the same projection must stay idempotent, not start refusing."""
    to_completed("HOT", owner="kevin", priority=95)
    verify_c("HOT", owner="kevin", priority=95, verified_by="reviewer")
    again = verify_c("HOT", version=3, owner="kevin", priority=95, verified_by="reviewer")
    assert again["pes_state"] == "Verified"


# --- Path C: the decision service answers the same question -------------------

def test_the_decision_service_reports_the_same_refusal_without_raising():
    facts = {"desired_result_made": True, "proof_exists": True, "proof_stored": True,
             "required_action_remains": False,
             "card_id": "HOT", "owner": "kevin", "priority": 95, "risk_level": "Low"}
    out = completion_gate(facts)
    assert out["completion_passed"] is False
    assert "Separation of duties" in out["completion_reason"]
    assert completion_gate({**facts, "verified_by": "reviewer"})["completion_passed"] is True
    assert completion_gate({**facts, "verified_by": "kevin"})["completion_passed"] is False
    assert completion_gate({**facts, "verified_by": "kevin",
                            "self_verify_reason": "sole operator"})["completion_passed"] is True


def test_the_decision_service_still_answers_without_the_card_fields():
    """A caller that only has the four completion facts keeps its old answer."""
    facts = {"desired_result_made": True, "proof_exists": True, "proof_stored": True,
             "required_action_remains": False}
    assert completion_gate(facts) == {"completion_passed": True, "completion_reason": "verified"}
    assert completion_gate({**facts, "proof_stored": False}) == {
        "completion_passed": False, "completion_reason": "completion evidence is incomplete"}


# --- Path B: the Temporal activity that makes the proof -----------------------

def state(card_id, *, owner="user", priority=0, risk="Low", **over):
    s = CommitmentState(card_id=card_id, name=f"Card {card_id}", state="Completed",
                        owner=owner, priority=priority, risk_level=risk,
                        result="did it", proof_location="/proof/out.txt",
                        desired_result_made=True, proof_exists=True,
                        proof_stored=True, required_action_remains=False)
    for key, value in over.items():
        setattr(s, key, value)
    return s


def commitment(card_id, *, owner="user", priority=0, risk="Low"):
    """proof_index references commitments, so the card must exist."""
    conn = get_db()
    conn.execute(
        "INSERT INTO commitments(id,name,level,state,owner,priority,risk_level,"
        "current_state_desc,desired_state_desc,proof_of_completion,next_physical_action)"
        " VALUES (?,?,'Task','Completed',?,?,?,'not started','done','proof','act')",
        (card_id, f"Card {card_id}", owner, priority, risk))
    conn.commit(); conn.close()


def test_path_b_ordinary_work_stores_proof_with_no_verifier():
    commitment("LOW")
    assert activities.store_proof(state("LOW")) == "/proof/out.txt"
    assert proof_row("LOW")["verified_by"] is None


@pytest.mark.parametrize("priority,risk", [(HIGH_PRIORITY, "Low"), (0, "High")])
def test_path_b_high_stakes_work_cannot_be_verified_anonymously(priority, risk):
    commitment("HOT", priority=priority, risk=risk)
    with pytest.raises(ApplicationError) as caught:
        activities.store_proof(state("HOT", priority=priority, risk=risk))
    assert "Separation of duties" in str(caught.value)
    assert caught.value.non_retryable, "no retry will supply a verifier"
    assert proof_row("HOT") is None, "no proof was written"


def test_path_b_independent_verifier_passes_and_is_recorded():
    commitment("HOT", owner="kevin", priority=95)
    activities.store_proof(state("HOT", owner="kevin", priority=95, verified_by="reviewer"))
    row = proof_row("HOT")
    assert row["verified_by"] == "reviewer" and row["self_verify_reason"] is None


def test_path_b_owner_cannot_silently_self_verify_high_stakes_work():
    commitment("HOT", owner="kevin", priority=95)
    with pytest.raises(ApplicationError, match="cannot self-verify"):
        activities.store_proof(state("HOT", owner="kevin", priority=95, verified_by="kevin"))
    assert proof_row("HOT") is None


def test_path_b_self_verification_with_a_reason_passes_and_the_waiver_is_kept():
    commitment("HOT", owner="kevin", priority=95)
    activities.store_proof(state("HOT", owner="kevin", priority=95, verified_by="kevin",
                                 self_verify_reason="sole operator, checked the proof file"))
    row = proof_row("HOT")
    assert row["verified_by"] == "kevin"
    assert row["self_verify_reason"] == "sole operator, checked the proof file"


def test_path_b_a_rebuilt_projection_does_not_lose_who_certified_the_work():
    """project_event replays an already-gated event; it must carry the record."""
    commitment("HOT", owner="kevin", priority=95)
    verified = state("HOT", owner="kevin", priority=95, state="Verified",
                     verified_by="reviewer")
    activities.project_event(ProjectionEvent(
        event_id="HOT:verify:1", workflow_id="temporal/HOT", version=1,
        state=verified, state_from="Completed", action="verify"))
    row = proof_row("HOT")
    assert row["verified"] == 1 and row["verified_by"] == "reviewer"


def test_path_b_the_verify_command_carries_the_two_fields_to_the_activity():
    """The workflow itself needs a Temporal server, so this reads the branch."""
    from pathlib import Path
    import pes.temporal.workflow as wf
    source = Path(wf.__file__).read_text(encoding="utf-8")
    branch = source[source.index('if action == "verify":'):source.index('if action == "done":')]
    # Only the statements: a comment naming store_proof would otherwise decide the
    # ordering check below instead of the code doing so.
    code = "\n".join(line for line in branch.splitlines()
                     if not line.lstrip().startswith("#"))
    assert "verified_by" in code and "self_verify_reason" in code
    assert "store_proof" in code
    assert code.index("verified_by") < code.index("store_proof"), \
        "the fields must be on the state before the gating activity runs"


# --- one threshold, three paths ----------------------------------------------

def test_all_three_paths_read_the_same_threshold():
    hot = {"id": "HOT", "owner": "kevin", "priority": HIGH_PRIORITY, "risk_level": "Low"}
    cold = {**hot, "priority": HIGH_PRIORITY - 1}
    assert is_high_stakes(hot) and not is_high_stakes(cold)
    for module in ("pes/engine/state_machine.py", "pes/camunda/services.py",
                   "pes/temporal/activities.py"):
        from pathlib import Path
        text = (Path(database.__file__).resolve().parent.parent / module).read_text(encoding="utf-8")
        assert "guard_separation_of_duties" in text, module
        assert "HIGH_PRIORITY" not in text, "%s restates the threshold" % module
