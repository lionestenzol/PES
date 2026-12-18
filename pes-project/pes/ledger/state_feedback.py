"""Proof-gated feedback for declared outputs and observed source revisions."""
from . import pes
from .ingestion import require,key

def outputs(engine,ticket,result):
    c=engine.c;r=engine.run_id
    require(c.execute("SELECT 1 FROM tickets t JOIN attempts a USING(ticket_id) JOIN proof_checks p USING(attempt_id) WHERE t.ticket_id=? AND t.current_state='completed' AND p.result='pass' AND a.status='succeeded'",(ticket,)).fetchone(),'Accepted proof required')
    for o in c.execute('SELECT output_name FROM run_outputs WHERE run_id=? AND ticket_id=?',(r,ticket)):
        name=o[0];uid=engine.ref('output-resource:'+name);art=engine.obj('output-artifact:'+name,'artifact',name)
        data=pes.json_text(result)
        c.execute("INSERT INTO artifacts(artifact_id,media_type,content_json,sha256) VALUES(?,'application/json',?,?)",(art,data,pes.digest(data)))
        c.execute("UPDATE resources SET locator=?,availability='available',checked_at=CURRENT_TIMESTAMP WHERE resource_id=?",(art,uid))
        fid=engine.obj('output-fact:'+name,'fact','Accepted output '+name)
        c.execute("INSERT INTO facts(fact_id,subject_id,predicate,value_json,source_ref,epistemic_status) VALUES(?,?,'accepted_output',?,?,'verified')",(fid,uid,data,ticket))
        engine.link(ticket,uid,'produces');engine.link(uid,art,'contains');engine.link(fid,uid,'describes')
        e=engine.event('output_resource_available',uid,ticket_id=ticket)
        c.execute('INSERT INTO state_updates(update_id,event_id,target_id,field_name,before_json,after_json) VALUES(?,?,?,?,?,?)',(uid+':state',e,uid,'availability',pes.json_text('unknown'),pes.json_text('available')))
def source_revision(engine,ticket):
    c=engine.c
    if not c.execute("SELECT 1 FROM sqlite_master WHERE name='ingestion_applications'").fetchone():return
    a=c.execute('SELECT * FROM ingestion_applications WHERE ticket_id=?',(ticket,)).fetchone()
    if not a:return
    require(c.execute("SELECT 1 FROM tickets t JOIN attempts a USING(ticket_id) JOIN proof_checks p USING(attempt_id) WHERE t.ticket_id=? AND t.current_state='completed' AND a.status='succeeded' AND p.result='pass'",(ticket,)).fetchone(),'Accepted ingestion proof required')
    uid=key('source-series',a['grant_id'])
    c.execute("INSERT OR IGNORE INTO objects(object_id,object_type,label) VALUES(?,'resource',?)",(uid,a['grant_id']))
    c.execute("INSERT OR IGNORE INTO resources(resource_id,resource_type,locator,purpose,availability,authorization) VALUES(?,'source_history',?,'Historical observed revisions','unknown','unknown')",(uid,a['grant_id']))
    fid=key(uid,'revision',a['revision'])
    if c.execute('SELECT 1 FROM facts WHERE fact_id=?',(fid,)).fetchone():return
    old=c.execute("SELECT fact_id FROM facts WHERE subject_id=? AND predicate='observed_source_revision' ORDER BY rowid DESC LIMIT 1",(uid,)).fetchone()
    value=pes.json_text({'revision':a['revision'],'snapshot_id':a['snapshot_id'],'sha256':a['source_sha256']})
    c.execute("INSERT INTO objects(object_id,object_type,run_id,label) VALUES(?,'fact',?,'Observed source revision')",(fid,engine.run_id))
    c.execute("INSERT INTO facts(fact_id,subject_id,predicate,value_json,source_ref,epistemic_status,supersedes_id) VALUES(?,?,'observed_source_revision',?,?,'verified',?)",(fid,uid,value,ticket,old[0] if old else None))
    engine.link(fid,uid,'describes');engine.link(fid,a['snapshot_id'],'observes')
    if old:engine.link(fid,old[0],'supersedes')
    e=engine.event('source_revision_observed',uid,ticket_id=ticket)
    c.execute('INSERT INTO state_updates(update_id,event_id,target_id,field_name,before_json,after_json) VALUES(?,?,?,?,?,?)',(fid+':state',e,uid,'observed_revision',pes.json_text(old[0]) if old else None,pes.json_text(fid)))
