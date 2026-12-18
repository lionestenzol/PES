"""PES 0.7: bounded, proof-gated recovery of pure local CSV workflows.
The failed run remains a historical snapshot. Re-entry is a linked replacement run.
"""
import argparse,copy,csv,io,json,re,sys
from contextlib import closing
from pathlib import Path
from . import pes; from . import pes_next as nxt; from . import capabilities as cap; from . import connectivity as con; from . import experience; from . import intelligence as intel
ROOT=Path(__file__).parent
MAX_DEPTH=2
POLICY='csv-input-repair/v1'

def install(path):
    experience.install(path)
    with closing(pes.connect(path)) as c,intel.tx(c):
        for s in (ROOT/'migrations/007_resilience.sql').read_text().split(';'):
            if s.strip():c.execute(s)
        for t in ('recovery_cases','recovery_approvals','recovery_outcomes'):
            for verb in ('UPDATE','DELETE'):
                c.execute(f"CREATE TRIGGER IF NOT EXISTS {t}_no_{verb.lower()} BEFORE {verb} ON {t} BEGIN SELECT RAISE(ABORT,'recovery records are append-only'); END")
        c.execute("INSERT OR IGNORE INTO schema_migrations(version,description) VALUES(7,'Bounded proof-gated local recovery and linked re-entry')")
        for code,ts in {'3.15':['recovery_cases','recovery_approvals','recovery_outcomes'],'4.15':['recovery_cases','recovery_outcomes'],'3.13':['recovery_outcomes'],'3.16':['recovery_outcomes']}.items():
            for t in ts:c.execute('INSERT OR IGNORE INTO storage_map VALUES(?,?,?)',(pes.VERSION+':'+code,t,'Runtime 0.7 additive storage'))

def require(condition,msg):
    if not condition:raise cap.ContractError(msg)

def receipt_hash(c,rid):
    r=c.execute("SELECT a.sha256 FROM exports e JOIN artifacts a USING(artifact_id) WHERE e.run_id=? AND e.export_kind='terminal_receipt'",(rid,)).fetchone()
    require(r is not None,'Missing terminal receipt');return r[0]

def lineage(c,rid):
    root=rid;seen=set();depth=0
    while True:
        require(root not in seen,'Invalid recovery lineage');seen.add(root)
        row=c.execute('SELECT parent_run_id FROM runs WHERE run_id=?',(root,)).fetchone();require(row is not None,'Unknown run')
        if row[0] is None:return root,depth
        depth+=1;root=row[0]
        require(depth<=MAX_DEPTH,'Recovery depth exceeded')

def inspect(c,rid):
    r=nxt.Engine(c,rid).show();db=c.execute('SELECT status FROM runs WHERE run_id=?',(rid,)).fetchone()
    require(db and db[0]=='failed' and r['run']['status']=='failed','Only failed terminal runs are recoverable')
    root,depth=lineage(c,rid)
    fs=[dict(x) for x in c.execute('SELECT * FROM failures WHERE run_id=? ORDER BY failure_id',(rid,))]
    d={'run_id':rid,'root_run_id':root,'depth':depth,'eligible':False,'reason':'','failure':fs[0] if len(fs)==1 else None}
    if depth>=MAX_DEPTH:d['reason']='Recovery budget exhausted';return d,None,None
    if len(fs)!=1 or fs[0]['status']!='open':d['reason']='Requires one open failure';return d,None,None
    f=fs[0];old=next((x for x in r['failures'] if x['failure_id']==f['failure_id']),None)
    require(old==f,'Failure differs from terminal receipt')
    if f['error_code'] not in ('invalid_input','contract_violation'):d['reason']='Escalate: no safe automatic policy for '+f['error_code'];return d,None,None
    pr=c.execute('SELECT proposal_json,fingerprint FROM plan_proposals WHERE run_id=?',(rid,)).fetchone()
    if not pr:d['reason']='No typed plan to recover';return d,None,None
    p=json.loads(pr[0]);require(pes.digest(pes.json_text(p))==pr[1] and len(r.get('proposal',[]))==1 and r['proposal'][0]['proposal']==p,'Plan/receipt mismatch')
    steps,ops,deps,order=nxt.check_plan(c,p)
    if any(isinstance(op,con.Connector) for op in ops.values()):d['reason']='External actions require manual reconciliation';return d,None,None
    revisions={s:op.fingerprint() for s,op in ops.items()}
    tickets={t['ticket_id']:t for t in r['tickets']};t=tickets.get(f['affected_ticket_id'])
    if not t or (t['operation_id']!='csv.normalize/v1' and not t['operation_id'].startswith('candidate:')):d['reason']='No supported repair for failed operation';return d,None,None
    for sid,op in ops.items():
        key=rid+':t:'+sid;record=tickets.get(key);dbt=c.execute('SELECT operation_id,requirements_json,current_state FROM tickets WHERE ticket_id=?',(key,)).fetchone()
        require(record and dbt and dbt['operation_id']==op.id and record['operation_id']==op.id and json.loads(dbt['requirements_json'])==record['requirements'] and record['requirements']['implementation_sha256']==revisions[sid] and dbt['current_state']==record['current_state'],'Ticket revision or state mismatch')
    sid=t['ticket_id'].rsplit(':',1)[-1]
    if t['operation_id'].startswith('candidate:'):
        bindings=steps[sid]['bindings']
        if len(bindings)!=1 or f['error_code']!='contract_violation':d['reason']='Unsupported candidate recovery';return d,None,None
        binding=next(iter(bindings.values()))
        require('input' in binding,'Repair requires direct source input')
        d.update(eligible=True,reason='Operator must supply corrected integer',source=binding['input'],failed_step=sid,policy='candidate-input-repair/v1')
        return d,p,revisions
    binding=steps[sid]['bindings']['csv'];require('input' in binding,'Repair requires direct source input')
    d.update(eligible=True,reason='Invalid CSV input; inspect formatting or request corrected source',source=binding['input'],failed_step=sid,policy=POLICY)
    return d,p,revisions

def diagnose(c,rid):return inspect(c,rid)[0]

def normalize_format(text):
    """Repair only BOM and whitespace around exact headers/amounts; no numeric coercion."""
    try:rows=list(csv.reader(io.StringIO(text,newline=''),strict=True))
    except csv.Error as e:raise cap.ContractError('Malformed CSV requires corrected source') from e
    require(bool(rows) and len(rows[0])==2 and [x.strip().lstrip('\ufeff') for x in rows[0]]==['category','amount_cents'],'Header mismatch requires corrected source')
    cleaned=[['category','amount_cents']]
    for r in rows[1:]:
        if not r:continue
        require(len(r)==2 and r[0].strip() and re.fullmatch(r'-?[0-9]{1,12}',r[1].strip()),'Ambiguous/missing amount or row; supply corrected source')
        cleaned.append([r[0],r[1].strip()])
    out=io.StringIO(newline='');csv.writer(out,lineterminator='\n').writerows(cleaned);return out.getvalue()

def propose(c,rid,corrected=None):
    with intel.tx(c):
        d,p,revs=inspect(c,rid);require(d['eligible'],d['reason'])
        require(not c.execute('SELECT 1 FROM recovery_cases WHERE parent_run_id=?',(rid,)).fetchone(),'Recovery case already exists for run')
        old=p['inputs'][d['source']]['value']
        if d['policy']=='candidate-input-repair/v1':
            new=corrected
            require(type(new) is int and abs(new)<=10**9 and new!=old,'Supply a different bounded integer')
        else:
            new=normalize_format(old) if corrected is None else corrected
            require(isinstance(new,str) and new!=old,'Corrected source must differ from failed input')
            parsed=pes.parse(new);require(pes.verify_parse(new,parsed),'Corrected input did not pass parse proof')
        q=copy.deepcopy(p);q['inputs'][d['source']]['value']=new;nxt.check_plan(c,q)
        require(len(pes.json_text(q).encode())<=nxt.MAX_INPUT,'Recovery plan exceeds size limit')
        d['repair_mode']='format_only' if corrected is None else 'operator_supplied';d['original_source_sha256']=pes.digest(old if isinstance(old,str) else pes.json_text(old));d['replacement_source_sha256']=pes.digest(new if isinstance(new,str) else pes.json_text(new))
        ident='recovery-'+pes.digest(rid)[:32];child=ident+'-run';parent_sha=receipt_hash(c,rid)
        record={'case_id':ident,'parent_run_id':rid,'failure_id':d['failure']['failure_id'],'root_run_id':d['root_run_id'],'depth':d['depth']+1,'child_run_id':child,'parent_receipt_sha256':parent_sha,'policy':d['policy'],'diagnosis':d,'plan':q,'revisions':revs}
        sha=intel.fingerprint(record)
        c.execute('INSERT INTO recovery_cases(case_id,parent_run_id,failure_id,root_run_id,depth,child_run_id,parent_receipt_sha256,policy,diagnosis_json,plan_json,revisions_json,review_sha256) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',(ident,rid,record['failure_id'],record['root_run_id'],record['depth'],child,parent_sha,d['policy'],pes.json_text(d),pes.json_text(q),pes.json_text(revs),sha))
    return dict(record,review_sha256=sha,requires_approval=True)

def get_case(c,case):
    row=c.execute('SELECT * FROM recovery_cases WHERE case_id=?',(case,)).fetchone();require(row is not None,'Unknown recovery case')
    r=dict(row);r.pop('created_at');sha=r.pop('review_sha256')
    for k in ('diagnosis','plan','revisions'):r[k]=json.loads(r.pop(k+'_json'))
    require(intel.fingerprint(r)==sha,'Recovery review integrity mismatch');return dict(r,review_sha256=sha)

def validate_case(c,case):
    r=get_case(c,case);d,p,revs=inspect(c,r['parent_run_id']);require(d['eligible'],d['reason']);require(receipt_hash(c,r['parent_run_id'])==r['parent_receipt_sha256'] and revs==r['revisions'],'Stale recovery review');require(d['failure']['failure_id']==r['failure_id'] and d['root_run_id']==r['root_run_id'] and d['depth']+1==r['depth'],'Recovery lineage changed')
    q=copy.deepcopy(r['plan']);q['inputs'][d['source']]['value']=p['inputs'][d['source']]['value'];require(q==p,'Recovery may only replace the failed source');nxt.check_plan(c,r['plan']);return r

def approve(c,case,sha,actor):
    require(isinstance(actor,str) and bool(actor.strip()),'Operator identity required')
    with intel.tx(c):
        r=validate_case(c,case);require(sha==r['review_sha256'],'Approval fingerprint mismatch')
        c.execute('INSERT OR IGNORE INTO recovery_approvals(case_id,review_sha256,approved_by) VALUES(?,?,?)',(case,sha,actor))
    return {'case_id':case,'approved':True,'review_sha256':sha}

class RecoveryEngine(nxt.Engine):
    def __init__(self,c,case,child):super().__init__(c,child);self.case=case
    def show(self):
        return checked_result(self.c,get_case(self.c,self.case))
    def begin(self,p,raw,fingerprint):
        r=validate_case(self.c,self.case);a=self.c.execute('SELECT * FROM recovery_approvals WHERE case_id=?',(self.case,)).fetchone();require(a and a['review_sha256']==r['review_sha256'],'Exact recovery approval required');require(p==r['plan'] and self.run_id==r['child_run_id'],'Recovery plan mismatch')
        self.recovery=r;super().begin(p,raw,fingerprint);self.execute('UPDATE runs SET parent_run_id=? WHERE run_id=?',r['parent_run_id'],self.run_id);self.event('recovery_reentry',case_id=self.case,parent_run_id=r['parent_run_id'],failure_id=r['failure_id'],review_sha256=r['review_sha256'])
    def receipt(self,output,reason=None):
        r=self.recovery;status=self.execute('SELECT status FROM runs WHERE run_id=?',self.run_id).fetchone()[0];require(status in ('completed','failed'),'Nonterminal recovery')
        resolution=None
        if status=='completed':
            resolution=self.case+':resolution';ticket=self.run_id+':t:'+r['diagnosis']['failed_step'];require(self.execute("SELECT 1 FROM tickets WHERE ticket_id=? AND current_state='completed'",ticket).fetchone(),'Recovery proof absent')
            self.execute('INSERT INTO resolutions(resolution_id,failure_id,troubleshooting_run_id,troubleshooting_ticket_id,method,result_json) VALUES(?,?,?,?,?,?)',resolution,r['failure_id'],self.run_id,ticket,r['policy'],pes.json_text({'case_id':self.case,'replacement_source_sha256':r['diagnosis']['replacement_source_sha256'],'original_run_remains_failed':True}))
            self.execute("UPDATE failures SET status='resolved' WHERE failure_id=? AND status='open'",r['failure_id']);self.event('recovery_resolved',case_id=self.case,resolution_id=resolution)
        else:self.event('recovery_failed',case_id=self.case,reason=reason)
        self.execute('INSERT INTO recovery_outcomes(case_id,child_run_id,outcome,resolution_id) VALUES(?,?,?,?)',self.case,self.run_id,status,resolution)
        return super().receipt(output,reason)
    def extend_receipt(self,payload):
        super().extend_receipt(payload);r=self.recovery;payload['recovery']={'case_id':self.case,'parent_run_id':r['parent_run_id'],'failure_id':r['failure_id'],'root_run_id':r['root_run_id'],'depth':r['depth'],'parent_receipt_sha256':r['parent_receipt_sha256'],'review_sha256':r['review_sha256'],'policy':r['policy'],'diagnosis':r['diagnosis'],'approval':dict(self.execute('SELECT * FROM recovery_approvals WHERE case_id=?',self.case).fetchone()),'outcome':dict(self.execute('SELECT * FROM recovery_outcomes WHERE case_id=?',self.case).fetchone())}

def checked_result(c,r):
    outcome=c.execute("SELECT * FROM recovery_outcomes WHERE case_id=?",(r["case_id"],)).fetchone()
    require(outcome is not None,"Child run ID already exists without recovery outcome")
    result=nxt.Engine(c,r["child_run_id"]).show()
    require(result["run"]["parent_run_id"]==r["parent_run_id"] and result["run"]["status"]==outcome["outcome"] and result.get("recovery",{}).get("case_id")==r["case_id"] and result["recovery"]["review_sha256"]==r["review_sha256"],"Recovery outcome/receipt mismatch")
    return result

def execute(c,case):
    r=get_case(c,case);out=c.execute('SELECT * FROM recovery_outcomes WHERE case_id=?',(case,)).fetchone()
    if out:return checked_result(c,r)
    a=c.execute('SELECT review_sha256 FROM recovery_approvals WHERE case_id=?',(case,)).fetchone();require(a and a[0]==r['review_sha256'],'Exact recovery approval required')
    return RecoveryEngine(c,case,r['child_run_id']).orchestrate(r['plan'])

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--db',required=True);s=p.add_subparsers(dest='cmd',required=True);s.add_parser('migrate')
    q=s.add_parser('diagnose');q.add_argument('run');q=s.add_parser('propose');q.add_argument('run');q.add_argument('--corrected-csv');q=s.add_parser('approve');q.add_argument('case');q.add_argument('sha');q.add_argument('--actor',required=True);q=s.add_parser('execute');q.add_argument('case');q=s.add_parser('show');q.add_argument('case')
    a=p.parse_args();path=Path(a.db)
    try:
        require(path.is_file() and not path.samefile(pes.BASELINE),'Use a separate working database')
        if a.cmd=='migrate':install(path);return 0
        with closing(pes.connect(path)) as c:
            if a.cmd=='diagnose':result=diagnose(c,a.run)
            elif a.cmd=='propose':result=propose(c,a.run,pes.read_data(a.corrected_csv) if a.corrected_csv else None)
            elif a.cmd=='approve':result=approve(c,a.case,a.sha,a.actor)
            elif a.cmd=='execute':result=execute(c,a.case)
            else:result=get_case(c,a.case)
        print(json.dumps(result,indent=2,ensure_ascii=False));return 0
    except (ValueError,OSError,RuntimeError) as e:print(str(e),file=sys.stderr);return 1
if __name__=='__main__':sys.exit(main())
