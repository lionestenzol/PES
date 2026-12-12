"""A role that certifies work, and a registry the verify gate actually reads.

Separation of duties refused an unnamed verifier and recorded a self-verify
waiver, but it trusted whatever name ``verified_by`` carried. Any string got
through, including the name of the person registered to do the work. PES now
has a ``verifier`` role, and the gate checks the name against the registry.

What it does not do is invent an identity system for paths that have none.
Path A takes the verifier's name off the command line and a database written
before Path C existed has no registry at all, so a name PES has never seen is
trusted exactly as it was before. Registering somebody is what makes the claim
checkable, which also means registering a person as a worker is how you forbid
them from signing off on work.
"""
import re
import sqlite3

import pytest

from pes import database
from pes.camunda.services import authorize_user, project_state, register_user
from pes.database import get_db, init_db
from pes.engine.constraint_engine import (
    HIGH_PRIORITY, PES_ROLES, VERIFY_ROLES, WORK_ROLES)
from pes.engine.state_machine import move_card
from pes.temporal import activities
from pes.temporal.models import CommitmentState


@pytest.fixture(autouse=True)
def isolated_db(tmp_path, monkeypatch):
    path = str(tmp_path / "roles.db")
    monkeypatch.setattr(database, "DB_PATH", path)
    monkeypatch.setattr(activities.database, "DB_PATH", path, raising=False)
    init_db()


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


def state(card_id):
    conn = get_db()
    try:
        return conn.execute(
            "SELECT state FROM commitments WHERE id=?", (card_id,)).fetchone()["state"]
    finally:
        conn.close()


def proof_row(card_id):
    conn = get_db()
    try:
        return conn.execute(
            "SELECT * FROM proof_index WHERE card_id=?", (card_id,)).fetchone()
    finally:
        conn.close()


def deactivate(user_id):
    conn = get_db()
    conn.execute("UPDATE pes_users SET active=0 WHERE user_id=?", (user_id,))
    conn.commit(); conn.close()


# --- the vocabulary ----------------------------------------------------------

def test_the_five_roles():
    assert PES_ROLES == {"worker", "verifier", "operator", "model-author", "admin"}


def test_doing_the_work_and_certifying_it_are_separate_roles():
    """The rule itself, read off the two sets.

    A worker works and does not certify. A verifier certifies and is never
    handed work. An admin is in both, which is why an admin verifying their own
    work still owes a recorded reason.
    """
    assert "worker" in WORK_ROLES and "worker" not in VERIFY_ROLES
    assert "verifier" in VERIFY_ROLES and "verifier" not in WORK_ROLES
    assert WORK_ROLES & VERIFY_ROLES == {"admin"}
    assert WORK_ROLES | VERIFY_ROLES | {"model-author"} == PES_ROLES


def test_the_registry_admits_exactly_the_declared_roles():
    """The CHECK constraint and PES_ROLES cannot drift apart unnoticed."""
    conn = get_db()
    try:
        sql = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='pes_users'"
        ).fetchone()["sql"]
    finally:
        conn.close()
    clause = sql.split("CHECK(role IN (")[1].split(")")[0]
    checked = set(re.findall(r"'([a-z-]+)'", clause))
    assert checked == PES_ROLES


@pytest.mark.parametrize("role", sorted(PES_ROLES))
def test_every_declared_role_can_be_registered(role):
    register_user("someone", role)
    conn = get_db()
    try:
        assert conn.execute(
            "SELECT role FROM pes_users WHERE user_id='someone'").fetchone()["role"] == role
    finally:
        conn.close()


def test_a_role_outside_the_vocabulary_is_refused():
    with pytest.raises(ValueError, match="invalid PES role"):
        register_user("someone", "auditor")


def test_a_verifier_is_not_handed_work():
    """Path C's task authorization reads WORK_ROLES, so this needs no new code."""
    register_user("checker", "verifier")
    allowed, reason = authorize_user("checker")
    assert not allowed and "verifier" in reason


# --- Path A: a name PES does not know is trusted, as before -------------------

def test_an_unregistered_verifier_still_passes():
    """No registry entry, no claim to check. This is the pre-existing behaviour."""
    completed("HOT", owner="kevin", priority=95)
    move_card("HOT", "Verified", verified_by="reviewer")
    assert state("HOT") == "Verified"
    assert proof_row("HOT")["verified_by"] == "reviewer"


def test_an_empty_registry_changes_nothing_about_low_stakes_work():
    completed("LOW")
    move_card("LOW", "Verified")
    assert state("LOW") == "Verified"


# --- Path A: a name PES does know is checked ----------------------------------

@pytest.mark.parametrize("role", sorted(VERIFY_ROLES))
def test_a_certifying_role_verifies_high_stakes_work(role):
    register_user("checker", role)
    completed("HOT", owner="kevin", priority=95)
    move_card("HOT", "Verified", verified_by="checker")
    assert state("HOT") == "Verified"
    assert proof_row("HOT")["verified_by"] == "checker"


@pytest.mark.parametrize("role", sorted(PES_ROLES - VERIFY_ROLES))
def test_a_non_certifying_role_cannot_verify_high_stakes_work(role):
    register_user("hands", role)
    completed("HOT", owner="kevin", priority=95)
    with pytest.raises(ValueError, match=f"registered as {role}"):
        move_card("HOT", "Verified", verified_by="hands")
    assert state("HOT") == "Completed", "the refused move left no trace"
    assert proof_row("HOT") is None


def test_the_refusal_says_which_roles_do_certify():
    register_user("hands", "worker")
    completed("HOT", owner="kevin", priority=95)
    with pytest.raises(ValueError) as caught:
        move_card("HOT", "Verified", verified_by="hands")
    message = str(caught.value)
    for role in VERIFY_ROLES:
        assert role in message


def test_a_deactivated_verifier_cannot_certify():
    """Taking someone off the register has to mean something."""
    register_user("checker", "verifier")
    deactivate("checker")
    completed("HOT", owner="kevin", priority=95)
    with pytest.raises(ValueError, match="not an active PES user"):
        move_card("HOT", "Verified", verified_by="checker")
    assert state("HOT") == "Completed"


def test_a_worker_may_still_be_named_on_low_stakes_work():
    """The gate engages on stakes first. Ordinary work is untouched by roles."""
    register_user("hands", "worker")
    completed("LOW", owner="kevin")
    move_card("LOW", "Verified", verified_by="hands")
    assert state("LOW") == "Verified"
    assert proof_row("LOW")["verified_by"] == "hands"


# --- the role check and the self-verify waiver are different questions --------

def test_a_reason_does_not_buy_a_worker_the_right_to_certify():
    """A waiver excuses verifying your own work, not verifying at all."""
    register_user("kevin", "worker")
    completed("HOT", owner="kevin", priority=95)
    with pytest.raises(ValueError, match="registered as worker"):
        move_card("HOT", "Verified", verified_by="kevin",
                  self_verify_reason="sole operator, reviewed against the proof file")
    assert state("HOT") == "Completed"


def test_a_registered_verifier_still_owes_a_reason_for_their_own_work():
    """Holding the role does not make you independent of yourself."""
    register_user("kevin", "verifier")
    completed("HOT", owner="kevin", priority=95)
    with pytest.raises(ValueError, match="cannot self-verify"):
        move_card("HOT", "Verified", verified_by="kevin")
    move_card("HOT", "Verified", verified_by="kevin",
              self_verify_reason="sole operator, reviewed against the proof file")
    row = proof_row("HOT")
    assert row["verified_by"] == "kevin"
    assert row["self_verify_reason"].startswith("sole operator")


# --- the same gate, so the same answer on Paths B and C -----------------------

def test_path_c_refuses_a_worker_as_verifier():
    register_user("hands", "worker")
    base = {"card_id": "HOT", "name": "Card HOT", "owner": "kevin", "priority": 95,
            "risk_level": "Low", "result": "did it", "proof_location": "/proof/out.txt",
            "desired_result_made": True, "proof_exists": True, "proof_stored": True,
            "required_action_remains": False}
    project_state("HOT-v1", "instance-HOT", dict(base, pes_state="Completed",
                                                 projection_version=1))
    with pytest.raises(ValueError, match="registered as worker"):
        project_state("HOT-v2", "instance-HOT",
                      dict(base, pes_state="Verified", projection_version=2,
                           verified_by="hands"))
    assert state("HOT") == "Completed"


def test_path_b_refuses_a_worker_as_verifier():
    from temporalio.exceptions import ApplicationError
    register_user("hands", "worker")
    completed("HOT", owner="kevin", priority=95)
    durable = CommitmentState(
        card_id="HOT", name="Card HOT", state="Completed", owner="kevin",
        priority=95, risk_level="Low", result="did it",
        proof_location="/proof/out.txt", desired_result_made=True,
        proof_exists=True, proof_stored=True, required_action_remains=False,
        verified_by="hands")
    with pytest.raises(ApplicationError, match="registered as worker"):
        activities.store_proof(durable)
    assert proof_row("HOT") is None


# --- an existing registry survives the schema change --------------------------

def test_an_existing_registry_is_migrated_and_keeps_every_role():
    """SQLite cannot alter a CHECK, so the table is rebuilt. Nobody is reassigned."""
    conn = get_db()
    conn.execute("ALTER TABLE pes_users RENAME TO pes_users_old")
    conn.execute("""CREATE TABLE pes_users (
        user_id TEXT PRIMARY KEY,
        role TEXT NOT NULL CHECK(role IN ('worker','operator','model-author','admin')),
        active INTEGER NOT NULL DEFAULT 1,
        created_at TEXT NOT NULL DEFAULT (datetime('now')))""")
    conn.execute("INSERT INTO pes_users(user_id,role,active,created_at) "
                 "VALUES ('hands','worker',1,'2026-01-01'),('boss','admin',0,'2026-01-02')")
    conn.execute("DROP TABLE pes_users_old")
    conn.commit(); conn.close()

    conn = get_db()
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO pes_users(user_id,role) VALUES ('checker','verifier')")
    conn.close()

    init_db()

    register_user("checker", "verifier")
    conn = get_db()
    try:
        rows = {r["user_id"]: (r["role"], r["active"], r["created_at"])
                for r in conn.execute("SELECT * FROM pes_users")}
    finally:
        conn.close()
    assert rows["hands"] == ("worker", 1, "2026-01-01")
    assert rows["boss"] == ("admin", 0, "2026-01-02")
    assert rows["checker"][0] == "verifier"


def test_a_database_with_no_registry_at_all_still_verifies():
    """A pre-Path-C database has no pes_users table. The gate must not crash."""
    conn = get_db()
    conn.execute("DROP TABLE pes_users")
    conn.commit(); conn.close()
    completed("HOT", owner="kevin", priority=95)
    move_card("HOT", "Verified", verified_by="reviewer")
    assert state("HOT") == "Verified"


def test_high_stakes_still_means_the_same_thing():
    assert HIGH_PRIORITY == 80
