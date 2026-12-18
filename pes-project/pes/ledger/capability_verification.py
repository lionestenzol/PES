"""Verify a narrow, pure integer expression contract without executing repository code."""
import ast, io, json, zipfile, hashlib
from . import pes; from . import ingestion as ing; from . import connectivity as con; from . import repository_bridge as repo
from .capabilities import ContractError, validate

PROFILE='pure-integer-expression/v1'
def install(c):
    c.execute("""CREATE TABLE IF NOT EXISTS candidate_verifications(
      verification_id TEXT PRIMARY KEY, candidate_id TEXT NOT NULL REFERENCES capability_candidates,
      profile TEXT NOT NULL, implementation_sha256 TEXT NOT NULL,
      evidence_json TEXT NOT NULL CHECK(json_valid(evidence_json)),
      status TEXT NOT NULL CHECK(status IN ('passed','failed')))""")
    for verb in ('UPDATE','DELETE'):
        c.execute(f"CREATE TRIGGER IF NOT EXISTS verification_no_{verb.lower()} BEFORE {verb} ON candidate_verifications BEGIN SELECT RAISE(ABORT,'immutable verification'); END")

def expression(node, names):
    if isinstance(node,ast.Name) and node.id in names:return ['input',node.id]
    if isinstance(node,ast.Constant) and type(node.value) is int and abs(node.value)<=10**9:return ['literal',node.value]
    if isinstance(node,ast.BinOp) and type(node.op) in (ast.Add,ast.Sub,ast.Mult):
        return [type(node.op).__name__,expression(node.left,names),expression(node.right,names)]
    raise ContractError('Expression outside approved profile')

def evaluate(expr,values):
    op=expr[0]
    if op=='input':return values[expr[1]]
    if op=='literal':return expr[1]
    a,b=evaluate(expr[1],values),evaluate(expr[2],values)
    r={'Add':lambda:a+b,'Sub':lambda:a-b,'Mult':lambda:a*b}[op]()
    if abs(r)>10**18:raise ContractError('Arithmetic limit')
    return r

def verify(c,candidate_id,spec):
    c.execute('BEGIN IMMEDIATE')
    try:
        install(c)
        row=c.execute("""SELECT q.*,s.grant_id,s.revision,s.source_sha256 FROM capability_candidates q
          JOIN ingestion_snapshots s USING(snapshot_id) WHERE candidate_id=?""",(candidate_id,)).fetchone()
        ing.require(row is not None,'Unknown candidate')
        g=con.get_grant(c,'file',{'grant_id':row['grant_id'],'revision':row['revision']})
        b=repo.snapshot(g)
        ing.require(g['expected_sha256']==row['source_sha256'],'Source identity mismatch')
        with zipfile.ZipFile(io.BytesIO(b)) as z:raw=z.read(row['path'])
        sha=hashlib.sha256(raw).hexdigest()
        ing.require(type(spec) is dict and set(spec)=={'inputs','output','cases','approved_by','permission'} and type(spec['approved_by']) is str and bool(spec['approved_by'].strip()) and spec['permission']=='verification_only','Explicit verification approval required')
        ing.require(type(spec['inputs']) is dict and all(type(k) is str and v=={'type':'integer'} for k,v in spec['inputs'].items()) and spec['output']=={'type':'integer'},'Integer contracts required')
        ing.require(type(spec['cases']) is list and 2<=len(spec['cases'])<=100,'Provide 2 to 100 expected cases')
        evidence={'spec':spec,'profile':PROFILE,'cases':[],'execution_authorized':False}
        status='failed'
        try:
            tree=ast.parse(raw)
            matches=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==row['qualified_name'] and n.lineno==row['line']]
            ing.require(len(matches)==1,'Only top-level synchronous functions supported')
            n=matches[0];a=n.args
            ing.require(not(n.decorator_list or a.posonlyargs or a.kwonlyargs or a.vararg or a.kwarg or a.defaults) and len(n.body)==1 and isinstance(n.body[0],ast.Return),'Only simple required-argument return functions supported')
            names=[x.arg for x in a.args]
            ing.require(set(names)==set(spec['inputs']) and all(isinstance(x.annotation,ast.Name) and x.annotation.id=='int' for x in a.args) and isinstance(n.returns,ast.Name) and n.returns.id=='int','Signature does not match integer contract')
            ing.require(len(list(ast.walk(n.body[0])))<=64,'Expression too complex')
            expr=expression(n.body[0].value,names);evidence['expression']=expr
            schema={'type':'object','properties':spec['inputs'],'required':names,'additionalProperties':False}
            seen=set()
            for case in spec['cases']:
                ing.require(type(case) is dict and set(case)=={'inputs','expected'},'Invalid case')
                validate(case['inputs'],schema);validate(case['expected'],spec['output'])
                ing.require(all(abs(v)<=10**9 for v in case['inputs'].values()),'Input limit')
                seen.add(pes.json_text(case['inputs']))
                actual=evaluate(expr,case['inputs'])
                evidence['cases'].append({'inputs':case['inputs'],'expected':case['expected'],'actual':actual,'pass':actual==case['expected']})
            ing.require(len(seen)>=2,'Distinct cases required')
            try:validate({**spec['cases'][0]['inputs'],'unexpected':0},schema)
            except ContractError:evidence['invalid_input_rejected']=True
            else:raise ContractError('Failure case accepted')
            ing.require(all(x['pass'] for x in evidence['cases']),'Expected result mismatch')
            status='passed'
        except ContractError as e:evidence['error']=str(e)
        data=pes.json_text(evidence);vid=ing.key(candidate_id,PROFILE,sha,data)
        c.execute('INSERT OR IGNORE INTO candidate_verifications VALUES(?,?,?,?,?,?)',(vid,candidate_id,PROFILE,sha,data,status))
        c.commit()
        return {'verification_id':vid,'status':status,'evidence':evidence}
    except BaseException:c.rollback();raise
