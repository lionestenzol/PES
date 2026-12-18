import json, tempfile, threading, unittest, http.client
from pathlib import Path
from pes.ledger import workspace, pes
from contextlib import closing

class WorkspaceTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
  self.path=workspace.prepare(Path(self.tmp.name)/'work.db');self.server=workspace.Server(self.path,0,'test-token');self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start();self.addCleanup(self.stop)
 def stop(self):self.server.shutdown();self.server.server_close();self.thread.join()
 def request(self,method='POST',path='/api',data=None,token='test-token',origin=None,host=None,content='application/json'):
  h={'Origin':origin or self.server.origin,'Authorization':'Bearer '+token,'Content-Type':content,'Host':host or self.server.host}
  with closing(http.client.HTTPConnection('127.0.0.1',self.server.server_port,timeout=30)) as c:
   c.request(method,path,body=json.dumps(data) if data is not None else None,headers=h);r=c.getresponse();return r.status,r.read(),dict(r.getheaders())
 def api(self,action,**fields):
  status,body,_=self.request(data={'action':action,**fields});out=json.loads(body);self.assertEqual(status,200,out);return out['result']
 def fail(self,action,**fields):self.assertEqual(self.request(data={'action':action,**fields})[0],400)
 def plan(self,s='demo',text='one two three',typ='text.raw/v1',intent='Count the words'):
  self.api('start',session=s,text=intent);self.api('attach',session=s,name='source',type=typ,value=text);return self.api('assess',session=s)
 def queue(self,r,kind='intake'):
  target=r['review_id'] if kind=='intake' else r['case_id'] if kind=='recovery' else r['proposal_id'];sha=r.get('plan_sha256',r.get('review_sha256'));self.api('approve',kind=kind,target=target,sha=sha,actor='tester');return self.api('enqueue',kind=kind,target=target)
 def test_static(self):
  for path in ('/','/app.js','/style.css'):
   code,body,h=self.request('GET',path);self.assertEqual(code,200);self.assertTrue(body);self.assertIn("script-src 'self'",h['Content-Security-Policy']);self.assertEqual(h['Cache-Control'],'no-store')
  self.assertEqual(self.request('GET','/pes.db')[0],404)
 def test_token(self):self.assertEqual(self.request(data={'action':'overview'},token='bad')[0],401)
 def test_origin(self):self.assertEqual(self.request(data={'action':'overview'},origin='http://evil.example')[0],403)
 def test_host(self):self.assertEqual(self.request(data={'action':'overview'},host='evil.example')[0],403)
 def test_content(self):self.assertEqual(self.request(data={'action':'overview'},content='text/plain')[0],415)
 def test_unknown(self):self.fail('raw-sql',sql='DROP TABLE runs')
 def test_baseline(self):
  with self.assertRaises(ValueError):workspace.prepare(pes.BASELINE)
 def test_clarification(self):
  self.api('start',session='demo',text='Count the words');r=self.api('assess',session='demo');self.assertEqual(r['decision']['status'],'clarification');self.assertFalse(r['requires_approval']);self.assertEqual(len(self.api('history',session='demo')['dialogue']),2)
 def test_approval(self):
  r=self.plan();self.fail('enqueue',kind='intake',target=r['review_id']);self.fail('approve',kind='intake',target=r['review_id'],sha='0'*64);self.assertEqual(self.api('overview')['counts']['runs'],0)
 def test_stale(self):
  r=self.plan();self.api('message',session='demo',text='Changed intent');self.fail('approve',kind='intake',target=r['review_id'],sha=r['plan_sha256'])
 def test_full(self):
  r=self.plan();self.assertEqual(self.api('review',review=r['review_id'])['plan'],r['plan']);q=self.queue(r);self.assertEqual(q['state'],'queued');done=self.api('work');self.assertEqual(done['job']['state'],'finished');self.assertEqual(done['receipt']['output'],{'result':3});self.assertEqual(self.api('job',job=q['job_id']),done);self.assertEqual(self.api('receipt',run=q['run_id']),done['receipt']);self.assertIsNone(self.api('work'))
 def test_experience(self):
  self.queue(self.plan());self.api('work');self.api('refresh-experience');self.assertTrue(self.api('experience')['patterns']);r=self.plan('second','four five');self.assertEqual(r['planning_selection']['strategy'],'historical-reuse')
 def test_recovery(self):
  r=self.plan(text='category,amount_cents\nFood, 42 \nTools,-2',typ='expense.csv/v1',intent='Calculate net expenditure');q=self.queue(r);self.assertEqual(self.api('work')['receipt']['run']['status'],'failed');self.assertTrue(self.api('diagnose',run=q['run_id'])['eligible']);p=self.api('recover',run=q['run_id']);self.assertEqual(self.api('review-target',kind='recovery',target=p['case_id'])['review_sha256'],p['review_sha256']);self.queue(p,'recovery');self.assertEqual(self.api('work')['receipt']['output'],{'result':40})
 def test_development(self):
  a=self.api('self-audit');p=self.api('develop',audit=a['audit_id'],operation='words.count/v1');self.assertEqual(self.api('review-target',kind='development',target=p['proposal_id']),p);self.queue(p,'development');self.assertEqual(self.api('work')['receipt']['run']['status'],'completed')
 def test_resources(self):
  f=Path(self.tmp.name)/'input.txt';f.write_text('one two');g=self.api('grant',kind='file',grant_id='source',locator=str(f),actor='tester');self.api('start',session='file',text='Count the words');self.api('attach',session='file',name='source',**g);self.queue(self.api('assess',session='file'));self.assertEqual(self.api('work')['receipt']['output'],{'result':2});self.api('revoke',**g['value'],reason='test');self.assertEqual(self.api('grants')[0]['revoked'],1)
 def test_health_catalog(self):
  catalog=self.api('catalog');self.assertEqual(len(catalog),13);self.assertEqual(sum(x['available'] for x in catalog),11);a=self.api('health');self.assertEqual(a['integrity'],'ok');self.assertFalse(a['foreign_key_violations']);self.assertFalse(a['unmapped_storage']);self.assertEqual(len(a['coverage']),69)
if __name__=='__main__':unittest.main(verbosity=2)
