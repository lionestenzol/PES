import sqlite3
import pytest
from pes import database
from pes.path_e.core import Engine
from pes.ledger.workspace import action


def test_unified_workspace(tmp_path, monkeypatch):
    path = tmp_path / "working.db"
    monkeypatch.setattr(database, "DB_PATH", path)
    database.init_db()
    engine = Engine()
    engine.create(dict(id="old", name="Existing"))
    from pes.workspace import prepare
    prepare()
    prepare()
    def call(command, **data):
        return action(path, dict(action=command, **data))
    assert call("cards")[0]["id"] == "old"
    assert len(call("trace", id="old")["facts"]) == 1
    engine.move("old", "Canceled")
    assert len(call("trace", id="old")["facts"]) == 2
    call("start", session="intent1", text="Review a draft")
    call("capture", card=dict(id="a", name="Review", current_state_desc="Draft",
         desired_state_desc="Reviewed", proof_of_completion="Report",
         next_physical_action="Read"), session="intent1")
    def move(target, **fields):
        call("advance", id="a", target=target, fields=fields)
    move("Ready")
    with pytest.raises(Exception, match="Capacity"):
        move("Scheduled", planned_date="2026-12-17", planned_duration=20)
    assert call("trace", id="a")["card"]["planned_date"] is None
    call("budget", date="2026-12-17", hours=8)
    move("Scheduled", planned_date="2026-12-17", planned_duration=20)
    move("Active")
    move("Completed", result="Reviewed", proof_location="report.pdf")
    with pytest.raises(Exception, match="verify facts"):
        move("Verified", answers=[True, True, False, False])
    move("Verified", answers=[True, True, True, False], verified_by="Kevin")
    move("Done")
    trace = call("trace", id="a")
    assert trace["card"]["state"] == "Done"
    assert len(trace["proof"]) == 1
    assert len(trace["facts"]) == 7
    assert trace["sources"][0]["content"] == "Review a draft"
    assert call("health")["foreign_key_violations"] == []
