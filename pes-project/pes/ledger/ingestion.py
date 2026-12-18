"""Persistent ingestion of verified SQLite schema metadata. No row ingestion."""
import json
from . import pes; from . import pes_next as nxt; from . import sqlite_discovery as discovery; from . import sqlite_bridge as bridge
from . import connectivity as con
from .capabilities import ContractError

def key(*parts):return 'ingest:'+pes.digest(pes.json_text(parts))
def require(ok,msg):
    if not ok:raise ContractError(msg)

def install(c):
    c.execute('BEGIN IMMEDIATE')
    try:
        c.execute("""CREATE TABLE IF NOT EXISTS ingestion_snapshots(
          snapshot_id TEXT PRIMARY KEY REFERENCES objects,
          grant_id TEXT NOT NULL, revision TEXT NOT NULL,
          run_id TEXT NOT NULL REFERENCES runs, receipt_sha256 TEXT NOT NULL,
          source_sha256 TEXT NOT NULL, schema_sha256 TEXT NOT NULL,
          recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          UNIQUE(grant_id,revision),
          FOREIGN KEY(grant_id,revision) REFERENCES connector_grants(grant_id,revision))""")
        for verb in ('UPDATE','DELETE'):
            c.execute(f"CREATE TRIGGER IF NOT EXISTS ingestion_snapshot_no_{verb.lower()} BEFORE {verb} ON ingestion_snapshots BEGIN SELECT RAISE(ABORT,'immutable ingestion record'); END")
        c.execute("INSERT OR IGNORE INTO schema_migrations(version,description) VALUES(11,'Verified SQLite schema ingestion')")
        c.commit()
    except BaseException:c.rollback();raise

def project(c,run,ticket,sid,grant,result):
    def obj(id,kind,label):
        c.execute('INSERT INTO objects(object_id,object_type,run_id,label) VALUES(?,?,?,?)',(id,kind,run,label))
    def link(a,b,rel):
        c.execute('INSERT INTO object_links(from_id,to_id,relation,context_run_id) VALUES(?,?,?,?)',(a,b,rel,run))
    obj(sid,'resource','SQLite schema snapshot')
    # Historical metadata is not an execution grant.
    c.execute("INSERT INTO resources(resource_id,resource_type,locator,purpose,availability,authorization) VALUES(?,'sqlite_schema_snapshot',?,'Historical schema metadata','unknown','unknown')",(sid,grant['locator']))
    ids={t['name']:key(sid,'table',t['name']) for t in result}
    # SQLite identifier matching folds ASCII only.
    fold=lambda x:x.translate(str.maketrans('ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'))
    names={fold(n):n for n in ids}
    for t in result:
        tid=ids[t['name']]
        obj(tid,'fact',t['name'])
        c.execute("INSERT INTO facts(fact_id,subject_id,predicate,value_json,source_ref,epistemic_status) VALUES(?,?,'sqlite.table',?,?,'verified')",(tid,sid,pes.json_text(t),ticket))
        link(sid,tid,'contains_table')
        for col in t['columns']:
            cid=key(tid,'column',col['name']);obj(cid,'fact',col['name'])
            c.execute("INSERT INTO facts(fact_id,subject_id,predicate,value_json,source_ref,epistemic_status) VALUES(?,?,'sqlite.column',?,?,'verified')",(cid,tid,pes.json_text(col),ticket))
            link(tid,cid,'contains_column')
    for t in result:
        targets={names[fold(f['table'])] for f in t['foreign_keys'] if fold(f['table']) in names}
        for target in sorted(targets):link(ids[t['name']],ids[target],'declares_foreign_key_to')

def ingest(c,run):
    """Project a completed, verified discovery run into canonical objects and links.
    Caller must explicitly request ingestion. Replays return the existing snapshot.
    """
    c.execute('BEGIN IMMEDIATE')
    try:
        receipt=nxt.Engine(c,run).show()
        require(receipt['run']['status']=='completed','Discovery run not completed')
        # Retrieve the original plan from canonical storage, not caller-supplied JSON.
        row=c.execute('SELECT * FROM plan_proposals WHERE run_id=?',(run,)).fetchone()
        plan=json.loads(row['proposal_json'])
        require(receipt['proposal'][0]['proposal']==plan,'Stored plan differs from receipt')
        require(len(plan['steps'])==1 and plan['steps'][0]['operation']==discovery.OP,'Not a schema discovery plan')
        require(len(receipt['tickets'])==1 and len(receipt['proof'])==1 and receipt['proof'][0]['result']=='pass','Missing verified discovery evidence')
        ticket=receipt['tickets'][0]['ticket_id']
        require(c.execute("SELECT 1 FROM tickets t JOIN attempts a USING(ticket_id) JOIN proof_checks p USING(attempt_id) WHERE t.ticket_id=? AND t.current_state='completed' AND a.status='succeeded' AND p.result='pass'",(ticket,)).fetchone(),'Canonical proof absent')
        ref=plan['inputs'][plan['steps'][0]['bindings']['source']['input']]['value']
        grant=con.get_grant(c,'file',ref)
        data=bridge.snapshot(grant)
        result=discovery.inspect(data)
        require(result==receipt['output']['result']==nxt.Engine(c,run).accepted(ticket),'Discovery output mismatch')
        sha=pes.digest(pes.json_text(result)); sid=key(ref['grant_id'],ref['revision'])
        existing=c.execute('SELECT * FROM ingestion_snapshots WHERE snapshot_id=?',(sid,)).fetchone()
        if existing:
            require(existing['schema_sha256']==sha,'Snapshot conflict')
            c.commit();return sid
        project(c,run,ticket,sid,grant,result)
        receipt_sha=pes.digest(pes.json_text(receipt))
        c.execute('INSERT INTO ingestion_snapshots(snapshot_id,grant_id,revision,run_id,receipt_sha256,source_sha256,schema_sha256) VALUES(?,?,?,?,?,?,?)',(sid,ref['grant_id'],ref['revision'],run,receipt_sha,grant['expected_sha256'],sha))
        c.commit();return sid
    except BaseException:c.rollback();raise

def history(c,grant_id):
    return [dict(r) for r in c.execute('SELECT * FROM ingestion_snapshots WHERE grant_id=? ORDER BY rowid',(grant_id,))]

if __name__=='__main__':
    import argparse
    from contextlib import closing
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('database');sub=p.add_subparsers(dest='action',required=True)
    sub.add_parser('install')
    a=sub.add_parser('ingest');a.add_argument('run')
    a=sub.add_parser('history');a.add_argument('grant_id')
    args=p.parse_args()
    from pathlib import Path
    if not Path(args.database).is_file():p.error('Existing PES database required')
    with closing(pes.connect(args.database)) as c:
        if args.action=='install':install(c)
        elif args.action=='ingest':print(ingest(c,args.run))
        else:print(json.dumps(history(c,args.grant_id),indent=2))
