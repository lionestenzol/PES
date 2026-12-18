"""Local workspace. The ledger and execution engine share the configured PES file."""
import datetime as dt
import secrets
import sqlite3
from contextlib import closing
from pathlib import Path

from pes import database
from pes.config import load_config
from pes.engine.time_engine import compute_capacity
from pes.engine.state_machine import VALID_TRANSITIONS
from pes.ledger import pes as ledger, workspace
from pes.path_e.core import Engine


def install_seed(path):
    # Only copy the packaged reference data. Never replace a working file.
    with closing(sqlite3.connect(path)) as c, c:
        c.execute("ATTACH DATABASE ? AS seed", (str(ledger.BASELINE),))
        c.execute("BEGIN IMMEDIATE")
        if c.execute("SELECT 1 FROM main.sqlite_master WHERE name='system_versions'").fetchone():
            return
        schema = c.execute("""SELECT type,name,sql FROM seed.sqlite_master
            WHERE sql IS NOT NULL AND name NOT LIKE 'sqlite_%'
            ORDER BY type != 'table', rowid""").fetchall()
        for kind, name, ddl in schema:
            c.execute(ddl)
            if kind == "table":
                c.execute(f'INSERT INTO main."{name}" SELECT * FROM seed."{name}"')
        if c.execute("PRAGMA main.foreign_key_check").fetchone():
            raise ValueError("Ledger migration failed foreign key check")


def project(c):
    # Each observation is part of the card's own transaction, including CLI writes.
    c.execute("BEGIN IMMEDIATE")
    c.execute("""CREATE TABLE IF NOT EXISTS commitment_sources(
        card_id TEXT PRIMARY KEY REFERENCES commitments ON DELETE CASCADE,
        session_id TEXT NOT NULL REFERENCES intake_sessions)""")
    for event in ("INSERT", "UPDATE"):
        condition = "" if event == "INSERT" else "WHEN NEW.state IS NOT OLD.state OR NEW.name IS NOT OLD.name"
        c.execute(f"""CREATE TRIGGER IF NOT EXISTS pes_observe_{event}
            AFTER {event} ON commitments {condition} BEGIN
            INSERT INTO objects(object_id,object_type,label,location)
            VALUES('card:'||NEW.id,'work_item',NEW.name,'commitments/'||NEW.id)
            ON CONFLICT(object_id) DO UPDATE SET label=excluded.label;
            INSERT INTO objects(object_id,object_type,label)
            VALUES('observation:'||hex(randomblob(16)),'fact',NEW.state);
            INSERT INTO facts(fact_id,subject_id,predicate,value_json,source_ref,epistemic_status,supersedes_id)
            SELECT object_id,'card:'||NEW.id,'commitment.state',
                json_object('name',NEW.name,'state',NEW.state),'commitments/'||NEW.id,'asserted',
                (SELECT fact_id FROM facts WHERE subject_id='card:'||NEW.id
                 AND predicate='commitment.state' ORDER BY rowid DESC LIMIT 1)
            FROM objects WHERE rowid=last_insert_rowid();
            INSERT INTO object_links(from_id,to_id,relation)
            SELECT subject_id,fact_id,'observed' FROM facts WHERE rowid=last_insert_rowid();
            END""")
    # Backfill without touching existing card timestamps or inventing past events.
    c.execute("""INSERT INTO objects(object_id,object_type,label,location)
        SELECT 'card:'||id,'work_item',name,'commitments/'||id FROM commitments
        WHERE NOT EXISTS (SELECT 1 FROM objects WHERE object_id='card:'||commitments.id)""")
    for key, name, state in c.execute("""SELECT id,name,state FROM commitments
        WHERE NOT EXISTS (SELECT 1 FROM facts WHERE subject_id='card:'||commitments.id
        AND predicate='commitment.state')""").fetchall():
        fid = 'observation:' + secrets.token_hex(16)
        c.execute("INSERT INTO objects(object_id,object_type,label) VALUES(?,'fact',?)", (fid,state))
        c.execute("""INSERT INTO facts(fact_id,subject_id,predicate,value_json,source_ref,epistemic_status)
            VALUES(?,?,'commitment.state',json_object('name',?,'state',?),?,'asserted')""",
            (fid,'card:'+key,name,state,'commitments/'+key))
        c.execute("INSERT INTO object_links(from_id,to_id,relation) VALUES(?,?,'observed')", ('card:'+key,fid))
    c.commit()


def prepare():
    path = Path(database.DB_PATH).expanduser().resolve()
    if path == ledger.BASELINE.resolve() or (path.exists() and path.samefile(ledger.BASELINE)):
        raise ValueError("Choose a working PES database")
    database.init_db()
    install_seed(path)
    workspace.prepare(path)
    with closing(database.get_db()) as c:
        project(c)
    return path


def serve(port):
    path = prepare()
    token = secrets.token_urlsafe(32)
    with workspace.Server(path, port, token) as server:
        print("PES workspace", server.origin, flush=True)
        print("Workspace token", token, flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0


class WorkspaceEngine(Engine):
    def __init__(self, request):
        self.request = request
        super().__init__()

    def after_capture(self, conn, card_id):
        session = self.request.get("session")
        if session:
            conn.execute("INSERT INTO commitment_sources VALUES(?,?)", (card_id,session))
            conn.execute("""INSERT OR IGNORE INTO objects(object_id,object_type,label)
                VALUES(?,'intent',?)""", ("session:"+session, session))
            conn.execute("""INSERT INTO object_links(from_id,to_id,relation)
                VALUES(?,?,'originated_in')""", ("card:"+card_id,"session:"+session))

    def before_move(self, conn, card_id, target):
        fields = self.request["fields"]
        if target == "Ready":
            conn.execute("""UPDATE commitments SET current_state_desc=coalesce(?,current_state_desc),
                desired_state_desc=coalesce(?,desired_state_desc),
                proof_of_completion=coalesce(?,proof_of_completion),
                next_physical_action=coalesce(?,next_physical_action),
                fallback_action=coalesce(?,fallback_action) WHERE id=?""",
                (fields.get("current_state_desc"),fields.get("desired_state_desc"),
                 fields.get("proof_of_completion"),fields.get("next_physical_action"),
                 fields.get("fallback_action"),card_id))
        if target == "Scheduled":
            conn.execute("UPDATE commitments SET planned_date=?,planned_duration=? WHERE id=?",
                         (fields["planned_date"], fields["planned_duration"], card_id))
        if target == "Verified":
            answers = fields["answers"]
            if not isinstance(answers,list) or len(answers)!=4 or any(type(v)!=bool for v in answers):
                raise ValueError("Answer all four proof questions")
            conn.execute("""UPDATE commitments SET desired_result_made=?,proof_exists=?,
                proof_stored=?,required_action_remains=? WHERE id=?""", (*answers,card_id))


def execute(path, request):
    if Path(path).resolve() != Path(database.DB_PATH).expanduser().resolve():
        raise ValueError("Workspace database mismatch")
    cmd = request["action"]
    key = request.get("id")
    if cmd == "capture":
        return WorkspaceEngine(request).create(request["card"])
    if cmd == "advance":
        target = request["target"]
        fields = request["fields"]
        allowed = {
            "Completed": ("result","proof_location"),
            "Verified": ("verified_by","self_verify_reason"),
            "Paused": ("what_happened","next_physical_action"),
            "Blocked": ("block_reason","waiting_for","review_date","fallback_action"),
            "Ready": ("current_state_desc","desired_state_desc","proof_of_completion",
                      "next_physical_action","fallback_action"),
        }
        facts = {k:fields[k] for k in allowed.get(target,()) if fields.get(k)}
        if target == "Active":
            facts["actual_start"] = dt.datetime.now().isoformat()
        if target in ("Completed","Paused"):
            facts["actual_end"] = dt.datetime.now().isoformat()
        return WorkspaceEngine(request).move(key,target,**facts)
    with closing(database.get_db()) as c, c:
        if cmd == "budget":
            day = dt.date.fromisoformat(request["date"])
            week = (day-dt.timedelta(days=day.weekday())).isoformat()
            hours = float(request["hours"])
            avail, limit = compute_capacity(hours,0,0,0,load_config()["work_time_unit"])
            c.execute("""INSERT INTO capacity(week_of,total_hours,fixed_commitments,
                meals_travel_transitions,recovery_reserve,available_capacity,schedule_limit)
                VALUES(?,?,0,0,0,?,?)""",(week,hours,avail,limit))
            return dict(week=week,limit=limit)
        if cmd == "cards":
            cards = workspace.rows(c,"SELECT * FROM commitments ORDER BY updated_at DESC,id")
            for card in cards:
                card["targets"] = VALID_TRANSITIONS[card["state"]]
            return cards
        def query(sql):
            return workspace.rows(c,sql,(key,))
        return dict(card=query("SELECT * FROM commitments WHERE id=?")[0],
            facts=query("""SELECT * FROM facts WHERE subject_id='card:'||? ORDER BY rowid"""),
            sources=query("""SELECT d.* FROM intake_dialogue d JOIN commitment_sources USING(session_id)
                WHERE card_id=? ORDER BY ordinal"""),
            proof=query("SELECT * FROM proof_history WHERE card_id=? ORDER BY id"),
            history=query("SELECT * FROM log WHERE card_id=? ORDER BY id"))
