"""The owner of high-stakes work may not quietly certify it themselves."""

import pytest

from pes import database
from pes.database import get_db, init_db
from pes.engine.constraint_engine import HIGH_PRIORITY, is_high_stakes
from pes.engine.state_machine import move_card


@pytest.fixture(autouse=True)
def isolated_db(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_PATH", str(tmp_path / "sod.db"))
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


def proof_row(card_id):
    conn = get_db()
    try:
        return conn.execute("SELECT * FROM proof_index WHERE card_id=?", (card_id,)).fetchone()
    finally:
        conn.close()


# --- the threshold ------------------------------------------------------------

@pytest.mark.parametrize("priority,risk,expected", [
    (0, "Low", False), (79, "Low", False), (80, "Low", True),
    (95, "Low", True), (0, "High", True), (79, "High", True),
])
def test_high_stakes_threshold(priority, risk, expected):
    assert is_high_stakes({"priority": priority, "risk_level": risk}) is expected


def test_threshold_is_declared_once_and_shared():
    """Ready, Blocked and this gate must agree on what counts as high-stakes."""
    from pes.engine import constraint_engine
    source = open(constraint_engine.__file__).read()
    assert HIGH_PRIORITY == 80
    assert source.count("is_high_stakes(") >= 4  # definition plus three gates
    assert ">= 80" not in source  # no inlined copy of the threshold survives


# --- low-stakes work is untouched --------------------------------------------

def test_ordinary_work_verifies_with_no_verifier_named():
    completed("LOW")
    move_card("LOW", "Verified")
    assert proof_row("LOW")["verified"] == 1


def test_ordinary_work_may_be_self_verified_silently():
    completed("LOW", owner="user")
    move_card("LOW", "Verified", verified_by="user")
    assert proof_row("LOW")["verified_by"] == "user"


# --- high-stakes work demands a named verifier -------------------------------

@pytest.mark.parametrize("priority,risk", [(90, "Low"), (0, "High"), (HIGH_PRIORITY, "Low")])
def test_high_stakes_work_cannot_be_verified_anonymously(priority, risk):
    completed("HOT", priority=priority, risk=risk)
    with pytest.raises(ValueError, match="must name who certified it"):
        move_card("HOT", "Verified")
    conn = get_db()
    assert conn.execute("SELECT state FROM commitments WHERE id='HOT'").fetchone()["state"] == "Completed"
    assert conn.execute("SELECT COUNT(*) c FROM proof_index").fetchone()["c"] == 0
    conn.close()


@pytest.mark.parametrize("blank", ["", "   ", None])
def test_a_blank_verifier_does_not_count_as_naming_one(blank):
    completed("HOT", priority=90)
    with pytest.raises(ValueError, match="must name who certified it"):
        move_card("HOT", "Verified", verified_by=blank)


def test_independent_verifier_passes_and_is_recorded():
    completed("HOT", owner="user", priority=90)
    move_card("HOT", "Verified", verified_by="reviewer")
    row = proof_row("HOT")
    assert row["verified"] == 1
    assert row["verified_by"] == "reviewer"
    assert row["self_verify_reason"] is None


# --- self-verification needs a recorded reason -------------------------------

def test_owner_cannot_silently_self_verify_high_stakes_work():
    completed("HOT", owner="user", priority=90)
    with pytest.raises(ValueError, match="cannot self-verify"):
        move_card("HOT", "Verified", verified_by="user")
    conn = get_db()
    assert conn.execute("SELECT state FROM commitments WHERE id='HOT'").fetchone()["state"] == "Completed"
    conn.close()


@pytest.mark.parametrize("blank", ["", "  ", None])
def test_a_blank_reason_is_not_a_waiver(blank):
    completed("HOT", owner="user", priority=90)
    with pytest.raises(ValueError, match="cannot self-verify"):
        move_card("HOT", "Verified", verified_by="user", self_verify_reason=blank)


def test_self_verification_with_a_reason_passes_and_the_waiver_is_kept():
    completed("HOT", owner="user", priority=90)
    move_card("HOT", "Verified", verified_by="user",
              self_verify_reason="solo operator, no second reviewer available")
    row = proof_row("HOT")
    assert row["verified"] == 1
    assert row["verified_by"] == "user"
    assert row["self_verify_reason"] == "solo operator, no second reviewer available"


def test_waivers_are_findable_afterwards():
    """The point of recording the reason is being able to count them later."""
    for n in (1, 2, 3):
        completed(f"H{n}", owner="user", priority=90)
        move_card(f"H{n}", "Verified", verified_by="user", self_verify_reason=f"reason {n}")
    completed("CLEAN", owner="user", priority=90)
    move_card("CLEAN", "Verified", verified_by="reviewer")
    conn = get_db()
    waived = conn.execute(
        "SELECT card_id FROM proof_index WHERE self_verify_reason IS NOT NULL ORDER BY card_id").fetchall()
    conn.close()
    assert [r["card_id"] for r in waived] == ["H1", "H2", "H3"]


def test_owner_whitespace_does_not_defeat_the_match():
    completed("HOT", owner="user", priority=90)
    with pytest.raises(ValueError, match="cannot self-verify"):
        move_card("HOT", "Verified", verified_by="  user  ")


# --- re-verification after rework --------------------------------------------

def test_rework_must_be_re_certified_and_the_record_is_replaced():
    completed("HOT", owner="user", priority=90)
    move_card("HOT", "Verified", verified_by="reviewer")
    move_card("HOT", "Completed", note="rework")
    conn = get_db()
    conn.execute("UPDATE commitments SET desired_result_made=1, proof_exists=1, "
                 "proof_stored=1, required_action_remains=0 WHERE id='HOT'")
    conn.commit(); conn.close()

    with pytest.raises(ValueError, match="must name who certified it"):
        move_card("HOT", "Verified")

    move_card("HOT", "Verified", verified_by="second-reviewer")
    row = proof_row("HOT")
    assert row["verified_by"] == "second-reviewer"
    conn = get_db()
    assert conn.execute("SELECT COUNT(*) c FROM proof_index WHERE card_id='HOT'").fetchone()["c"] == 1
    conn.close()


# --- the migration ------------------------------------------------------------

def test_an_existing_database_gains_the_columns():
    conn = get_db()
    conn.execute("ALTER TABLE proof_index DROP COLUMN verified_by")
    conn.execute("ALTER TABLE proof_index DROP COLUMN self_verify_reason")
    conn.commit(); conn.close()
    init_db()  # runs _migrate
    conn = get_db()
    columns = {r["name"] for r in conn.execute("PRAGMA table_info(proof_index)")}
    conn.close()
    assert {"verified_by", "self_verify_reason"} <= columns


def test_migration_is_idempotent():
    for _ in range(3):
        init_db()
    completed("HOT", owner="user", priority=90)
    move_card("HOT", "Verified", verified_by="reviewer")
    assert proof_row("HOT")["verified_by"] == "reviewer"


# --- over the Path E HTTP API -------------------------------------------------

def test_the_rule_holds_over_real_http(tmp_path, monkeypatch):
    """Path E forwards move facts straight to move_card, so the gate must apply
    to an HTTP client exactly as it does to the CLI."""
    import datetime as dt

    from pes.path_e import Engine, EngineError, HTTPClient, start_server

    monkeypatch.setattr(database, "DB_PATH", str(tmp_path / "e" / "pes.db"))
    init_db()
    ticks = iter(f"id-{i}" for i in range(100))
    engine = Engine(clock=lambda: dt.datetime(2026, 8, 4, 12, tzinfo=dt.timezone.utc),
                    id_factory=lambda: next(ticks))
    server, thread = start_server(engine)
    remote = HTTPClient(f"http://127.0.0.1:{server.server_port}")
    try:
        remote.create({"id": "E-HOT", "name": "Hot card", "current_state_desc": "not done",
                       "desired_state_desc": "done", "proof_of_completion": "saved proof",
                       "next_physical_action": "work", "owner": "user",
                       "priority": 90, "fallback_action": "fall back"})
        conn = get_db()
        conn.execute("UPDATE commitments SET state='Completed', result='did it', "
                     "proof_location='/proof', desired_result_made=1, proof_exists=1, "
                     "proof_stored=1, required_action_remains=0 WHERE id='E-HOT'")
        conn.commit(); conn.close()

        with pytest.raises(EngineError, match="must name who certified it"):
            remote.move("E-HOT", "Verified")
        with pytest.raises(EngineError, match="cannot self-verify"):
            remote.move("E-HOT", "Verified", verified_by="user")
        assert proof_row("E-HOT") is None  # nothing recorded by a refused call

        accepted = remote.move("E-HOT", "Verified", verified_by="reviewer")
        assert accepted["ok"] is True
        assert accepted["data"]["state"] == "Verified"
        assert proof_row("E-HOT")["verified_by"] == "reviewer"
    finally:
        server.shutdown(); server.server_close(); thread.join(timeout=2)


# --- the ledger must show the difference -------------------------------------

def test_the_proof_ledger_distinguishes_review_from_a_waiver(capsys):
    """A waiver that is recorded but never shown is not a control."""
    from types import SimpleNamespace

    from pes.commands import proof

    completed("CLEAN", owner="user", priority=90)
    move_card("CLEAN", "Verified", verified_by="reviewer")
    completed("WAIVED", owner="user", priority=90)
    move_card("WAIVED", "Verified", verified_by="user", self_verify_reason="no reviewer available")

    proof.handle(SimpleNamespace(proof_action="list"))
    lines = {line.split(":")[0]: line for line in capsys.readouterr().out.strip().splitlines()}

    assert "by reviewer" in lines["CLEAN"]
    assert "SELF-VERIFIED" not in lines["CLEAN"]
    assert "by user" in lines["WAIVED"]
    assert "SELF-VERIFIED: no reviewer available" in lines["WAIVED"]
