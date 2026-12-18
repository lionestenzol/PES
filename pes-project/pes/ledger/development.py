"""PES 0.8: self-audit and approved, fixture-verified implementation mapping.
No arbitrary code execution, source edits, or automatic capability promotion.
"""
import argparse, hashlib, json, sqlite3, sys, uuid
from contextlib import closing
from pathlib import Path
from . import pes; from . import pes_next as nxt; from . import capabilities as cap; from . import resilience; from . import intelligence as intel; from . import index_code
ROOT=Path(__file__).resolve().parent
POLICY='verify-implementation-map/v1'
TABLES=('development_audits','development_proposals','development_approvals','development_outcomes')

def require(condition, msg):
    if not condition: raise cap.ContractError(msg)

def digest(obj): return pes.digest(pes.json_text(obj))

def snapshot():
    # Pin installed Python and migration sources, not mutable databases or receipts.
    paths=sorted(list(ROOT.glob('*.py'))+list((ROOT/'migrations').glob('*.sql')))
    return {p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}

def install(path):
    require(not Path(path).samefile(pes.BASELINE),'Use separate working database')
    resilience.install(path)
    with closing(pes.connect(path)) as c,intel.tx(c):
        for s in (ROOT/'migrations/008_development.sql').read_text().split(';'):
            if s.strip():c.execute(s)
        for t in TABLES:
            for verb in ('UPDATE','DELETE'):
                c.execute(f"CREATE TRIGGER IF NOT EXISTS {t}_no_{verb.lower()} BEFORE {verb} ON {t} BEGIN SELECT RAISE(ABORT,'development history is append-only'); END")
        c.execute("INSERT OR IGNORE INTO schema_migrations(version,description) VALUES(8,'Governed self-audit and verified implementation mapping')")
        for code,ts in {'4.3':TABLES,'3.13':['development_outcomes'],'3.7':['development_proposals'],'3.14':['development_outcomes']}.items():
            for t in ts:c.execute('INSERT OR IGNORE INTO storage_map VALUES(?,?,?)',(pes.VERSION+':'+code,t,'Runtime 0.8 additive storage'))

def refs_for(op):
    revision=op.fingerprint()
    return [{'ref_id':'devmap:'+digest([code,op.id,revision,fn.__name__]),'component_id':pes.VERSION+':'+code,'kind':'code','locator':'capabilities.py:'+fn.__name__,'revision':revision} for code,fn in [('3.11',op.handler),('3.13',op.verifier)]]

def missing_refs(c,op):
    missing=[]
    for ref in refs_for(op):
        row=c.execute('SELECT * FROM implementation_refs WHERE ref_id=?',(ref['ref_id'],)).fetchone()
        if row:
            require(all(row[k]==v for k,v in ref.items()) and row['verification_status']=='verified','Conflicting implementation reference')
        else:missing.append(ref)
    return missing

def findings(c):
    out=[]
    for oid in sorted(cap.CAPS):
        try:
            op=cap.resolve(c,oid);missing=missing_refs(c,op)
            out.append({'operation':oid,'revision':op.fingerprint(),'status':'mapping_gap' if missing else 'mapped','missing_refs':missing})
        except cap.ContractError as e:out.append({'operation':oid,'status':'blocked','reason':str(e)})
    return out

def audit(c):
    before=snapshot();scan=index_code.scan(ROOT);require(before==snapshot(),'Source changed during audit')
    index_code.store(c,scan)
    with intel.tx(c):
        report={'format':'pes/development-audit/v1','policy':POLICY,'source_snapshot':before,'scan_id':scan['scan_id'],'symbol_count':len(scan['symbols']),'scan_errors':scan['errors'],'scan_truncated':scan['truncated'],'components':[dict(x) for x in c.execute('SELECT * FROM v_component_coverage ORDER BY code')],'findings':findings(c),'scope':'Missing current handler/verifier mappings for approved local operations; absence of a reference is not proof of absent implementation.'}
        aid='audit-'+uuid.uuid4().hex
        c.execute('INSERT INTO development_audits(audit_id,scan_id,report_json,report_sha256) VALUES(?,?,?,?)',(aid,scan['scan_id'],pes.json_text(report),digest(report)))
    return {'audit_id':aid,'report_sha256':digest(report),**report}

def get_audit(c,aid):
    row=c.execute('SELECT * FROM development_audits WHERE audit_id=?',(aid,)).fetchone();require(row,'Unknown audit')
    report=json.loads(row['report_json']);require(digest(report)==row['report_sha256'] and report['scan_id']==row['scan_id'],'Audit integrity mismatch')
    return report

def fixture_plan(c,oid):
    op=cap.resolve(c,oid);args,expected=cap.fixtures()[oid]
    p={'format':nxt.FORMAT,'intent':'Verify installed PES capability '+oid+' against its synthetic fixture','inputs':{k:{'type':t,'value':args[k]} for k,t in op.ports.items()},'steps':[{'id':'verify','operation':oid,'bindings':{k:{'input':k} for k in op.ports}}],'outputs':{'result':{'step':'verify'}}}
    nxt.check_plan(c,p);cap.validate(expected,cap.TYPES[op.output][1]);return p,expected

def make_review(c,aid,oid):
    report=get_audit(c,aid);require(report['source_snapshot']==snapshot(),'Stale audit source snapshot')
    require(not report['scan_errors'] and not report['scan_truncated'],'Incomplete static scan; review manually')
    op=cap.resolve(c,oid);require(oid in cap.fixtures(),'No approved synthetic fixture')
    missing=missing_refs(c,op);require(missing,'No current mapping gap')
    f=next((x for x in report['findings'] if x['operation']==oid),None)
    require(f and f['status']=='mapping_gap' and f['missing_refs']==missing and f['revision']==op.fingerprint(),'Audit finding is stale')
    for ref in missing:
        fn=ref['locator'].split(':',1)[1]
        require(c.execute('SELECT 1 FROM code_symbols WHERE scan_id=? AND relative_path=? AND qualified_name=? AND source_sha256=?',(report['scan_id'],'capabilities.py',fn,report['source_snapshot']['capabilities.py'])).fetchone(),'Function not observed by static scan')
    p,expected=fixture_plan(c,oid)
    return {'format':'pes/development-review/v1','policy':POLICY,'audit_id':aid,'audit_sha256':digest(report),'operation':oid,'revision':op.fingerprint(),'source_snapshot':report['source_snapshot'],'plan':p,'expected_result':expected,'refs':missing,'scope':'Register fixture-verified implementation references only; no code changes.'}

def propose(c,aid,oid):
    with intel.tx(c):
        review=make_review(c,aid,oid);sha=digest(review);pid='dev-'+sha[:32];rid='verify-'+sha[:32]
        c.execute('INSERT OR IGNORE INTO development_proposals(proposal_id,audit_id,run_id,review_json,review_sha256) VALUES(?,?,?,?,?)',(pid,aid,rid,pes.json_text(review),sha))
        return get_proposal(c,pid)

def get_proposal(c,pid):
    row=c.execute('SELECT * FROM development_proposals WHERE proposal_id=?',(pid,)).fetchone();require(row,'Unknown proposal')
    review=json.loads(row['review_json']);sha=digest(review)
    require(sha==row['review_sha256'] and pid=='dev-'+sha[:32] and row['run_id']=='verify-'+sha[:32] and review['audit_id']==row['audit_id'],'Proposal integrity mismatch')
    return {'proposal_id':pid,'run_id':row['run_id'],'review_sha256':sha,'review':review}

def validate_review(c,p):
    r=p['review'];require(make_review(c,r['audit_id'],r['operation'])==r,'Stale or changed proposal')

def approve(c,pid,sha,actor):
    require(isinstance(actor,str) and bool(actor.strip()),'Operator identity required')
    with intel.tx(c):
        p=get_proposal(c,pid);require(sha==p['review_sha256'],'Approval fingerprint mismatch');validate_review(c,p)
        c.execute('INSERT OR IGNORE INTO development_approvals(proposal_id,review_sha256,approved_by) VALUES(?,?,?)',(pid,sha,actor))
    return {'proposal_id':pid,'approved':True,'review_sha256':sha}

def checked_result(c,p):
    outcome=c.execute('SELECT * FROM development_outcomes WHERE proposal_id=?',(p['proposal_id'],)).fetchone();require(outcome,'Run exists without development outcome')
    r=nxt.Engine(c,p['run_id']).show();d=r.get('development',{})
    require(d.get('proposal_id')==p['proposal_id'] and d.get('review_sha256')==p['review_sha256'] and d.get('outcome')==dict(outcome),'Development receipt mismatch')
    return r

class DevelopmentEngine(nxt.Engine):
    def __init__(self,c,p):super().__init__(c,p['run_id']);self.p=p
    def show(self):return checked_result(self.c,self.p)
    def begin(self,p,raw,fingerprint):
        review=get_proposal(self.c,self.p['proposal_id']);require(review==self.p,'Proposal changed');validate_review(self.c,review)
        a=self.c.execute('SELECT * FROM development_approvals WHERE proposal_id=?',(review['proposal_id'],)).fetchone()
        require(a and a['review_sha256']==review['review_sha256'],'Exact development approval required')
        require(p==review['review']['plan'],'Development plan mismatch')
        super().begin(p,raw,fingerprint);self.event('development_verification',proposal_id=review['proposal_id'],review_sha256=review['review_sha256'])
    def receipt(self,output,reason=None):
        p=self.p;r=p['review'];status=self.c.execute('SELECT status FROM runs WHERE run_id=?',(self.run_id,)).fetchone()[0];refs=[]
        # A completed ticket alone is insufficient: compare an independently fixed expected fixture value.
        accepted=status=='completed' and output=={'result':r['expected_result']}
        if accepted:
            validate_review(self.c,p)
            tid=self.run_id+':t:verify'
            proof=self.c.execute("SELECT count(*) FROM proof_checks p JOIN attempts a USING(attempt_id) JOIN tickets t USING(ticket_id) WHERE t.ticket_id=? AND t.current_state='completed' AND a.status='succeeded' AND p.result='pass'",(tid,)).fetchone()[0]
            require(proof>0,'Accepted fixture lacks passing proof')
            for ref in r['refs']:
                self.c.execute('INSERT INTO implementation_refs(ref_id,component_id,kind,locator,revision,verification_status,notes) VALUES(?,?,?,?,?,\'verified\',?)',tuple(ref[k] for k in ('ref_id','component_id','kind','locator','revision'))+(pes.json_text({'scope':'synthetic fixture, not complete component verification','operation':r['operation'],'proposal_id':p['proposal_id'],'run_id':self.run_id}),))
                refs.append(ref['ref_id'])
        outcome='applied' if accepted else 'rejected';why='Fixture and proof passed' if accepted else (reason or 'Fixture result differed from expected')
        self.c.execute('INSERT INTO development_outcomes(proposal_id,run_id,outcome,reason,refs_json) VALUES(?,?,?,?,?)',(p['proposal_id'],self.run_id,outcome,why,pes.json_text(refs)))
        self.event('development_'+outcome,proposal_id=p['proposal_id'],refs=refs,reason=why)
        return super().receipt(output,reason)
    def extend_receipt(self,payload):
        super().extend_receipt(payload);p=self.p
        payload['development']={'proposal_id':p['proposal_id'],'review_sha256':p['review_sha256'],'review':p['review'],'approval':dict(self.c.execute('SELECT * FROM development_approvals WHERE proposal_id=?',(p['proposal_id'],)).fetchone()),'outcome':dict(self.c.execute('SELECT * FROM development_outcomes WHERE proposal_id=?',(p['proposal_id'],)).fetchone())}

def execute(c,pid):
    p=get_proposal(c,pid)
    if c.execute('SELECT 1 FROM development_outcomes WHERE proposal_id=?',(pid,)).fetchone():return checked_result(c,p)
    a=c.execute('SELECT review_sha256 FROM development_approvals WHERE proposal_id=?',(pid,)).fetchone();require(a and a[0]==p['review_sha256'],'Exact development approval required')
    return DevelopmentEngine(c,p).orchestrate(p['review']['plan'])

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--db',required=True);s=p.add_subparsers(dest='cmd',required=True)
    s.add_parser('migrate');s.add_parser('audit');q=s.add_parser('propose');q.add_argument('audit');q.add_argument('operation');q=s.add_parser('approve');q.add_argument('proposal');q.add_argument('sha');q.add_argument('--actor',required=True);q=s.add_parser('execute');q.add_argument('proposal');q=s.add_parser('show');q.add_argument('proposal')
    a=p.parse_args();path=Path(a.db)
    try:
        require(path.is_file() and not path.samefile(pes.BASELINE),'Use a separate working database')
        if a.cmd=='migrate':install(path);return 0
        with closing(pes.connect(path)) as c:
            if a.cmd=='audit':result=audit(c)
            elif a.cmd=='propose':result=propose(c,a.audit,a.operation)
            elif a.cmd=='approve':result=approve(c,a.proposal,a.sha,a.actor)
            elif a.cmd=='execute':result=execute(c,a.proposal)
            else:result=get_proposal(c,a.proposal)
        print(json.dumps(result,indent=2,ensure_ascii=False));return 0
    except (ValueError,OSError,sqlite3.Error,RuntimeError) as e:print(str(e),file=sys.stderr);return 1
if __name__=='__main__':sys.exit(main())
