"""PES 0.5: explicitly granted, read-only local file and HTTP text adapters.
No arbitrary commands, redirects, credentials or user-supplied URLs in plans.
"""
import argparse, hashlib, json, re, sys, urllib.parse, urllib.request, urllib.error
from pathlib import Path
from contextlib import closing
from dataclasses import dataclass
from . import pes; from . import capabilities as cap
ROOT=Path(__file__).parent
LIMIT=262144
S={'type':'string','minLength':1}
KINDS={'file':('connector.file.read/v1','connector.file.grant/v1','external:file/v1'), 'http':('connector.http.get/v1','connector.http.grant/v1','external:http/v1')}
for k,(_,tid,_) in KINDS.items():
    cap.TYPES[tid]=(f'Approved {k} grant revision',{'type':'object','properties':{'grant_id':S,'revision':S},'required':['grant_id','revision'],'additionalProperties':False})

def digest(b):return hashlib.sha256(b).hexdigest()
def config_hash(kind,locator,expected,max_bytes):return pes.digest(pes.json_text([kind,locator,expected,max_bytes]))
def table(c):return bool(c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='connector_grants'").fetchone())
def valid_url(url):
    p=urllib.parse.urlsplit(url)
    if not p.hostname or p.username or p.password or p.query or p.fragment or p.scheme not in ('http','https'):raise cap.ContractError('Use an exact URL without credentials, query or fragment')
    if p.scheme=='http' and p.hostname not in ('127.0.0.1','::1'):raise cap.ContractError('Plain HTTP is allowed only for literal loopback demo addresses')
    return url
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def get_grant(c,kind,ref):
    if not table(c):raise cap.ContractError('Connectivity migration missing')
    cap.validate(ref,cap.TYPES[KINDS[kind][1]][1]);r=c.execute('SELECT * FROM connector_grants WHERE grant_id=? AND revision=? AND kind=? AND NOT EXISTS(SELECT 1 FROM connector_revocations x WHERE x.grant_id=connector_grants.grant_id AND x.revision=connector_grants.revision)',(ref['grant_id'],ref['revision'],kind)).fetchone()
    if not r:raise cap.ContractError('Unknown or revoked connector grant')
    if r['revision']!=config_hash(kind,r['locator'],r['expected_sha256'],r['max_bytes']):raise cap.ContractError('Connector grant fingerprint mismatch')
    return r

def grant(c,kind,grant_id,locator,approved_by,max_bytes=LIMIT):
    if not table(c):raise cap.ContractError('Run connectivity migration first')
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,47}',grant_id) or not approved_by.strip() or not 1<=max_bytes<=LIMIT:raise cap.ContractError('Invalid grant configuration')
    if kind=='file':
        p=Path(locator).resolve(strict=True)
        if not p.is_file():raise cap.ContractError('Grant requires regular file')
        locator=str(p)
        with p.open('rb') as f: data=f.read(max_bytes+1)
        if len(data)>max_bytes:raise cap.ContractError('File exceeds limit')
        expected=digest(data)
    elif kind=='http':locator=valid_url(locator);expected=None
    else:raise cap.ContractError('Unsupported connector kind')
    rev=config_hash(kind,locator,expected,max_bytes)
    c.execute('BEGIN IMMEDIATE')
    try:
        c.execute('INSERT OR IGNORE INTO connector_grants(grant_id,revision,kind,locator,expected_sha256,max_bytes,approved_by) VALUES(?,?,?,?,?,?,?)',(grant_id,rev,kind,locator,expected,max_bytes,approved_by))
        ref={'grant_id':grant_id,'revision':rev};get_grant(c,kind,ref);c.commit()
    except BaseException:c.rollback();raise
    return {'type':KINDS[kind][1],'value':ref}
def revoke(c,ref,reason):
    if not reason.strip():raise cap.ContractError('Revocation reason required')
    c.execute('INSERT INTO connector_revocations(grant_id,revision,reason) VALUES(?,?,?)',(ref['grant_id'],ref['revision'],reason))

@dataclass(frozen=True)
class Connector:
    kind:str
    @property
    def id(self):return KINDS[self.kind][0]
    @property
    def executor(self):return KINDS[self.kind][2]
    @property
    def label(self):return 'Read approved '+self.kind+' text'
    @property
    def ports(self):return {'source':KINDS[self.kind][1]}
    @property
    def output(self):return 'text.raw/v1'
    @property
    def proof(self):return 'Reconcile observed UTF-8 bytes, grant revision, content hash and read policy; not semantic truth'
    def input_schema(self):return {'type':'object','properties':{'source':cap.TYPES[self.ports['source']][1]},'required':['source'],'additionalProperties':False}
    def fingerprint(self):return digest(Path(__file__).read_bytes()+Path(cap.__file__).read_bytes()+self.id.encode())
    def handler(self,a):raise cap.ContractError('Connector requires governed dispatch context')
    def verifier(self,a,r):raise cap.ContractError('Connector requires observed evidence')
OPS={x.id:x for x in map(Connector,KINDS)}
def executor(op):return op.executor if isinstance(op,Connector) else cap.EXECUTOR

def resolve(c,op):
    if op not in OPS:return cap.resolve(c,op)
    x=OPS[op]
    row=c.execute('SELECT o.*,a.* FROM operations o JOIN capability_contracts a USING(operation_id) JOIN executor_operations e USING(operation_id) JOIN executors z USING(executor_id) WHERE o.operation_id=? AND z.executor_id=? AND z.enabled=1',(op,x.executor)).fetchone()
    if not row or row['verification_status']!='verified' or row['deterministic']!=0 or row['implementation_sha256']!=x.fingerprint() or row['handler_ref']!='connector:'+x.kind or row['validator_ref']!='verifier' or row['input_schema_json']!=pes.json_text(x.input_schema()) or row['output_schema_json']!=pes.json_text(S) or row['output_type_id']!=x.output or dict(c.execute('SELECT port_name,type_id FROM capability_ports WHERE operation_id=?',(op,)))!=x.ports:raise cap.ContractError('Connector unavailable or contract mismatch: '+op)
    for tid in set(x.ports.values())|{x.output}:
        t=c.execute('SELECT schema_json FROM data_types WHERE type_id=?',(tid,)).fetchone()
        if not t or t[0]!=pes.json_text(cap.TYPES[tid][1]):raise cap.ContractError('Connector type contract mismatch')
    # Keep capabilities undiscoverable when no active grant exists; existing local catalogs unchanged.
    if not c.execute('SELECT 1 FROM connector_grants g WHERE kind=? AND NOT EXISTS(SELECT 1 FROM connector_revocations r WHERE r.grant_id=g.grant_id AND r.revision=g.revision)',(x.kind,)).fetchone():raise cap.ContractError('No active '+x.kind+' grants')
    return x

def install(path):
    from . import intelligence
    intelligence.migrate(path)
    with closing(pes.connect(path)) as c:
        c.execute('BEGIN IMMEDIATE')
        try:
            for s in (ROOT/'migrations/005_connectivity.sql').read_text().split(';'):
                if s.strip():c.execute(s)
            for t in ('connector_grants','connector_revocations','connector_observations'):
                for verb in ('UPDATE','DELETE'):c.execute(f"CREATE TRIGGER IF NOT EXISTS {t}_no_{verb.lower()} BEFORE {verb} ON {t} BEGIN SELECT RAISE(ABORT,'connector history is append-only'); END")
            for x in OPS.values():
                c.execute("INSERT OR IGNORE INTO objects(object_id,object_type,label) VALUES(?,'executor',?)",(x.executor,x.label))
                c.execute("INSERT OR IGNORE INTO executors VALUES(?,'tool',?,1)",(x.executor,x.executor))
                c.execute('INSERT OR IGNORE INTO operations VALUES(?,?,?,?,?,0,1)',(x.id,x.label,'connector:'+x.kind,pes.json_text(x.input_schema()),pes.json_text(S)))
                c.execute('INSERT OR IGNORE INTO capability_contracts VALUES(?,?,?,?,?,?,?)',(x.id,x.output,'verifier',x.proof,x.fingerprint(),'verified','adapter-contract/v1'))
                for n,tid in x.ports.items():c.execute('INSERT OR IGNORE INTO capability_ports VALUES(?,?,?)',(x.id,n,tid))
                c.execute('INSERT OR IGNORE INTO executor_operations VALUES(?,?)',(x.executor,x.id))
            for code,tables in {'2.2':['connector_grants','connector_revocations'],'2.3':['connector_grants'],'3.9':['connector_grants','connector_revocations'],'3.11':['connector_observations'],'3.13':['connector_observations'],'3.16':['connector_observations']}.items():
                for t in tables:c.execute('INSERT OR IGNORE INTO storage_map VALUES(?,?,?)',(pes.VERSION+':'+code,t,'Runtime 0.5 additive storage'))
            c.execute("INSERT OR IGNORE INTO schema_migrations(version,description) VALUES(5,'Explicit read-only connector grants and observations')");c.commit()
        except BaseException:c.rollback();raise

def read(op,c,run,ticket,attempt,a):
    g=get_grant(c,op.kind,a['source']);status=None
    def observe(state,n=None,sha=None,error=None):
        c.execute('INSERT INTO connector_observations(run_id,ticket_id,attempt_id,grant_id,revision,kind,status,byte_count,body_sha256,http_status,error) VALUES(?,?,?,?,?,?,?,?,?,?,?)',(run,ticket,attempt,g['grant_id'],g['revision'],op.kind,state,n,sha,status,error))
    try:
        if op.kind=='file':
            p=Path(g['locator']);
            if p.resolve(strict=True)!=p or not p.is_file():raise cap.ContractError('File locator changed')
            with p.open('rb') as f:b=f.read(g['max_bytes']+1)
        else:
            url=valid_url(g['locator']);req=urllib.request.Request(url,method='GET',headers={'Accept':'text/plain, text/csv, application/json','Accept-Encoding':'identity','User-Agent':'PES-readonly/0.5'})
            opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
            with opener.open(req,timeout=5) as response:
                status=response.status
                if status!=200 or response.geturl()!=url:raise cap.ContractError('Unexpected HTTP response or redirect')
                if response.headers.get_content_type() not in ('text/plain','text/csv','application/json'):raise cap.ContractError('Unsupported response content type')
                if response.headers.get('Content-Encoding','identity')!='identity':raise cap.ContractError('Unsupported encoding')
                b=response.read(g['max_bytes']+1)
        if not b or len(b)>g['max_bytes']:raise cap.ContractError('Empty or oversized response')
        sha=digest(b)
        if g['expected_sha256'] is not None and sha!=g['expected_sha256']:raise cap.ContractError('Source changed since approval')
        result=b.decode('utf-8','strict');cap.validate(result,S);observe('observed',len(b),sha);return result
    except Exception as e:
        # Do not include URLs, headers or server response bodies in errors.
        error=str(e)[:200] if isinstance(e,cap.ContractError) else type(e).__name__
        if isinstance(e,urllib.error.HTTPError):status=e.code;e.close()
        observe('failed',error=error);raise cap.ContractError('Connector read failed: '+error) from None

def verify(op,c,attempt,a,result):
    g=get_grant(c,op.kind,a['source']);b=result.encode('utf-8');row=c.execute('SELECT * FROM connector_observations WHERE attempt_id=? ORDER BY observation_id DESC LIMIT 1',(attempt,)).fetchone()
    return bool(row and row['status']=='observed' and row['grant_id']==g['grant_id'] and row['revision']==g['revision'] and row['kind']==op.kind and row['byte_count']==len(b) and row['body_sha256']==digest(b) and 0<len(b)<=g['max_bytes'] and (g['expected_sha256'] is None or digest(b)==g['expected_sha256']) and (op.kind!='http' or row['http_status']==200))

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--db',required=True);s=p.add_subparsers(dest='cmd',required=True);s.add_parser('init');s.add_parser('migrate');s.add_parser('grants')
    for kind in KINDS:
        q=s.add_parser('grant-'+kind);q.add_argument('id');q.add_argument('locator');q.add_argument('--approved-by',required=True);q.add_argument('--max-bytes',type=int,default=LIMIT)
    q=s.add_parser('revoke');q.add_argument('id');q.add_argument('revision');q.add_argument('--reason',required=True)
    a=p.parse_args();path=Path(a.db)
    try:
        if a.cmd=='init':pes.initialize(path);install(path);return
        if not path.is_file() or path.samefile(pes.BASELINE):raise cap.ContractError('Use a separate working database')
        if a.cmd=='migrate':install(path);return
        with closing(pes.connect(path)) as c:
            if a.cmd=='grants':out=[dict(r) for r in c.execute('SELECT g.*,r.reason AS revoked_reason FROM connector_grants g LEFT JOIN connector_revocations r USING(grant_id,revision)')]
            elif a.cmd=='revoke':revoke(c,{'grant_id':a.id,'revision':a.revision},a.reason);out={'revoked':a.id,'revision':a.revision}
            else:out={'source':grant(c,a.cmd[6:],a.id,a.locator,a.approved_by,a.max_bytes)}
        print(json.dumps(out,indent=2))
    except (OSError,ValueError,RuntimeError) as e:print(str(e),file=sys.stderr);raise SystemExit(1)
if __name__=='__main__':main()
