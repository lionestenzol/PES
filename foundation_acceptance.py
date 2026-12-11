"""Run the bounded release acceptance scenario in a new SQLite database."""
import sys,zipfile,json
from pathlib import Path
from contextlib import closing
import pes,control,sqlite_discovery as d,repository_bridge as repo,ingestion_runtime as ir,pes_next as nxt,capability_mapping as mapping,capability_verification as v,registered_candidates as reg,resilience as recovery
root=Path(sys.argv[1]).resolve();root.mkdir()
db=root/'pes_working.db';src=root/'repository.zip'
with zipfile.ZipFile(src,'w') as z:z.writestr('maths.py','def double(x: int) -> int: return x*2\n')
pes.initialize(db);control.install(db)
evidence={}
def save(name,x):
    (root/(name+'.json')).write_text(json.dumps(x,indent=2))
with closing(pes.connect(db)) as c:
 d.install(c);repo.install(c);ir.install(c,repository=True)
 ref=repo.grant(c,'repository',src,'fixture operator')
 receipt=nxt.Engine(c,'repo').orchestrate(nxt.discover(c,'Map repository',{'source':ref},repo.OUT))
 assert receipt['run']['status']=='completed';save('ingestion',receipt)
 rows=mapping.map_run(c,'repo');assert len(rows)==1
 spec={'inputs':{'x':{'type':'integer'}},'output':{'type':'integer'},'cases':[{'inputs':{'x':2},'expected':4},{'inputs':{'x':-3},'expected':-6}],'approved_by':'fixture operator','permission':'verification_only'}
 verified=v.verify(c,rows[0]['candidate_id'],spec);assert verified['status']=='passed';save('verification',verified)
 op=reg.register(c,verified['verification_id'],'fixture operator')
 inputs=lambda x:{'x':{'type':op.ports['x'],'value':x}}
 p=nxt.discover(c,'Double 21',inputs(21),op.output);assert p['steps'][0]['operation']==op.id
 out=nxt.Engine(c,'success').orchestrate(p);assert out['output']=={'result':42} and out['proof'][0]['result']=='pass';save('success',out)
 for section in ('intake','intent','validation','context','plans','list','tree','graph','routing','tickets','assignments','attempts','proof','events','state_updates','registered_capabilities'):
    assert out[section],section
 bad=nxt.Engine(c,'failure').orchestrate(nxt.discover(c,'Double 10000000000',inputs(10**10),op.output));assert bad['run']['status']=='failed' and bad['output'] is None;save('failure',bad)
 proposal=recovery.propose(c,'failure',21);recovery.approve(c,proposal['case_id'],proposal['review_sha256'],'fixture operator')
 fixed=recovery.execute(c,proposal['case_id']);assert fixed['output']=={'result':42};save('recovery',fixed)
 assert c.execute("SELECT status FROM failures WHERE run_id='failure'").fetchone()[0]=='resolved'
 assert nxt.Engine(c,'failure').show()==bad
with closing(pes.connect(db)) as c:
 assert nxt.Engine(c,'success').show()==out
 assert nxt.Engine(c,'success').orchestrate(p)==out
 assert nxt.Engine(c,fixed['run']['run_id']).show()==fixed
 assert nxt.discover(c,'Double 21',inputs(21),op.output)['steps'][0]['operation']==op.id
 assert c.execute('pragma integrity_check').fetchone()[0]=='ok'
 assert not c.execute('pragma foreign_key_check').fetchall()
 assert nxt.Engine(c,'success').accepted(out['tickets'][0]['ticket_id'])==42
save('acceptance',{'status':'passed','result':42,'recovery_result':42,'restart':'pass','receipt_reconciliation':'pass','integrity':'ok','foreign_key_violations':0,'scope':'restricted integer expression, explicit typed goal and fixture approvals'})
print('Bounded foundation acceptance passed')
