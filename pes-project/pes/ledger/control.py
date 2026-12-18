"""Unified PES control plane. Durable run-boundary checkpoints, no blind crash replay."""
import argparse,json,uuid,sqlite3,fcntl
from pathlib import Path
from contextlib import closing,contextmanager
from . import pes; from . import pes_next as nxt; from . import intelligence as i; from . import experience as e; from . import resilience as r; from . import development as d; from . import capabilities as cap; from . import connectivity as conn
ROOT=Path(__file__).resolve().parent

def require(ok,msg):
    if not ok:raise cap.ContractError(msg)

def install(path):
    d.install(path)
    with closing(pes.connect(path)) as c,i.tx(c):
        for s in (ROOT/'migrations/009_control.sql').read_text().split(';'):
            if s.strip():c.execute(s)
        for verb in ('UPDATE','DELETE'):
            c.execute(f"CREATE TRIGGER IF NOT EXISTS control_events_no_{verb.lower()} BEFORE {verb} ON control_events BEGIN SELECT RAISE(ABORT,'control history append-only'); END")
        c.execute("INSERT OR IGNORE INTO schema_migrations(version,description) VALUES(9,'Durable unified control queue')")
        for code in ('3.7','3.9','3.14','4.16'):
            for table in ('control_jobs','control_events'):c.execute('INSERT OR IGNORE INTO storage_map VALUES(?,?,?)',(pes.VERSION+':'+code,table,'Runtime 0.9 control plane'))

def job(c,j):
    row=c.execute('SELECT * FROM control_jobs WHERE job_id=?',(j,)).fetchone();require(row,'Unknown job');return dict(row)

def target(c,kind,t):
    if kind=='intake':
        t=int(t);a=c.execute('SELECT plan_sha256 FROM intake_approvals WHERE review_id=?',(t,)).fetchone();require(a,'Approval required');return a[0],'intake04-'+str(t)
    if kind=='recovery':
        p=r.get_case(c,t);a=c.execute('SELECT review_sha256 FROM recovery_approvals WHERE case_id=?',(t,)).fetchone();require(a and a[0]==p['review_sha256'],'Recovery approval required');return a[0],p['child_run_id']
    if kind=='development':
        p=d.get_proposal(c,t);a=c.execute('SELECT review_sha256 FROM development_approvals WHERE proposal_id=?',(t,)).fetchone();require(a and a[0]==p['review_sha256'],'Development approval required');return a[0],p['run_id']
    raise cap.ContractError('Unknown job kind')

def enqueue(c,kind,t):
    t=str(int(t)) if kind=='intake' else str(t)
    with i.tx(c):
        sha,rid=target(c,kind,t);old=c.execute('SELECT job_id FROM control_jobs WHERE kind=? AND target=?',(kind,t)).fetchone()
        if old:return job(c,old[0])
        j='job-'+uuid.uuid4().hex;c.execute('INSERT INTO control_jobs(job_id,kind,target,approval_sha,run_id,state) VALUES(?,?,?,?,?,\'queued\')',(j,kind,t,sha,rid));event(c,j,'queued')
    return job(c,j)

def event(c,j,state,detail=None):c.execute('INSERT INTO control_events(job_id,state,detail) VALUES(?,?,?)',(j,state,detail))

def change(c,j,old,new,reason=None,sha=None):
    require(c.execute('UPDATE control_jobs SET state=?,reason=?,result_sha=? WHERE job_id=? AND state=?',(new,reason,sha,j,old)).rowcount==1,'Job state changed');event(c,j,new,reason)

@contextmanager
def worker_lock(path):
    # POSIX advisory lock is released by OS even on process death. All control workers cooperate.
    with open(str(Path(path).resolve())+'.worker.lock','a') as f:
        fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        try:yield
        finally:fcntl.flock(f,fcntl.LOCK_UN)

def dispatch(c,q):
    sha,rid=target(c,q['kind'],q['target']);require((sha,rid)==(q['approval_sha'],q['run_id']),'Approval binding changed')
    if q['kind']=='intake':return i.execute(c,int(q['target']))
    if q['kind']=='recovery':return r.execute(c,q['target'])
    return d.execute(c,q['target'])

def committed(c,q):
    # Validate provenance before replaying an existing receipt; never invoke a handler here.
    rid=q['run_id'];sha,expected=target(c,q['kind'],q['target']);require((sha,expected)==(q['approval_sha'],rid),'Approval binding changed');receipt=nxt.Engine(c,rid).show()
    if q['kind']=='intake':
        review=i.review(c,int(q['target']));p=json.loads(review['plan_json']);ev=c.execute("SELECT data_json FROM events WHERE run_id=? AND event_type='intake_received'",(rid,)).fetchone();require(ev and json.loads(ev[0])['fingerprint']==pes.digest(pes.json_text(p)) and review['plan_sha256']==q['approval_sha'],'Receipt plan mismatch')
        with i.tx(c):c.execute('INSERT OR IGNORE INTO intake_run_links(review_id,run_id) VALUES(?,?)',(int(q['target']),rid))
        require(c.execute('SELECT run_id FROM intake_run_links WHERE review_id=?',(int(q['target']),)).fetchone()[0]==rid,'Intake link mismatch')
    elif q['kind']=='recovery':receipt=r.checked_result(c,r.get_case(c,q['target']))
    else:receipt=d.checked_result(c,d.get_proposal(c,q['target']))
    return receipt

def finish(c,q,receipt):
    require(receipt['run']['run_id']==q['run_id'],'Run identity mismatch')
    with i.tx(c):change(c,q['job_id'],'running','finished',receipt['run']['status'],pes.digest(pes.json_text(receipt)))
    return show(c,q['job_id'])

def reconcile(c):
    for row in c.execute("SELECT * FROM control_jobs WHERE state='running'").fetchall():
        q=dict(row)
        try:receipt=committed(c,q)
        except Exception as exc:
            with i.tx(c):change(c,q['job_id'],'running','uncertain',str(exc)[:1000])
        else:finish(c,q,receipt)

def work(path):
    require(Path(path).is_file() and not Path(path).samefile(pes.BASELINE),'Use a separate working database')
    with worker_lock(path),closing(pes.connect(path)) as c:
        reconcile(c)
        with i.tx(c):
            row=c.execute("SELECT * FROM control_jobs WHERE state='queued' ORDER BY rowid LIMIT 1").fetchone()
            if not row:return None
            q=dict(row);change(c,q['job_id'],'queued','running')
        try:
            # If another interface already executed the run, validate and link it instead.
            exists=c.execute('SELECT 1 FROM runs WHERE run_id=?',(q['run_id'],)).fetchone()
            receipt=committed(c,q) if exists else dispatch(c,q)
            return finish(c,q,receipt)
        except Exception as exc:
            # An exception can occur after an external read or a commit. Fail closed.
            with i.tx(c):change(c,q['job_id'],'running','uncertain',str(exc)[:1000])
            return show(c,q['job_id'])

def show(c,j):
    q=job(c,j);out={'job':q,'checkpoints':[dict(x) for x in c.execute('SELECT * FROM control_events WHERE job_id=? ORDER BY event_id',(j,))]}
    if q['state']=='finished':
        receipt=nxt.Engine(c,q['run_id']).show();require(pes.digest(pes.json_text(receipt))==q['result_sha'],'Queue receipt hash mismatch');out['receipt']=receipt
    return out

def audit(c):
    return {'integrity':c.execute('PRAGMA integrity_check').fetchone()[0],'foreign_key_violations':[list(x) for x in c.execute('PRAGMA foreign_key_check')],'unmapped_storage':[x[0] for x in c.execute('SELECT storage_name FROM storage_map WHERE storage_name NOT IN (SELECT name FROM sqlite_master)')],'coverage':[dict(x) for x in c.execute('SELECT * FROM v_component_coverage')],'queue_counts':{x[0]:x[1] for x in c.execute('SELECT state,count(*) FROM control_jobs GROUP BY state')}}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--db',required=True);s=p.add_subparsers(dest='cmd',required=True)
    for name in ('init','migrate','work','audit','refresh','stats','self-audit'):s.add_parser(name)
    for name,args in {'start':['session','text'],'message':['session','text'],'attach':['session','json_file'],'assess':['session'],'approve':['review','sha'],'enqueue':['kind','target'],'show':['job'],'diagnose':['run'],'recover':['run'],'develop':['audit','operation'],'approve-recovery':['case','sha','actor'],'approve-development':['proposal','sha','actor'],'grant':['kind','grant_id','locator','actor'],'revoke':['grant_id','revision','reason'],'history':['session']}.items():
        sub=s.add_parser(name)
        for arg in args:sub.add_argument(arg)
        if name=='recover':sub.add_argument('--corrected-file')
    a=p.parse_args();path=Path(a.db)
    if a.cmd=='init':pes.initialize(path);install(path);return
    if a.cmd=='migrate':install(path);return
    require(path.is_file() and not path.samefile(pes.BASELINE),'Use a separate working database')
    if a.cmd=='work':result=work(path)
    else:
        with closing(pes.connect(path)) as c:
            actions={'audit':lambda:audit(c),'refresh':lambda:e.refresh(c),'stats':lambda:e.stats(c),'self-audit':lambda:d.audit(c),'start':lambda:i.create_session(c,a.session,a.text),'message':lambda:i.add_message(c,a.session,a.text),'attach':lambda:i.attach(c,a.session,nxt.load_json(a.json_file)),'assess':lambda:i.assess(c,a.session),'approve':lambda:i.approve(c,int(a.review),a.sha),'enqueue':lambda:enqueue(c,a.kind,a.target),'show':lambda:show(c,a.job),'diagnose':lambda:r.diagnose(c,a.run),'recover':lambda:r.propose(c,a.run,Path(a.corrected_file).read_text() if a.corrected_file else None),'develop':lambda:d.propose(c,a.audit,a.operation),'approve-recovery':lambda:r.approve(c,a.case,a.sha,a.actor),'approve-development':lambda:d.approve(c,a.proposal,a.sha,a.actor),'grant':lambda:conn.grant(c,a.kind,a.grant_id,a.locator,a.actor),'revoke':lambda:conn.revoke(c,{'grant_id':a.grant_id,'revision':a.revision},a.reason),'history':lambda:i.history(c,a.session)}
            result=actions[a.cmd]()
    print(json.dumps(result,indent=2,default=str))
if __name__=='__main__':main()
