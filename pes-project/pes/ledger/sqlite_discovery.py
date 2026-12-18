"""Opt-in bounded schema discovery, no row reads or arbitrary SQL."""
import hashlib, sqlite3
from pathlib import Path
from contextlib import closing
from . import sqlite_bridge as prior
from . import connectivity as base
from . import capabilities as cap
from . import pes

TYPE='connector.sqlite.schema.grant/v1'
OP='connector.sqlite.schema/v1'
OUT='sqlite.schema/v1'
EXEC='external:sqlite-schema/v1'
S={'type':'string'}
I={'type':'integer'}
def obj(fields):return {'type':'object','properties':fields,'required':list(fields),'additionalProperties':False}
def arr(item):return {'type':'array','items':item}
cap.TYPES[TYPE]=('Approved schema snapshot',cap.TYPES[prior.TYPE][1])
cap.TYPES[OUT]=('SQLite ordinary table inventory',arr(obj({'name':S,'columns':arr(obj({'name':S,'type':S,'notnull':I,'pk':I,'hidden':I})),'foreign_keys':arr(obj({'id':I,'seq':I,'table':S,'from':S,'to':S}))})))
class Discovery(prior.SQLiteExpenses):
    @property
    def id(self):return OP
    @property
    def executor(self):return EXEC
    @property
    def label(self):return 'Discover SQLite tables, columns and foreign keys'
    @property
    def ports(self):return {'source':TYPE}
    @property
    def output(self):return OUT
    @property
    def proof(self):return 'Re-read pinned snapshot and reconcile full metadata inventory'
    def fingerprint(self):return hashlib.sha256(Path(__file__).read_bytes()+Path(prior.__file__).read_bytes()+Path(base.__file__).read_bytes()+Path(cap.__file__).read_bytes()).hexdigest()
X=Discovery('file')
def inspect(b, reverse=False):
    with closing(sqlite3.connect(':memory:')) as db:
        db.deserialize(b)
        db.execute('PRAGMA trusted_schema=OFF')
        db.execute('PRAGMA query_only=ON')
        n=[0]
        def tick():
            n[0]+=1
            return n[0]>1000
        db.set_progress_handler(tick,1000)
        if db.execute('PRAGMA integrity_check(1)').fetchone()[0]!='ok':raise cap.ContractError('Invalid SQLite snapshot')
        tables=[r[0] for r in db.execute("SELECT name FROM pragma_table_list WHERE schema='main' AND type='table' AND substr(name,1,7)!='sqlite_' ORDER BY name")]
        if len(tables)>100:raise cap.ContractError('Too many tables')
        out=[]
        for name in (reversed(tables) if reverse else tables):
            cols=[dict(zip(('name','type','notnull','pk','hidden'),r)) for r in db.execute('SELECT name,type,"notnull",pk,hidden FROM pragma_table_xinfo(?,?) ORDER BY cid',(name,'main'))]
            fks=[dict(zip(('id','seq','table','from','to'),r)) for r in db.execute('SELECT id,seq,"table","from",coalesce("to",\'\') FROM pragma_foreign_key_list(?,?) ORDER BY id,seq',(name,'main'))]
            out.append({'name':name,'columns':cols,'foreign_keys':fks})
        out.sort(key=lambda x:x['name'])
        cap.validate(out,cap.TYPES[OUT][1])
        return out
def install(c):
    c.execute('BEGIN IMMEDIATE')
    try:
        for t in (TYPE,OUT):c.execute('INSERT OR IGNORE INTO data_types VALUES(?,?,?)',(t,cap.TYPES[t][0],pes.json_text(cap.TYPES[t][1])))
        c.execute("INSERT OR IGNORE INTO objects(object_id,object_type,label) VALUES(?,'executor',?)",(EXEC,X.label))
        c.execute("INSERT OR IGNORE INTO executors VALUES(?,'tool',?,1)",(EXEC,EXEC))
        c.execute('INSERT OR IGNORE INTO operations VALUES(?,?,?,?,?,0,1)',(OP,X.label,'connector:sqlite-schema',pes.json_text(X.input_schema()),pes.json_text(cap.TYPES[OUT][1])))
        c.execute('INSERT OR IGNORE INTO capability_contracts VALUES(?,?,?,?,?,?,?)',(OP,OUT,'verifier',X.proof,X.fingerprint(),'verified','sqlite-schema-fixture/v1'))
        c.execute('INSERT OR IGNORE INTO capability_ports VALUES(?,?,?)',(OP,'source',TYPE))
        c.execute('INSERT OR IGNORE INTO executor_operations VALUES(?,?)',(EXEC,OP))
        c.commit()
    except BaseException:c.rollback();raise
def resolve(c,op):
    if op!=OP:return prior.resolve(c,op)
    r=c.execute('SELECT o.*,a.* FROM operations o JOIN capability_contracts a USING(operation_id) JOIN executor_operations e USING(operation_id) JOIN executors z USING(executor_id) WHERE o.operation_id=? AND z.executor_id=? AND z.enabled=1',(OP,EXEC)).fetchone()
    if not r or r['verification_status']!='verified' or r['implementation_sha256']!=X.fingerprint() or r['handler_ref']!='connector:sqlite-schema' or r['validator_ref']!='verifier' or r['deterministic']!=0 or r['input_schema_json']!=pes.json_text(X.input_schema()) or r['output_schema_json']!=pes.json_text(cap.TYPES[OUT][1]) or r['output_type_id']!=OUT or dict(c.execute('SELECT port_name,type_id FROM capability_ports WHERE operation_id=?',(OP,)))!=X.ports:raise cap.ContractError('Schema contract mismatch')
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
    inspect(prior.snapshot({'locator':str(p),'max_bytes':base.LIMIT,'expected_sha256':sha}))
    ref=base.grant(c,'file',grant_id,str(p),approved_by)
    if base.get_grant(c,'file',ref['value'])['expected_sha256']!=sha:raise cap.ContractError('Source changed')
    return {'type':TYPE,'value':ref['value']}
executor=base.executor
def read(op,c,run,ticket,attempt,a):
    if op.id!=OP:return prior.read(op,c,run,ticket,attempt,a)
    g=base.get_grant(c,'file',a['source'])
    b=prior.snapshot(g)
    result=inspect(b)
    c.execute("INSERT INTO connector_observations(run_id,ticket_id,attempt_id,grant_id,revision,kind,status,byte_count,body_sha256) VALUES(?,?,?,?,?,'file','observed',?,?)",(run,ticket,attempt,g['grant_id'],g['revision'],len(b),hashlib.sha256(b).hexdigest()))
    return result
def verify(op,c,attempt,a,result):
    if op.id!=OP:return prior.verify(op,c,attempt,a,result)
    g=base.get_grant(c,'file',a['source']);b=prior.snapshot(g)
    r=c.execute('SELECT * FROM connector_observations WHERE attempt_id=? ORDER BY observation_id DESC LIMIT 1',(attempt,)).fetchone()
    return bool(r and r['status']=='observed' and r['grant_id']==g['grant_id'] and r['revision']==g['revision'] and r['byte_count']==len(b) and r['body_sha256']==hashlib.sha256(b).hexdigest() and result==inspect(b,True))
Connector=base.Connector
get_grant=base.get_grant
table=base.table
