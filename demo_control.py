"""Integrated demonstration, including real process interruption of a claimed job."""
import argparse,json,tempfile,subprocess,sys
from pathlib import Path
from contextlib import closing
import pes,control as q,intelligence as i,connectivity as con,experience as e,resilience as r,development as d

def demo(path):
    pes.initialize(path);result={}
    with closing(pes.connect(path)) as c,tempfile.TemporaryDirectory() as td:
        def submit(name,text,source):
            i.create_session(c,name,text);i.attach(c,name,{'source':source});a=i.assess(c,name);i.approve(c,a['review_id'],a['plan_sha256']);return q.enqueue(c,'intake',a['review_id']),a
        def run(name,text,source):
            j,a=submit(name,text,source);out=q.work(path);assert out['job']['job_id']==j['job_id'];return {'review':a,**out}
        raw=lambda value:{'type':'text.raw/v1','value':value}
        result['first']=run('first','Please count the words',raw('one two three'));assert result['first']['receipt']['output']=={'result':3}
        result['experience_refresh']=e.refresh(c)
        result['reuse']=run('reuse','Please count the words',raw('one two'));assert result['reuse']['receipt']['output']=={'result':2}
        f=Path(td)/'input.txt';f.write_text('one two three four');ref=con.grant(c,'file','demo_file',str(f),'demo operator')
        result['external_file']=run('file','Please count the words',ref);assert result['external_file']['receipt']['output']=={'result':4}
        result['failed']=run('bad','Calculate net expenditure',{'type':'expense.csv/v1','value':'category,amount_cents\nFood, 42 \nTools,-2\n'});assert result['failed']['receipt']['run']['status']=='failed'
        case=r.propose(c,result['failed']['receipt']['run']['run_id']);r.approve(c,case['case_id'],case['review_sha256'],'demo operator');q.enqueue(c,'recovery',case['case_id']);result['recovered']=q.work(path);assert result['recovered']['receipt']['output']=={'result':40}
        a=d.audit(c);p=d.propose(c,a['audit_id'],'words.count/v1');d.approve(c,p['proposal_id'],p['review_sha256'],'demo operator');q.enqueue(c,'development',p['proposal_id']);result['development']=q.work(path);assert result['development']['receipt']['development']['outcome']['outcome']=='applied'
        j,_=submit('interrupted','Please count the words',raw('do not replay'))
        script='import os,pes,control as q,intelligence as i,sys\nwith q.worker_lock(sys.argv[1]):\n c=pes.connect(sys.argv[1])\n with i.tx(c): q.change(c,sys.argv[2],"queued","running")\n os._exit(17)'
        child=subprocess.run([sys.executable,'-c',script,str(path),j['job_id']]);assert child.returncode==17;assert q.work(path) is None;result['interruption']=q.show(c,j['job_id']);assert result['interruption']['job']['state']=='uncertain'
        result['audit']=q.audit(c);assert result['audit']['integrity']=='ok' and not result['audit']['foreign_key_violations']
    return result
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--db',required=True);p.add_argument('--out',required=True);a=p.parse_args();result=demo(Path(a.db));Path(a.out).write_text(json.dumps(result,indent=2)+'\n');print(result['audit']['queue_counts'])
