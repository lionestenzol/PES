"""Local, token-protected PES workspace. Standard library; trusted single operator."""
import argparse, hmac, json, secrets, sqlite3, sys
from contextlib import closing
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from . import repository_bridge as repo; from . import sqlite_discovery as schema; from . import ingestion_runtime as ingestion; from . import capability_mapping as mapping; from . import capability_verification as verification; from . import registered_candidates as registered
from . import architecture_audit as architecture
from . import reconcile_audit
from . import prompt_control
from . import conditional_routing
from . import structured_intake
from . import control; from . import pes; from . import pes_next as nxt; from . import intelligence as intel; from . import experience; from . import resilience; from . import development; from . import connectivity; from . import capabilities as cap
ROOT=Path(__file__).resolve().parent
LIMIT=512*1024

def rows(c,sql,args=()):return [dict(r) for r in c.execute(sql,args)]
def overview(c):
    return {'version':'1.0','counts':{t:c.execute('SELECT count(*) FROM '+t).fetchone()[0] for t in ('components','capability_contracts','intake_sessions','runs','control_jobs','experience_patterns','recovery_cases','development_audits')},'sessions':rows(c,'SELECT * FROM intake_sessions ORDER BY rowid DESC LIMIT 100'),'jobs':rows(c,'SELECT * FROM control_jobs ORDER BY rowid DESC LIMIT 100'),'runs':rows(c,'SELECT * FROM runs ORDER BY rowid DESC LIMIT 100'),'recovery':rows(c,'SELECT case_id,parent_run_id,review_sha256 FROM recovery_cases ORDER BY rowid DESC LIMIT 100'),'development':rows(c,'SELECT proposal_id,audit_id,review_sha256 FROM development_proposals ORDER BY rowid DESC LIMIT 100')}

def catalog(c):
    available={x['operation']:x for x in nxt.inventory(c)}
    result=[]
    for r in c.execute('SELECT operation_id,output_type_id FROM capability_contracts ORDER BY operation_id'):
        oid=r['operation_id']
        if oid in available:result.append(dict(available[oid],available=True))
        else:
            try:registered.resolve(c,oid);reason='Unavailable'
            except cap.ContractError as exc:reason=str(exc)
            result.append({'operation':oid,'inputs':dict(c.execute('SELECT port_name,type_id FROM capability_ports WHERE operation_id=?',(oid,))), 'output':r['output_type_id'],'available':False,'reason':reason})
    return result

def action(path,a):
    if not isinstance(a,dict):raise ValueError('Expected object')
    cmd=a.get('action')
    if cmd in ('capture','cards','advance','trace','budget'):
        from pes.workspace import execute
        return execute(path,a)
    if cmd=='work':return control.work(path)
    with closing(pes.connect(path)) as c:
        s=lambda: a['session']
        def plan_review():
            r=intel.review(c,int(a['review']));return {'review_id':r['decision_id'],'plan_sha256':r['plan_sha256'],'plan':json.loads(r['plan_json'])}
        def review_target():
            kind=a['kind'];t=a['target']
            if kind=='recovery':return resilience.get_case(c,t)
            if kind=='development':return development.get_proposal(c,t)
            raise ValueError('Unknown review kind')
        def approve():
            kind=a['kind'];t=a['target'];sha=a['sha']
            if kind=='intake':return intel.approve(c,int(t),sha)
            if kind=='recovery':return resilience.approve(c,t,sha,a['actor'])
            if kind=='development':return development.approve(c,t,sha,a['actor'])
            raise ValueError('Unknown approval kind')
        def enable_ingestion():
            schema.install(c);repo.install(c);ingestion.install(c,text_metadata=True,repository=True)
            mapping.install(c);verification.install(c);registered.install(c)
            return {'enabled':True}
        def grant_snapshot():
            if a['kind']=='sqlite':return schema.grant(c,a['grant_id'],a['locator'],a['actor'])
            if a['kind']=='repository':return repo.grant(c,a['grant_id'],a['locator'],a['actor'])
            raise ValueError('Unknown snapshot kind')
        def register_candidate():
            op=registered.register(c,a['verification_id'],a['actor'])
            return {'operation':op.id,'inputs':op.ports,'output':op.output,'proof':op.proof}
        def candidates():
            if not c.execute("SELECT 1 FROM sqlite_master WHERE name='capability_candidates'").fetchone():return []
            return rows(c,'SELECT * FROM capability_candidates ORDER BY path,line LIMIT 200')
        def assessments():
            if 'goal' in a:return intel.assess(c,s(),lambda m:intel.select_sources(m,a['goal'],a.get('sources')),'human-selection/v1')
            return intel.assess(c,s())
        actions={
            'prepare-intents':lambda:structured_intake.prepare(c,a['batch'],a['raw'],a['items']),
            'review-conditional':lambda:conditional_routing.review(c,a['spec']),
            'execute-conditional':lambda:conditional_routing.execute(c,a['run'],a['spec'],a['sha'],a['actor']),
            'enable-ingestion':enable_ingestion,'grant-snapshot':grant_snapshot,
            'map-candidates':lambda:mapping.map_run(c,a['run']),
            'candidates':candidates,
            'verify-candidate':lambda:verification.verify(c,a['candidate_id'],a['spec']),
            'register-candidate':register_candidate,
            'overview':lambda:overview(c),'catalog':lambda:catalog(c),'health':lambda:dict(control.audit(c),architecture=architecture.audit(c)),'reconcile':lambda:reconcile_audit.audit(c),
            'start':lambda:intel.create_session(c,s(),a['text']),'message':lambda:intel.add_message(c,s(),a['text']),
            'attach':lambda:intel.attach(c,s(),{a['name']:{'type':a['type'],'value':a['value']}}),
            'history':lambda:intel.history(c,s()),'assess':assessments,'review':plan_review,
            'approve':approve,'enqueue':lambda:control.enqueue(c,a['kind'],a['target']),
            'job':lambda:control.show(c,a['job']),'receipt':lambda:nxt.Engine(c,a['run']).show(),
            'experience':lambda:experience.stats(c),'refresh-experience':lambda:experience.refresh(c),
            'diagnose':lambda:resilience.diagnose(c,a['run']),'recover':lambda:resilience.propose(c,a['run'],a.get('corrected')),
            'self-audit':lambda:development.audit(c),'develop':lambda:development.propose(c,a['audit'],a['operation']),
            'review-target':review_target,
            'grant':lambda:connectivity.grant(c,a['kind'],a['grant_id'],a['locator'],a['actor']),
            'revoke':lambda:connectivity.revoke(c,{'grant_id':a['grant_id'],'revision':a['revision']},a['reason']),
            'grants':lambda:rows(c,'SELECT g.grant_id,g.revision,g.kind,g.locator,g.approved_by, EXISTS(SELECT 1 FROM connector_revocations r WHERE r.grant_id=g.grant_id AND r.revision=g.revision) AS revoked FROM connector_grants g ORDER BY g.rowid DESC LIMIT 100'),
        }
        if cmd not in actions:raise ValueError('Unknown action')
        return actions[cmd]()

class Server(HTTPServer):
    def __init__(self,path,port,token):
        self.db=Path(path).resolve();self.token=token
        super().__init__(('127.0.0.1',port),Handler)
        self.host='127.0.0.1:'+str(self.server_port)
        self.origin='http://'+self.host
class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup();self.connection.settimeout(15)
    def log_message(self,*args):pass
    def send(self,status,data,content='application/json; charset=utf-8'):
        if not isinstance(data,bytes):data=json.dumps(data,ensure_ascii=False,default=str,allow_nan=False).encode()
        self.send_response(status);self.send_header('Content-Type',content);self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer');self.send_header('X-Frame-Options','DENY')
        self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        self.end_headers();self.wfile.write(data)
    def host_ok(self):return self.headers.get('Host')==self.server.host
    def do_GET(self):
        if not self.host_ok():return self.send(403,{'error':'Invalid host'})
        files={'/':('index.html','text/html; charset=utf-8'),'/app.js':('app.js','text/javascript; charset=utf-8'),'/style.css':('style.css','text/css; charset=utf-8')}
        if self.path not in files:return self.send(404,{'error':'Not found'})
        name,typ=files[self.path];self.send(200,(ROOT/'webui'/name).read_bytes(),typ)
    def do_POST(self):
        if not self.host_ok() or self.headers.get('Origin')!=self.server.origin:return self.send(403,{'error':'Invalid origin or host'})
        if self.path!='/api':return self.send(404,{'error':'Not found'})
        supplied=self.headers.get('Authorization','').encode()
        if not hmac.compare_digest(supplied,('Bearer '+self.server.token).encode()):return self.send(401,{'error':'Workspace token required'})
        if self.headers.get('Content-Type')!='application/json' or self.headers.get('Transfer-Encoding'):return self.send(415,{'error':'JSON required'})
        try:
            size=int(self.headers.get('Content-Length','0'))
            if not 0<size<=LIMIT:return self.send(413,{'error':'Invalid request size'})
            raw=self.rfile.read(size)
            if len(raw)!=size:raise ValueError('Incomplete body')
            data=intel.strict_json(raw.decode());result=action(self.server.db,data)
            self.send(200,{'ok':True,'result':result})
        except (ValueError,KeyError,TypeError,OSError,sqlite3.Error) as exc:self.send(400,{'error':str(exc)[:1000]})
        except Exception as exc:self.send(400,{'error':str(exc)[:1000]})

def prepare(path):
    path=Path(path).resolve()
    if path==pes.BASELINE.resolve() or (path.exists() and path.samefile(pes.BASELINE)):raise ValueError('Use a separate working database')
    if not path.exists():pes.initialize(path)
    control.install(path)
    with closing(pes.connect(path)) as c:
        architecture.install(c);prompt_control.install(c);structured_intake.install(c)
        for code,tables in {"0":["prompt_controls","prompt_control_events"],"0.10":["prompt_control_events"],"1.2":["intent_batches","intent_batch_items"],"1.3":["intent_batch_items"],"1.7":["intent_batch_items"]}.items():
            for table in tables:c.execute("INSERT OR IGNORE INTO storage_map VALUES(?,?,?)",(pes.VERSION+":"+code,table,"Acceptance extension"))
    return path

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--db',default='workspace.db');p.add_argument('--port',type=int,default=8081);a=p.parse_args()
    path=prepare(a.db);token=secrets.token_urlsafe(32)
    with Server(path,a.port,token) as server:
        print('PES workspace: '+server.origin,flush=True);print('Workspace token (paste into browser): '+token,flush=True)
        try:server.serve_forever()
        except KeyboardInterrupt:pass
if __name__=='__main__':main()
