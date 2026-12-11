import tempfile,unittest,json,subprocess,sys
from pathlib import Path
from unittest.mock import patch
import pes,control as q,intelligence as i,resilience as r,development as d,experience as e
class ControlTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.path=Path(self.tmp.name)/'work.db';pes.initialize(self.path);self.c=pes.connect(self.path);self.addCleanup(self.c.close)
 def review(self,name='test',text='Please count the words',source=None):
  i.create_session(self.c,name,text);i.attach(self.c,name,{'source':source or {'type':'text.raw/v1','value':'one two three'}});return i.assess(self.c,name)
 def approved(self,**kw):
  a=self.review(**kw);i.approve(self.c,a['review_id'],a['plan_sha256']);return a
 def queue(self,**kw):return q.enqueue(self.c,'intake',self.approved(**kw)['review_id'])
 def claim(self,j):
  with i.tx(self.c):q.change(self.c,j['job_id'],'queued','running')
 def test_approval(self):
  a=self.review();self.assertRaises(ValueError,q.enqueue,self.c,'intake',a['review_id'])
 def test_run(self):
  j=self.queue();out=q.work(self.path);self.assertEqual(out['receipt']['output'],{'result':3});self.assertEqual([x['state'] for x in out['checkpoints']],['queued','running','finished']);self.assertIsNone(q.work(self.path))
 def test_duplicate(self):
  j=self.queue();self.assertEqual(j,q.enqueue(self.c,'intake',j['target']))
 def test_crash_no_commit(self):
  j=self.queue();self.claim(j);self.assertIsNone(q.work(self.path));self.assertEqual(q.job(self.c,j['job_id'])['state'],'uncertain');self.assertEqual(self.c.execute('SELECT count(*) FROM runs').fetchone()[0],0)
 def test_crash_after_commit(self):
  j=self.queue();self.claim(j);receipt=i.execute(self.c,int(j['target']));self.assertIsNone(q.work(self.path));self.assertEqual(q.show(self.c,j['job_id'])['receipt'],receipt)
 def test_crash_before_intake_link(self):
  j=self.queue();self.claim(j);a=i.review(self.c,int(j['target']));import pes_next;receipt=pes_next.Engine(self.c,j['run_id']).orchestrate(json.loads(a['plan_json']));self.assertIsNone(q.work(self.path));self.assertEqual(q.show(self.c,j['job_id'])['receipt'],receipt);self.assertEqual(self.c.execute('SELECT count(*) FROM intake_run_links').fetchone()[0],1)
 def test_stale(self):
  j=self.queue();i.add_message(self.c,'test','Actually change this');out=q.work(self.path);self.assertEqual(out['job']['state'],'uncertain');self.assertEqual(self.c.execute('SELECT count(*) FROM runs').fetchone()[0],0)
 def test_lock(self):
  with q.worker_lock(self.path):self.assertRaises(BlockingIOError,q.work,self.path)
 def test_recovery(self):
  self.queue(text='Calculate net expenditure',source={'type':'expense.csv/v1','value':'category,amount_cents\nFood, 42 \nTools,-2\n'});bad=q.work(self.path)['receipt'];self.assertEqual(bad['run']['status'],'failed');p=r.propose(self.c,bad['run']['run_id']);r.approve(self.c,p['case_id'],p['review_sha256'],'test');q.enqueue(self.c,'recovery',p['case_id']);out=q.work(self.path);self.assertEqual(out['receipt']['output'],{'result':40});self.assertEqual(out['receipt']['run']['parent_run_id'],bad['run']['run_id'])
 def test_development(self):
  a=d.audit(self.c);p=d.propose(self.c,a['audit_id'],'words.count/v1');d.approve(self.c,p['proposal_id'],p['review_sha256'],'test');q.enqueue(self.c,'development',p['proposal_id']);out=q.work(self.path);self.assertEqual(out['receipt']['development']['outcome']['outcome'],'applied')
 def test_history(self):
  self.queue();q.work(self.path);e.refresh(self.c);a=self.approved(name='second',source={'type':'text.raw/v1','value':'one two'});q.enqueue(self.c,'intake',a['review_id']);self.assertEqual(q.work(self.path)['receipt']['output'],{'result':2})
 def test_audit(self):
  a=q.audit(self.c);self.assertEqual(a['integrity'],'ok');self.assertFalse(a['foreign_key_violations']);self.assertFalse(a['unmapped_storage']);self.assertEqual(len(a['coverage']),69)
 def test_append_only(self):
  self.queue();import sqlite3;self.assertRaises(sqlite3.IntegrityError,self.c.execute,'DELETE FROM control_events')
 def test_migration(self):
  j=self.queue();q.install(self.path);self.assertEqual(q.job(self.c,j['job_id']),j)
 def test_real_process_death(self):
  j=self.queue();script='import os,pes,control as q,intelligence as i,sys\nwith q.worker_lock(sys.argv[1]):\n c=pes.connect(sys.argv[1])\n with i.tx(c): q.change(c,sys.argv[2],"queued","running")\n os._exit(17)';p=subprocess.run([sys.executable,'-c',script,str(self.path),j['job_id']]);self.assertEqual(p.returncode,17);self.assertIsNone(q.work(self.path));self.assertEqual(q.job(self.c,j['job_id'])['state'],'uncertain')
if __name__=='__main__':unittest.main(verbosity=2)
