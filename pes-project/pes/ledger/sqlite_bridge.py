"""Experimental SQLite expense adapter. Reuses pinned file grants and generic connector dispatch.
Only reads the approved expenses table (id, category, amount_cents); no arbitrary SQL.
"""
import hashlib, sqlite3
from pathlib import Path
from contextlib import closing
from . import capabilities as cap
from . import connectivity as base
from . import pes
from .connectivity import Connector, table, get_grant, executor

TYPE='connector.sqlite.expenses.grant/v1'
OP='connector.sqlite.expenses/v1'
EXEC='external:sqlite/v1'
cap.TYPES[TYPE]=('Approved SQLite expense snapshot',base.cap.TYPES['connector.file.grant/v1'][1])
class SQLiteExpenses(Connector):
    @property
    def id(self): return OP
    @property
    def executor(self): return EXEC
    @property
    def label(self): return 'Read expense rows directly from approved SQLite snapshot'
    @property
    def ports(self): return {'source':TYPE}
    @property
    def output(self): return 'expense.rows/v1'
    @property
    def proof(self): return 'Pinned SQLite snapshot SHA-256; independently ordered SQL projection, row count and integer-cent aggregate reconciliation'
    def fingerprint(self):
        return hashlib.sha256(Path(__file__).read_bytes()+Path(base.__file__).read_bytes()+Path(cap.__file__).read_bytes()+OP.encode()).hexdigest()
X=SQLiteExpenses('file')

def resolve(c,op):
    if op!=OP:return base.resolve(c,op)
    row=c.execute('SELECT o.*,a.* FROM operations o JOIN capability_contracts a USING(operation_id) JOIN executor_operations e USING(operation_id) JOIN executors z USING(executor_id) WHERE o.operation_id=? AND z.executor_id=? AND z.enabled=1',(OP,EXEC)).fetchone()
    if not row or row['verification_status']!='verified' or row['deterministic']!=0 or row['implementation_sha256']!=X.fingerprint() or row['handler_ref']!='connector:sqlite-expenses' or row['validator_ref']!='verifier' or row['input_schema_json']!=pes.json_text(X.input_schema()) or row['output_schema_json']!=pes.json_text(cap.TYPES[X.output][1]) or row['output_type_id']!=X.output or dict(c.execute('SELECT port_name,type_id FROM capability_ports WHERE operation_id=?',(OP,)))!=X.ports:raise cap.ContractError('SQLite adapter unavailable or contract mismatch')
    for tid in set(X.ports.values())|{X.output}:
        t=c.execute('SELECT schema_json FROM data_types WHERE type_id=?',(tid,)).fetchone()
        if not t or t[0]!=pes.json_text(cap.TYPES[tid][1]):raise cap.ContractError('SQLite type contract mismatch')
    if not c.execute("SELECT 1 FROM connector_grants g WHERE kind='file' AND NOT EXISTS(SELECT 1 FROM connector_revocations r WHERE r.grant_id=g.grant_id AND r.revision=g.revision)").fetchone():raise cap.ContractError('No active pinned file grants')
    return X

def install(c):
    # Existing file/HTTP connector fingerprints are unchanged. This is an explicit opt-in registry addition.
    c.execute('BEGIN IMMEDIATE')
    try:
        c.execute('INSERT OR IGNORE INTO data_types VALUES(?,?,?)',(TYPE,cap.TYPES[TYPE][0],pes.json_text(cap.TYPES[TYPE][1])))
        c.execute("INSERT OR IGNORE INTO objects(object_id,object_type,label) VALUES(?,'executor',?)",(EXEC,X.label))
        c.execute("INSERT OR IGNORE INTO executors VALUES(?,'tool',?,1)",(EXEC,EXEC))
        c.execute('INSERT OR IGNORE INTO operations VALUES(?,?,?,?,?,0,1)',(OP,X.label,'connector:sqlite-expenses',pes.json_text(X.input_schema()),pes.json_text(cap.TYPES[X.output][1])))
        c.execute('INSERT OR IGNORE INTO capability_contracts VALUES(?,?,?,?,?,?,?)',(OP,X.output,'verifier',X.proof,X.fingerprint(),'verified','sqlite-expense-fixture/v1'))
        c.execute('INSERT OR IGNORE INTO capability_ports VALUES(?,?,?)',(OP,'source',TYPE))
        c.execute('INSERT OR IGNORE INTO executor_operations VALUES(?,?)',(EXEC,OP))
        c.execute("INSERT OR IGNORE INTO schema_migrations(version,description) VALUES(10,'Experimental pinned SQLite expense adapter')")
        c.commit()
    except BaseException:c.rollback();raise

def snapshot(g):
    p=Path(g['locator'])
    if p.resolve(strict=True)!=p or not p.is_file():raise cap.ContractError('SQLite locator changed')
    if any(Path(str(p)+s).exists() for s in ('-wal','-shm','-journal')):raise cap.ContractError('Use a clean standalone SQLite snapshot, not an active database')
    with p.open('rb') as f:b=f.read(g['max_bytes']+1)
    if len(b)>g['max_bytes'] or len(b)<100 or not b.startswith(b'SQLite format 3\0') or b[18:20]!=b'\x01\x01':raise cap.ContractError('Expected bounded rollback-mode SQLite snapshot')
    if hashlib.sha256(b).hexdigest()!=g['expected_sha256']:raise cap.ContractError('SQLite snapshot changed since approval')
    return b

def query(b,proof=False):
    with closing(sqlite3.connect(':memory:')) as db:
        if not hasattr(db,'deserialize'):raise cap.ContractError('SQLite deserialize unavailable in this Python build')
        db.deserialize(b)
        db.execute('PRAGMA trusted_schema=OFF');db.execute('PRAGMA query_only=ON')
        if db.execute('PRAGMA integrity_check(1)').fetchone()[0]!='ok':raise cap.ContractError('SQLite integrity check failed')
        tab=db.execute("SELECT type FROM pragma_table_list WHERE schema='main' AND name='expenses'").fetchone()
        if tab!=('table',):raise cap.ContractError('Expected an ordinary expenses table')
        cols={r[1]:r for r in db.execute('PRAGMA table_info(expenses)')}
        if not {'id','category','amount_cents'}<=set(cols) or cols['id'][5]!=1:raise cap.ContractError('Expected expenses(id primary key, category, amount_cents)')
        def authorizer(action,a,b,database,source):
            if action==sqlite3.SQLITE_SELECT:return sqlite3.SQLITE_OK
            if action==sqlite3.SQLITE_READ and a=='expenses' and b in ('id','category','amount_cents','') and database=='main' and source is None:return sqlite3.SQLITE_OK
            if action==sqlite3.SQLITE_FUNCTION and b in ('count','sum'):return sqlite3.SQLITE_OK
            return sqlite3.SQLITE_DENY
        db.set_authorizer(authorizer)
        ticks=[0]
        def progress():
            ticks[0]+=1;return int(ticks[0]>1000)
        db.set_progress_handler(progress,1000)
        rows=[list(r) for r in db.execute('SELECT category, amount_cents FROM expenses ORDER BY '+('category, amount_cents, id' if proof else 'id')+' LIMIT 1001')]
        if len(rows)>1000:raise cap.ContractError('Maximum 1000 expense rows')
        if any(type(x[0]) is not str or not x[0].strip() or len(x[0])>128 or type(x[1]) is not int for x in rows):raise cap.ContractError('Invalid expense category or non-integer cents')
        cap.validate(rows,cap.TYPES[X.output][1])
        if proof:return rows,db.execute('SELECT count(*),sum(amount_cents) FROM expenses').fetchone()
        return rows

def grant(c,grant_id,path,approved_by):
    # Explicit snapshot approval; validate schema and data before granting.
    p=Path(path).resolve(strict=True)
    if p.samefile(Path(c.execute('PRAGMA database_list').fetchone()[2])):raise cap.ContractError('Source must be separate from PES database')
    with p.open('rb') as f:b=f.read(base.LIMIT+1)
    snapshot({'locator':str(p),'max_bytes':base.LIMIT,'expected_sha256':hashlib.sha256(b).hexdigest()});query(b)
    ref=base.grant(c,'file',grant_id,str(p),approved_by)
    if get_grant(c,'file',ref['value'])['expected_sha256']!=hashlib.sha256(b).hexdigest():raise cap.ContractError('Source changed while granting; do not use this grant')
    return {'type':TYPE,'value':ref['value']}

def read(op,c,run,ticket,attempt,a):
    if op.id!=OP:return base.read(op,c,run,ticket,attempt,a)
    g=get_grant(c,'file',a['source'])
    def observe(status,n=None,sha=None,error=None):
        c.execute('INSERT INTO connector_observations(run_id,ticket_id,attempt_id,grant_id,revision,kind,status,byte_count,body_sha256,error) VALUES(?,?,?,?,?,\'file\',?,?,?,?)',(run,ticket,attempt,g['grant_id'],g['revision'],status,n,sha,error))
    try:
        b=snapshot(g);rows=query(b);observe('observed',len(b),hashlib.sha256(b).hexdigest());return rows
    except Exception as exc:
        error=str(exc)[:200] if isinstance(exc,cap.ContractError) else type(exc).__name__
        observe('failed',error=error);raise cap.ContractError('SQLite read failed: '+error) from None

def verify(op,c,attempt,a,result):
    if op.id!=OP:return base.verify(op,c,attempt,a,result)
    g=get_grant(c,'file',a['source']);b=snapshot(g);rows,aggregate=query(b,proof=True)
    obs=c.execute('SELECT * FROM connector_observations WHERE attempt_id=? ORDER BY observation_id DESC LIMIT 1',(attempt,)).fetchone()
    return bool(obs and obs['status']=='observed' and obs['grant_id']==g['grant_id'] and obs['revision']==g['revision'] and obs['byte_count']==len(b) and obs['body_sha256']==hashlib.sha256(b).hexdigest() and sorted(result)==sorted(rows) and aggregate[0]==len(result) and (aggregate[1] or 0)==sum(x[1] for x in result))
