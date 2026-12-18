"""Opt-in bounded schema discovery, no row reads or arbitrary SQL."""
import hashlib, ast, io, zipfile, stat
from pathlib import PurePosixPath
from . import index_code
from pathlib import Path
from contextlib import closing
from . import sqlite_discovery as prior
from . import connectivity as base
from . import capabilities as cap
from . import pes

TYPE='connector.python.repository.grant/v1'
OP='connector.python.repository/v1'
OUT='python.repository/v1'
EXEC='external:python-repository/v1'
S={'type':'string'}
I={'type':'integer'}
def obj(fields):return {'type':'object','properties':fields,'required':list(fields),'additionalProperties':False}
def arr(item):return {'type':'array','items':item}
cap.TYPES[TYPE]=('Approved Python ZIP snapshot',cap.TYPES[prior.TYPE][1])
cap.TYPES[OUT]=('Static Python repository inventory',arr(obj({'path':S,'sha256':S,'classes':arr(S),'functions':arr(S),'imports':arr(S),'calls':arr(S)})))
class Discovery(prior.Discovery):
    @property
    def id(self):return OP
    @property
    def executor(self):return EXEC
    @property
    def label(self):return 'Map Python repository without execution'
    @property
    def ports(self):return {'source':TYPE}
    @property
    def output(self):return OUT
    @property
    def proof(self):return 'Re-read pinned snapshot and reconcile full metadata inventory'
    def fingerprint(self):return hashlib.sha256(Path(__file__).read_bytes()+Path(prior.__file__).read_bytes()+Path(base.__file__).read_bytes()+Path(cap.__file__).read_bytes()+Path(index_code.__file__).read_bytes()).hexdigest()
X=Discovery('file')
def snapshot(g):
    p=Path(g['locator'])
    if p.resolve(strict=True)!=p or not p.is_file():raise cap.ContractError('Archive locator changed')
    with p.open('rb') as f:b=f.read(g['max_bytes']+1)
    if len(b)>g['max_bytes'] or hashlib.sha256(b).hexdigest()!=g['expected_sha256']:raise cap.ContractError('Archive changed or oversized')
    return b

def inspect(b, reverse=False):
    out=[]
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        members=z.infolist()
        if len(members)>200 or sum(m.file_size for m in members)>1048576:raise cap.ContractError('Archive exceeds inventory limits')
        seen=set()
        for m in (reversed(members) if reverse else members):
            path=PurePosixPath(m.filename)
            if path.is_absolute() or '..' in path.parts or '\\' in m.filename or str(path) in seen or stat.S_ISLNK(m.external_attr>>16):raise cap.ContractError('Unsafe or duplicate archive path')
            seen.add(str(path))
            if m.is_dir() or path.suffix!='.py':continue
            if m.file_size>index_code.MAX_BYTES:raise cap.ContractError('Python file exceeds limit')
            raw=z.read(m);tree=ast.parse(raw,filename=str(path));sha=hashlib.sha256(raw).hexdigest()
            imports=sorted({x.name for n in ast.walk(tree) if isinstance(n,ast.Import) for x in n.names}|{('.'*n.level)+(n.module or '') for n in ast.walk(tree) if isinstance(n,ast.ImportFrom)})
            v=index_code.Visitor(str(path),sha,imports);v.visit(tree)
            classes=[]
            class Classes(ast.NodeVisitor):
                def __init__(self):self.stack=[]
                def visit_ClassDef(self,n):
                    self.stack.append(n.name);classes.append('.'.join(self.stack));self.generic_visit(n);self.stack.pop()
                def visit_FunctionDef(self,n):
                    self.stack.append(n.name);self.generic_visit(n);self.stack.pop()
                visit_AsyncFunctionDef=visit_FunctionDef
            Classes().visit(tree)
            out.append({'path':str(path),'sha256':sha,'classes':sorted(classes),'functions':sorted(x['qualified_name'] for x in v.rows),'imports':imports,'calls':sorted({x for r in v.rows for x in r['calls']})})
        if not out:raise cap.ContractError('No Python source files')
    out.sort(key=lambda x:x['path'])
    cap.validate(out,cap.TYPES[OUT][1]);return out
def install(c):
    c.execute('BEGIN IMMEDIATE')
    try:
        for t in (TYPE,OUT):c.execute('INSERT OR IGNORE INTO data_types VALUES(?,?,?)',(t,cap.TYPES[t][0],pes.json_text(cap.TYPES[t][1])))
        c.execute("INSERT OR IGNORE INTO objects(object_id,object_type,label) VALUES(?,'executor',?)",(EXEC,X.label))
        c.execute("INSERT OR IGNORE INTO executors VALUES(?,'tool',?,1)",(EXEC,EXEC))
        c.execute('INSERT OR IGNORE INTO operations VALUES(?,?,?,?,?,0,1)',(OP,X.label,'connector:python-repository',pes.json_text(X.input_schema()),pes.json_text(cap.TYPES[OUT][1])))
        c.execute('INSERT OR IGNORE INTO capability_contracts VALUES(?,?,?,?,?,?,?)',(OP,OUT,'verifier',X.proof,X.fingerprint(),'verified','python-repository-fixture/v1'))
        c.execute('INSERT OR IGNORE INTO capability_ports VALUES(?,?,?)',(OP,'source',TYPE))
        c.execute('INSERT OR IGNORE INTO executor_operations VALUES(?,?)',(EXEC,OP))
        c.commit()
    except BaseException:c.rollback();raise
def resolve(c,op):
    if op!=OP:return prior.resolve(c,op)
    r=c.execute('SELECT o.*,a.* FROM operations o JOIN capability_contracts a USING(operation_id) JOIN executor_operations e USING(operation_id) JOIN executors z USING(executor_id) WHERE o.operation_id=? AND z.executor_id=? AND z.enabled=1',(OP,EXEC)).fetchone()
    if not r or r['verification_status']!='verified' or r['implementation_sha256']!=X.fingerprint() or r['handler_ref']!='connector:python-repository' or r['validator_ref']!='verifier' or r['deterministic']!=0 or r['input_schema_json']!=pes.json_text(X.input_schema()) or r['output_schema_json']!=pes.json_text(cap.TYPES[OUT][1]) or r['output_type_id']!=OUT or dict(c.execute('SELECT port_name,type_id FROM capability_ports WHERE operation_id=?',(OP,)))!=X.ports:raise cap.ContractError('Schema contract mismatch')
    for t in (TYPE,OUT):
        row=c.execute('SELECT schema_json FROM data_types WHERE type_id=?',(t,)).fetchone()
        if not row or row[0]!=pes.json_text(cap.TYPES[t][1]):raise cap.ContractError('Type mismatch')
    if not c.execute("SELECT 1 FROM connector_grants g WHERE kind='file' AND NOT EXISTS(SELECT 1 FROM connector_revocations r WHERE r.grant_id=g.grant_id AND r.revision=g.revision)").fetchone():raise cap.ContractError('No active file grant')
    return X
def grant(c,grant_id,path,approved_by):
    p=Path(path).resolve(strict=True)
    if p.samefile(Path(c.execute('PRAGMA database_list').fetchone()[2])):raise cap.ContractError('Separate source required')
    with p.open('rb') as f:b=f.read(base.LIMIT+1)
    sha=hashlib.sha256(b).hexdigest()
    inspect(snapshot({'locator':str(p),'max_bytes':base.LIMIT,'expected_sha256':sha}))
    ref=base.grant(c,'file',grant_id,str(p),approved_by)
    if base.get_grant(c,'file',ref['value'])['expected_sha256']!=sha:raise cap.ContractError('Source changed')
    return {'type':TYPE,'value':ref['value']}
executor=base.executor
def read(op,c,run,ticket,attempt,a):
    if op.id!=OP:return prior.read(op,c,run,ticket,attempt,a)
    g=base.get_grant(c,'file',a['source'])
    b=snapshot(g)
    result=inspect(b)
    c.execute("INSERT INTO connector_observations(run_id,ticket_id,attempt_id,grant_id,revision,kind,status,byte_count,body_sha256) VALUES(?,?,?,?,?,'file','observed',?,?)",(run,ticket,attempt,g['grant_id'],g['revision'],len(b),hashlib.sha256(b).hexdigest()))
    return result
def verify(op,c,attempt,a,result):
    if op.id!=OP:return prior.verify(op,c,attempt,a,result)
    g=base.get_grant(c,'file',a['source']);b=snapshot(g)
    r=c.execute('SELECT * FROM connector_observations WHERE attempt_id=? ORDER BY observation_id DESC LIMIT 1',(attempt,)).fetchone()
    return bool(r and r['status']=='observed' and r['grant_id']==g['grant_id'] and r['revision']==g['revision'] and r['byte_count']==len(b) and r['body_sha256']==hashlib.sha256(b).hexdigest() and result==inspect(b,True))
Connector=base.Connector
get_grant=base.get_grant
table=base.table
