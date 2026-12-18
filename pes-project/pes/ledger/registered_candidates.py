"""Governed registration of verified restricted expressions; no dynamic Python execution."""
import hashlib,json
from pathlib import Path
from . import capabilities as cap; from . import pes; from . import ingestion as ing; from . import connectivity as base
from . import repository_bridge as prior
from . import capability_verification as v

Connector=prior.Connector
executor=prior.executor
get_grant=prior.get_grant
def read(*args):return prior.read(*args)
def verify(*args):return prior.verify(*args)
table=prior.table
PREFIX='candidate:'
def types(vid,names):
    ports={n:vid+':input:'+n for n in names}
    output=vid+':output'
    for t in [*ports.values(),output]:cap.TYPES[t]=('Bounded expression integer',{'type':'integer'})
    return ports,output
def hydrate(c):
    if c.execute("SELECT 1 FROM sqlite_master WHERE name='registered_candidates' AND type='table'").fetchone():
        for r in c.execute("SELECT verification_id,evidence_json FROM registered_candidates JOIN candidate_verifications USING(verification_id)"):
            types(r[0],json.loads(r[1])['spec']['inputs'])
def install(c):
    c.execute("""CREATE TABLE IF NOT EXISTS registered_candidates(
       operation_id TEXT PRIMARY KEY REFERENCES operations, verification_id TEXT NOT NULL UNIQUE REFERENCES candidate_verifications,
       approved_by TEXT NOT NULL, fingerprint TEXT NOT NULL)""")
    for verb in ('UPDATE','DELETE'):
        c.execute(f"CREATE TRIGGER IF NOT EXISTS registration_no_{verb.lower()} BEFORE {verb} ON registered_candidates BEGIN SELECT RAISE(ABORT,'immutable registration'); END")
def load(c,vid):
    r=c.execute("""SELECT v.*,q.qualified_name,q.path,s.grant_id,s.revision,s.source_sha256
      FROM candidate_verifications v JOIN capability_candidates q USING(candidate_id)
      JOIN ingestion_snapshots s USING(snapshot_id) WHERE verification_id=?""",(vid,)).fetchone()
    ing.require(r and r['status']=='passed' and r['profile']==v.PROFILE,'Passed verification required')
    e=json.loads(r['evidence_json'])
    ing.require(ing.key(r['candidate_id'],v.PROFILE,r['implementation_sha256'],r['evidence_json'])==vid,'Verification identity mismatch')
    g=base.get_grant(c,'file',{'grant_id':r['grant_id'],'revision':r['revision']})
    ing.require(g['expected_sha256']==r['source_sha256'],'Source identity mismatch')
    try:prior.snapshot(g)
    except OSError as exc:raise cap.ContractError('Pinned source unavailable') from exc
    return r,e
def make(c,vid):
    r,e=load(c,vid);ports,out=types(vid,e['spec']['inputs'])
    expr=e['expression']
    def handler(a):
        if any(abs(x)>10**9 for x in a.values()):raise cap.ContractError('Input limit')
        return v.evaluate(expr,a)
    def verifier(a,result):
        # Independent polynomial expansion of the restricted expression.
        def polynomial(x):
            if x[0]=='input':return {(x[1],):1}
            if x[0]=='literal':return {():x[1]}
            l,k=polynomial(x[1]),polynomial(x[2]);p={}
            if x[0]=='Mult':
                for i,m in l.items():
                    for j,n in k.items():
                        t=tuple(sorted(i+j));p[t]=p.get(t,0)+m*n
                        if len(p)>4096:raise cap.ContractError('Proof expression exceeds term limit')
            else:
                p=dict(l)
                for j,n in k.items():p[j]=p.get(j,0)+(n if x[0]=='Add' else -n)
            return p
        import math
        return result==sum(coef*math.prod(a[n] for n in term) for term,coef in polynomial(expr).items())
    class Registered(cap.Capability):
        def fingerprint(self):
            h=hashlib.sha256()
            for p in (__file__,v.__file__,cap.__file__):h.update(Path(p).read_bytes())
            h.update(vid.encode());return h.hexdigest()
    return Registered(PREFIX+vid, r['qualified_name'],ports,out,handler,verifier,'Independent polynomial reconciliation')
def register(c,vid,approved_by):
    ing.require(isinstance(approved_by,str) and approved_by.strip(),'Explicit execution approval required')
    # Reproduce verification before registration, using original expected cases.
    r,e=load(c,vid)
    ing.require(v.verify(c,r['candidate_id'],e['spec'])['verification_id']==vid,'Verification replay mismatch')
    c.execute('BEGIN IMMEDIATE')
    try:
        install(c);op=make(c,vid)
        for case in e['spec']['cases']:
            actual=op.handler(case['inputs'])
            ing.require(actual==case['expected'] and op.verifier(case['inputs'],actual),'Independent registration proof failed')
        for t in [*op.ports.values(),op.output]:c.execute('INSERT OR IGNORE INTO data_types VALUES(?,?,?)',(t,cap.TYPES[t][0],pes.json_text(cap.TYPES[t][1])))
        c.execute('INSERT OR IGNORE INTO operations VALUES(?,?,?,?,?,1,1)',(op.id,op.label,'local:handler',pes.json_text(op.input_schema()),pes.json_text(cap.TYPES[op.output][1])))
        c.execute('INSERT OR IGNORE INTO capability_contracts VALUES(?,?,?,?,?,?,?)',(op.id,op.output,'verifier',op.proof,op.fingerprint(),'verified',vid))
        for n,t in op.ports.items():c.execute('INSERT OR IGNORE INTO capability_ports VALUES(?,?,?)',(op.id,n,t))
        c.execute('INSERT OR IGNORE INTO executor_operations VALUES(?,?)',(cap.EXECUTOR,op.id))
        c.execute('INSERT OR IGNORE INTO registered_candidates VALUES(?,?,?,?)',(op.id,vid,approved_by,op.fingerprint()))
        resolve(c,op.id);c.commit();return op
    except BaseException:c.rollback();raise
def resolve(c,opid):
    if not opid.startswith(PREFIX):return prior.resolve(c,opid)
    ing.require(c.execute("SELECT 1 FROM sqlite_master WHERE name='registered_candidates'").fetchone(),'Registration missing')
    r=c.execute("""SELECT r.*,o.*,a.* FROM registered_candidates r JOIN operations o USING(operation_id)
      JOIN capability_contracts a USING(operation_id) JOIN executor_operations x USING(operation_id)
      JOIN executors e USING(executor_id) WHERE r.operation_id=? AND e.executor_id=? AND e.enabled=1""",(opid,cap.EXECUTOR)).fetchone()
    ing.require(r is not None,'Registration missing')
    op=make(c,r['verification_id'])
    ing.require(op.id==opid and r['fingerprint']==r['implementation_sha256']==op.fingerprint() and r['verification_status']=='verified' and r['handler_ref']=='local:handler' and r['validator_ref']=='verifier' and r['deterministic']==1 and r['output_type_id']==op.output and r['input_schema_json']==pes.json_text(op.input_schema()) and r['output_schema_json']==pes.json_text(cap.TYPES[op.output][1]) and dict(c.execute('SELECT port_name,type_id FROM capability_ports WHERE operation_id=?',(opid,)))==op.ports,'Registry mismatch')
    for t in [*op.ports.values(),op.output]:
        ing.require(c.execute('SELECT schema_json FROM data_types WHERE type_id=?',(t,)).fetchone()[0]==pes.json_text(cap.TYPES[t][1]),'Type mismatch')
    return op
