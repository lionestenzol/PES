"""Opt-in automatic ingestion for approved schema discovery tickets."""
import json
from . import ingestion_contract as contracts
from . import pes; from . import ingestion as ing; from . import sqlite_discovery as d; from . import sqlite_bridge as bridge; from . import connectivity as con
def enabled(c):
    return c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='ingestion_applications'").fetchone() is not None
def install(c, *, text_metadata=False, repository=False):
    ing.install(c)
    c.execute("""CREATE TABLE IF NOT EXISTS ingestion_applications(
      run_id TEXT NOT NULL REFERENCES runs, ticket_id TEXT PRIMARY KEY REFERENCES tickets,
      snapshot_id TEXT NOT NULL REFERENCES objects, grant_id TEXT NOT NULL, revision TEXT NOT NULL,
      source_sha256 TEXT NOT NULL, schema_sha256 TEXT NOT NULL,
      FOREIGN KEY(grant_id,revision) REFERENCES connector_grants(grant_id,revision))""")
    for verb in ('UPDATE','DELETE'):
        c.execute(f"CREATE TRIGGER IF NOT EXISTS ingestion_app_no_{verb.lower()} BEFORE {verb} ON ingestion_applications BEGIN SELECT RAISE(ABORT,'immutable application'); END")
    contracts.install(c,d.OP)
    if text_metadata:contracts.install(c,con.KINDS['file'][0])
    if repository:contracts.install(c,contracts.repo.OP)
def apply(engine,ticket,op,values,result):
    c=engine.c
    if not enabled(c):return
    contract=contracts.resolve(c,op.id)
    if contract is None:return
    ing.require(op.output==contract.output_type,'Ingestion output type mismatch')
    ing.require(c.execute("SELECT 1 FROM proof_checks p JOIN attempts a USING(attempt_id) WHERE a.ticket_id=? AND p.result='pass'",(ticket,)).fetchone(),'Missing proof')
    ref=values['source'];g=con.get_grant(c,'file',ref)
    metadata=contract.inspect(g,result)
    sid=ing.key(ref['grant_id'],ref['revision']);sha=pes.digest(pes.json_text(metadata))
    old=c.execute('SELECT schema_sha256 FROM ingestion_snapshots WHERE snapshot_id=?',(sid,)).fetchone()
    pending=c.execute('SELECT schema_sha256 FROM ingestion_applications WHERE snapshot_id=?',(sid,)).fetchone()
    if old or pending:
        kind=c.execute('SELECT resource_type FROM resources WHERE resource_id=?',(sid,)).fetchone()
        ing.require(kind and kind[0]==contract.kind and (old or pending)[0]==sha,'Snapshot conflict')
    else:contract.project(c,engine.run_id,ticket,sid,g,metadata)
    c.execute('INSERT INTO ingestion_applications VALUES(?,?,?,?,?,?,?)',(engine.run_id,ticket,sid,ref['grant_id'],ref['revision'],g['expected_sha256'],sha))
    ev=engine.event('schema_ingested' if op.id==d.OP else 'repository_ingested' if op.id==contracts.repo.OP else 'text_metadata_ingested',sid,ticket_id=ticket,schema_sha256=sha)
    c.execute("INSERT INTO state_updates(update_id,event_id,target_id,field_name,after_json) VALUES(?,?,?,?,?)",(ticket+':ingestion',ev,sid,'schema_snapshot' if op.id==d.OP else 'repository_snapshot' if op.id==contracts.repo.OP else 'text_metadata_snapshot',pes.json_text({'schema_sha256':sha,'ticket_id':ticket})))
def extend(engine,payload):
    if enabled(engine.c):
        payload['ingestion']=engine.rows('SELECT a.*,t.operation_id,r.resource_type FROM ingestion_applications a JOIN tickets t USING(ticket_id) JOIN resources r ON r.resource_id=a.snapshot_id WHERE a.run_id=? ORDER BY a.ticket_id',engine.run_id)
def finalize(engine,receipt):
    if not enabled(engine.c):return
    c=engine.c
    for a in receipt.get('ingestion',[]):
        c.execute('INSERT OR IGNORE INTO ingestion_snapshots(snapshot_id,grant_id,revision,run_id,receipt_sha256,source_sha256,schema_sha256) VALUES(?,?,?,?,?,?,?)',(a['snapshot_id'],a['grant_id'],a['revision'],engine.run_id,pes.digest(pes.json_text(receipt)),a['source_sha256'],a['schema_sha256']))
