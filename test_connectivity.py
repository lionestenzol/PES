import unittest,tempfile,threading,json
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from unittest.mock import patch
import pes,pes_next as nxt,capabilities as cap,connectivity as con,intelligence as i
class Server(BaseHTTPRequestHandler):
    calls=0
    def do_GET(self):
        type(self).calls+=1
        if self.path=='/redirect':self.send_response(302);self.send_header('Location','/text');self.end_headers();return
        if self.path=='/error':self.send_response(503);self.end_headers();return
        self.send_response(200);self.send_header('Content-Type','application/octet-stream' if self.path=='/binary' else 'text/plain');self.end_headers();self.wfile.write(b'alpha beta alpha')
    def log_message(self,*args):pass
class ConnectivityTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name);self.db=self.root/'work.db';pes.initialize(self.db);con.install(self.db);self.c=pes.connect(self.db);self.addCleanup(self.c.close);self.file=self.root/'words.txt';self.file.write_text('alpha beta alpha')
        Server.calls=0
    def server(self,path='/text'):
        srv=ThreadingHTTPServer(('127.0.0.1',0),Server);t=threading.Thread(target=srv.serve_forever,daemon=True);t.start();self.addCleanup(srv.server_close);self.addCleanup(srv.shutdown);return f'http://127.0.0.1:{srv.server_port}{path}'
    def grant(self,kind='file',url=None,max_bytes=1000):return con.grant(self.c,kind,'source',url or str(self.file),'test-operator',max_bytes)
    def plan(self,source,goal='text.frequency/v1'):return nxt.discover(self.c,'Analyze approved text',{'source':source},goal)
    def run_plan(self,p,run='case'):return nxt.Engine(self.c,run).orchestrate(p)
    def test_no_grants_no_discovery(self):self.assertEqual(len(nxt.inventory(self.c)),11)
    def test_file_and_local_composition(self):
        r=self.run_plan(self.plan(self.grant()));self.assertEqual(r['output']['result'],{'alpha':2,'beta':1});self.assertEqual(r['run']['status'],'completed');self.assertEqual({a['executor_id'] for a in r['assignments']},{'external:file/v1',cap.EXECUTOR});self.assertEqual(r['connector_observations'][0]['status'],'observed');self.assertEqual(len(r['proof']),3)
    def test_http_and_local_composition(self):
        r=self.run_plan(self.plan(self.grant('http',self.server()),'text.count/v1'));self.assertEqual(r['output']['result'],3);self.assertEqual(Server.calls,1);self.assertEqual(r['connector_observations'][0]['http_status'],200);self.assertEqual({a['executor_id'] for a in r['assignments']},{'external:http/v1',cap.EXECUTOR})
    def test_replay_no_second_read(self):
        p=self.plan(self.grant('http',self.server()));r=self.run_plan(p);self.assertEqual(self.run_plan(p),r);self.assertEqual(Server.calls,1)
    def test_file_changed(self):
        p=self.plan(self.grant());self.file.write_text('changed');r=self.run_plan(p);self.assertEqual(r['run']['status'],'failed');self.assertEqual(r['connector_observations'][0]['status'],'failed');self.assertEqual(len(r['attempts']),1)
    def test_revoked(self):
        source=self.grant();p=self.plan(source);con.revoke(self.c,source['value'],'no longer needed');r=self.run_plan(p);self.assertEqual(r['run']['status'],'failed');self.assertEqual(r['attempts'],[])
    def test_unknown_revision(self):
        source=self.grant();p=self.plan(source);p['inputs']['source']['value']['revision']='0'*64;r=self.run_plan(p);self.assertEqual(r['run']['status'],'failed');self.assertEqual(r['attempts'],[])
    def test_arbitrary_url_rejected(self):
        source=self.grant('http',self.server());p=self.plan(source);p['inputs']['source']['value']['url']='http://example.invalid';r=self.run_plan(p);self.assertEqual(r['run']['status'],'failed');self.assertEqual(Server.calls,0)
    def test_insecure_remote_rejected(self):self.assertRaises(cap.ContractError,self.grant,'http','http://example.invalid/text')
    def test_url_credentials_query_rejected(self):
        for url in ('https://u:p@example.invalid/','https://example.invalid/?key=secret','https://example.invalid/#x'):self.assertRaises(cap.ContractError,self.grant,'http',url)
    def test_redirect_not_followed(self):
        r=self.run_plan(self.plan(self.grant('http',self.server('/redirect'))));self.assertEqual(r['run']['status'],'failed');self.assertEqual(Server.calls,1);self.assertEqual(r['connector_observations'][0]['http_status'],302)
    def test_http_error_preserved(self):
        r=self.run_plan(self.plan(self.grant('http',self.server('/error'))));self.assertEqual(r['run']['status'],'failed');self.assertEqual(r['connector_observations'][0]['http_status'],503);self.assertEqual(len(r['failures']),1)
    def test_content_type(self):
        r=self.run_plan(self.plan(self.grant('http',self.server('/binary'))));self.assertEqual(r['run']['status'],'failed');self.assertEqual(r['connector_observations'][0]['status'],'failed')
    def test_size_limit(self):
        r=self.run_plan(self.plan(self.grant('http',self.server(),max_bytes=4)));self.assertEqual(r['run']['status'],'failed');self.assertEqual(len(r['attempts']),1)
    def test_proof_rejection_stops_dependents(self):
        with patch.object(con,'verify',return_value=False):r=self.run_plan(self.plan(self.grant()))
        self.assertEqual(r['run']['status'],'failed');self.assertEqual(r['proof'][0]['result'],'fail');self.assertEqual(len(r['attempts']),1)
    def test_grant_immutable(self):
        import sqlite3
        self.grant();self.assertRaises(sqlite3.IntegrityError,self.c.execute,"UPDATE connector_grants SET locator='other'")
    def test_observations_immutable(self):
        import sqlite3
        self.run_plan(self.plan(self.grant()));self.assertRaises(sqlite3.IntegrityError,self.c.execute,'DELETE FROM connector_observations')
    def test_intake_approval(self):
        source=self.grant('http',self.server());i.create_session(self.c,'words','Please count the words');i.attach(self.c,'words',{'source':source});r=i.assess(self.c,'words');self.assertEqual(r['decision']['status'],'proposed');self.assertEqual(Server.calls,0);self.assertRaises(cap.ContractError,i.execute,self.c,r['review_id']);i.approve(self.c,r['review_id'],r['plan_sha256']);out=i.execute(self.c,r['review_id']);self.assertEqual(out['output']['result'],3);self.assertEqual(Server.calls,1)
    def test_intake_revocation_after_approval(self):
        source=self.grant('http',self.server());i.create_session(self.c,'words','Please count the words');i.attach(self.c,'words',{'source':source});r=i.assess(self.c,'words');i.approve(self.c,r['review_id'],r['plan_sha256']);con.revoke(self.c,source['value'],'revoked');self.assertRaises(cap.ContractError,i.execute,self.c,r['review_id']);self.assertEqual(Server.calls,0)
    def test_migration_idempotent(self):
        source=self.grant();p=self.plan(source);r=self.run_plan(p);con.install(self.db);self.assertEqual(nxt.Engine(self.c,'case').show(),r);self.assertEqual(self.c.execute('PRAGMA foreign_key_check').fetchall(),[]);self.assertEqual(self.c.execute('PRAGMA integrity_check').fetchone()[0],'ok')
if __name__=='__main__':unittest.main(verbosity=2)
