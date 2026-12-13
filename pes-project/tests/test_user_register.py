"""The register the verify gate reads belongs to core, not to Path C.

The separation-of-duties gate lives in ``engine/constraint_engine`` and every path
passes through it, but the only command that could write ``pes_users`` was
`pes path-c user`. A single operator on Path A therefore met a gate with no
command to satisfy it — the same shape as `pes card move --to verified` having no
`--verified-by`. These tests hold the register in core and keep Path C working
through it rather than owning it.
"""
import argparse

import pytest

from pes import database
from pes.database import get_db, init_db
from pes.commands import user as user_cmd
from pes.engine.constraint_engine import PES_ROLES, VERIFY_ROLES
from pes.engine.state_machine import move_card
from pes.users import authorize_user, deactivate_user, list_users, register_user


@pytest.fixture(autouse=True)
def isolated_db(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_PATH", str(tmp_path / "users.db"))
    init_db()


def run(action, user_id=None, role=None):
    user_cmd.handle(argparse.Namespace(user_action=action, user_id=user_id, role=role))


# -------------------------------------------------- the register is reachable

def test_core_can_register_a_verifier_without_path_c():
    run("add", "checker", "verifier")
    assert list_users() == [{"user_id": "checker", "role": "verifier", "active": True}]


@pytest.mark.parametrize("role", sorted(PES_ROLES))
def test_every_declared_role_can_be_registered_from_core(role):
    run("add", "someone", role)
    assert list_users()[0]["role"] == role


def test_a_role_outside_the_vocabulary_is_refused():
    with pytest.raises(ValueError, match="invalid PES role"):
        register_user("someone", "auditor")


def test_an_empty_user_id_is_refused():
    with pytest.raises(ValueError, match="user_id is required"):
        register_user("   ", "verifier")


def test_registering_again_moves_the_role_and_reactivates():
    register_user("kevin", "worker")
    deactivate_user("kevin")
    register_user("kevin", "verifier")
    assert list_users() == [{"user_id": "kevin", "role": "verifier", "active": True}]


def test_deactivating_keeps_the_row_so_history_still_reads():
    register_user("kevin", "verifier")
    deactivate_user("kevin")
    assert list_users() == [{"user_id": "kevin", "role": "verifier", "active": False}]


def test_deactivating_someone_unknown_is_an_error_not_a_silent_pass():
    with pytest.raises(ValueError, match="not on the PES register"):
        deactivate_user("ghost")


# ------------------------------------- the gate it exists to satisfy is usable

def completed(card_id, *, owner="user", priority=0, risk="Low"):
    """A card sitting in Completed with its verify facts already satisfied."""
    conn = get_db()
    conn.execute(
        "INSERT INTO commitments(id,name,level,state,owner,priority,risk_level,"
        "current_state_desc,desired_state_desc,proof_of_completion,next_physical_action,"
        "result,proof_location,desired_result_made,proof_exists,proof_stored,"
        "required_action_remains,fallback_action) "
        "VALUES (?,?,'Task','Completed',?,?,?,'not started','done','proof','act',"
        "'did it','/proof/out.txt',1,1,1,0,'fall back')",
        (card_id, f"Card {card_id}", owner, priority, risk))
    conn.commit(); conn.close()


def test_a_verifier_registered_from_core_can_certify_high_stakes_work():
    run("add", "checker", "verifier")
    completed("HOT", owner="kevin", priority=95)
    move_card("HOT", "Verified", verified_by="checker")
    conn = get_db()
    try:
        assert conn.execute("SELECT state FROM commitments WHERE id='HOT'").fetchone()[0] == "Verified"
    finally:
        conn.close()


def test_a_worker_registered_from_core_still_cannot_certify():
    run("add", "hands", "worker")
    completed("HOT2", owner="kevin", priority=95)
    with pytest.raises(ValueError) as caught:
        move_card("HOT2", "Verified", verified_by="hands")
    assert "does not certify work" in str(caught.value)


def test_the_refusal_now_names_a_command_core_actually_has():
    """It used to say `pes path-c user`, a command the single-operator path lacks."""
    run("add", "hands", "worker")
    completed("HOT3", owner="kevin", priority=95)
    with pytest.raises(ValueError) as caught:
        move_card("HOT3", "Verified", verified_by="hands")
    message = str(caught.value)
    assert "pes user add" in message
    assert "path-c" not in message
    for role in VERIFY_ROLES:
        assert role in message


def test_a_deactivated_verifier_cannot_certify():
    run("add", "checker", "verifier")
    run("deactivate", "checker")
    completed("HOT4", owner="kevin", priority=95)
    with pytest.raises(ValueError, match="not an active PES user"):
        move_card("HOT4", "Verified", verified_by="checker")


# ------------------------------------------- Path C calls it, does not own it

def test_path_c_services_still_expose_the_register():
    """Path C's own imports keep working, so its tests and workers are untouched."""
    from pes.camunda import services
    assert services.register_user is register_user
    assert services.authorize_user is authorize_user


def test_authorize_user_no_longer_speaks_only_camunda():
    ok, why = authorize_user(None)
    assert ok is False
    assert "Camunda" not in why


def test_authorize_user_still_gates_work_roles():
    register_user("hands", "worker")
    assert authorize_user("hands")[0] is True
    register_user("checker", "verifier")
    allowed, why = authorize_user("checker")
    assert allowed is False and "cannot complete PES work tasks" in why
