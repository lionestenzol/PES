"""Run the bounded release acceptance scenario in a new SQLite database.

Every run is driven through intake, exact approval and the control queue, never by
calling the engine directly. That is what makes each run reconcilable afterwards: the
queue path stores the approved plan in append-only intake_plan_reviews (recovery stores
its own in append-only recovery_cases), and the append-only intake event carries that
plan's digest. A run started straight through the engine persists no plan, so nothing
can recompute it later and its receipt is the only record.
"""
import sys,zipfile,json
from pathlib import Path
from contextlib import closing
from . import pes; from . import control; from . import sqlite_discovery as d; from . import repository_bridge as repo; from . import ingestion_runtime as ir; from . import pes_next as nxt; from . import capability_mapping as mapping; from . import capability_verification as v; from . import registered_candidates as reg; from . import resilience as recovery; from . import intelligence as intel
root=Path(sys.argv[1]).resolve();root.mkdir()
db=root/'pes_working.db';src=root/'repository.zip'
with zipfile.ZipFile(src,'w') as z:z.writestr('maths.py','def double(x: int) -> int: return x*2\n')
pes.initialize(db);control.install(db)
evidence={}
def save(name,x):
    (root/(name+'.json')).write_text(json.dumps(x,indent=2))
def queued(c,session,text,sources,goal):
    """Intake, exact approval, then the queue. Returns the receipt and its run id."""
    intel.create_session(c,session,text);intel.attach(c,session,sources)
    a=intel.assess(c,session,lambda m:intel.select_sources(m,goal,sorted(sources)),'human-selection/v1')
    assert a['plan'] is not None,'intake did not plan: '+json.dumps(a.get('decision'))
    intel.approve(c,a['review_id'],a['plan_sha256'])
    job=control.enqueue(c,'intake',a['review_id'])
    out=control.work(db)
    assert out is not None and out['job']['job_id']==job['job_id']
    return out['receipt'],out['receipt']['run']['run_id']
with closing(pes.connect(db)) as c:
 d.install(c);repo.install(c);ir.install(c,repository=True)
 ref=repo.grant(c,'repository',src,'fixture operator')
 receipt,repo_run=queued(c,'ingest','Map repository',{'source':ref},repo.OUT)
 assert receipt['run']['status']=='completed';save('ingestion',receipt)
 rows=mapping.map_run(c,repo_run);assert len(rows)==1
 spec={'inputs':{'x':{'type':'integer'}},'output':{'type':'integer'},'cases':[{'inputs':{'x':2},'expected':4},{'inputs':{'x':-3},'expected':-6}],'approved_by':'fixture operator','permission':'verification_only'}
 verified=v.verify(c,rows[0]['candidate_id'],spec);assert verified['status']=='passed';save('verification',verified)
 op=reg.register(c,verified['verification_id'],'fixture operator')
 inputs=lambda x:{'x':{'type':op.ports['x'],'value':x}}
 out,success_run=queued(c,'double','Double 21',inputs(21),op.output)
 assert out['output']=={'result':42} and out['proof'][0]['result']=='pass';save('success',out)
 assert nxt.discover(c,'Double 21',inputs(21),op.output)['steps'][0]['operation']==op.id
 for section in ('intake','intent','validation','context','plans','list','tree','graph','routing','tickets','assignments','attempts','proof','events','state_updates','registered_capabilities'):
    assert out[section],section
 bad,failure_run=queued(c,'overflow','Double 10000000000',inputs(10**10),op.output)
 assert bad['run']['status']=='failed' and bad['output'] is None;save('failure',bad)
 proposal=recovery.propose(c,failure_run,21);recovery.approve(c,proposal['case_id'],proposal['review_sha256'],'fixture operator')
 control.enqueue(c,'recovery',proposal['case_id'])
 fixed=control.work(db)['receipt'];assert fixed['output']=={'result':42};save('recovery',fixed)
 assert c.execute('SELECT status FROM failures WHERE run_id=?',(failure_run,)).fetchone()[0]=='resolved'
 assert nxt.Engine(c,failure_run).show()==bad
 # Every run carries an append-only plan, so each one can be recomputed later.
 from . import reconcile_audit
 linked={r[0] for r in c.execute('SELECT run_id FROM intake_run_links')}|{r[0] for r in c.execute('SELECT child_run_id FROM recovery_cases')}
 assert linked=={repo_run,success_run,failure_run,fixed['run']['run_id']},sorted(linked)
with closing(pes.connect(db)) as c:
 assert nxt.Engine(c,success_run).show()==out
 assert nxt.Engine(c,success_run).orchestrate(nxt.discover(c,'Double 21',inputs(21),op.output))==out
 assert nxt.Engine(c,fixed['run']['run_id']).show()==fixed
 assert nxt.discover(c,'Double 21',inputs(21),op.output)['steps'][0]['operation']==op.id
 assert c.execute('pragma integrity_check').fetchone()[0]=='ok'
 assert not c.execute('pragma foreign_key_check').fetchall()
 assert nxt.Engine(c,success_run).accepted(out['tickets'][0]['ticket_id'])==42
 audit=reconcile_audit.audit(c);save('reconcile',audit)
 assert not audit['unanchored_runs'],audit['unanchored_runs']
 assert audit['reconcile_status']!='fail',audit['failed_runs']
save('acceptance',{'status':'passed','result':42,'recovery_result':42,'restart':'pass','receipt_reconciliation':'pass','integrity':'ok','foreign_key_violations':0,'reconcile_status':audit['reconcile_status'],'unanchored_runs':0,'scope':'restricted integer expression, explicit typed goal and fixture approvals'})
print('Bounded foundation acceptance passed; reconcile '+audit['reconcile_status'])
