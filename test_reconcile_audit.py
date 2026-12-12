import hashlib,json,sqlite3,subprocess,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import pes,control as q,intelligence as i,reconcile_audit as ra,capabilities as cap
class ReconcileTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.path=Path(self.tmp.name)/'work.db';pes.initialize(self.path);self.c=pes.connect(self.path);self.addCleanup(self.c.close)
 def run_job(self,name='test',text='Please count the words',source=None,expect='completed'):
  i.create_session(self.c,name,text);i.attach(self.c,name,{'source':source or {'type':'text.raw/v1','value':'one two three'}})
  a=i.assess(self.c,name);i.approve(self.c,a['review_id'],a['plan_sha256']);q.enqueue(self.c,'intake',a['review_id'])
  out=q.work(self.path);self.assertEqual(out['receipt']['run']['status'],expect);return out['receipt']['run']['run_id']
 def rewrite(self,table,key_col,key,col,value):
  """Rewrite a mutable row the way a forger would, then re-stamp any digest beside it."""
  self.c.execute(f'UPDATE {table} SET {col}=? WHERE {key_col}=?',(value,key))
  if table=='artifacts':self.c.execute('UPDATE artifacts SET sha256=? WHERE artifact_id=?',(hashlib.sha256(value.encode()).hexdigest(),key))
  self.c.commit()
 def steps(self,rid):return [r[0].split(':t:')[1] for r in self.c.execute('SELECT ticket_id FROM tickets WHERE run_id=? ORDER BY ticket_id',(rid,))]

 def test_clean_run_reconciles(self):
  rid=self.run_job();a=ra.audit(self.c)
  self.assertEqual(a['reconcile_status'],'pass');self.assertEqual(a['failed_runs'],[]);self.assertEqual(a['unanchored_runs'],[])
  self.assertEqual([r['run_id'] for r in a['runs']],[rid]);self.assertGreater(a['runs'][0]['checks'],4)
  self.assertEqual(a['runs'][0]['failures'],[]);self.assertEqual(a['runs'][0]['not_rederivable'],[])
 def test_plan_digest_anchors_the_intake_event(self):
  rid=self.run_job();r=ra.audit(self.c)['runs'][0]
  ev=json.loads(self.c.execute("SELECT data_json FROM events WHERE run_id=? AND event_type='intake_received'",(rid,)).fetchone()[0])
  self.assertEqual(r['plan_sha256'],ev['fingerprint'])
  self.assertEqual(r['plan_sha256'],self.c.execute('SELECT plan_sha256 FROM intake_approvals WHERE review_id=?',(r['review_id'],)).fetchone()[0])
 def test_forged_attempt_is_caught(self):
  rid=self.run_job();last=self.steps(rid)[-1]
  self.rewrite('attempts','ticket_id',f'{rid}:t:{last}','result_json','999999')
  a=ra.audit(self.c);self.assertEqual(a['reconcile_status'],'fail');self.assertEqual(a['failed_runs'],[rid])
  self.assertIn('stored attempts does not equal the re-derived value',[f['issue'] for f in a['runs'][0]['failures']])
 def test_forged_evidence_is_caught(self):
  rid=self.run_job();last=self.steps(rid)[-1]
  self.rewrite('evidence','attempt_id',f'{rid}:attempt:{last}','payload_json','999999')
  a=ra.audit(self.c);self.assertEqual(a['reconcile_status'],'fail')
  self.assertIn('stored evidence does not equal the re-derived value',[f['issue'] for f in a['runs'][0]['failures']])
 def test_forged_output_artifact_with_restamped_digest_is_caught(self):
  rid=self.run_job();self.rewrite('artifacts','artifact_id',f'{rid}:output-artifact:result','content_json','999999')
  a=ra.audit(self.c);self.assertEqual(a['reconcile_status'],'fail')
  self.assertIn("output artifact 'result' does not equal the re-derived value",[f['issue'] for f in a['runs'][0]['failures']])
 def test_forged_receipt_with_restamped_digest_is_caught(self):
  rid=self.run_job();row=self.c.execute('SELECT content_json FROM artifacts WHERE artifact_id=?',(f'{rid}:receipt',)).fetchone()
  d=json.loads(row[0]);d['output']={'result':999999}
  self.rewrite('artifacts','artifact_id',f'{rid}:receipt','content_json',pes.json_text(d))
  a=ra.audit(self.c);self.assertEqual(a['reconcile_status'],'fail')
  self.assertIn('receipt output does not equal the re-derived value',[f['issue'] for f in a['runs'][0]['failures']])
 def test_every_mutable_copy_forged_at_once_is_still_caught(self):
  """A forgery is only useful if every stored copy agrees, so rewrite them all."""
  rid=self.run_job();last=self.steps(rid)[-1]
  self.rewrite('attempts','ticket_id',f'{rid}:t:{last}','result_json','999999')
  self.rewrite('evidence','attempt_id',f'{rid}:attempt:{last}','payload_json','999999')
  self.rewrite('artifacts','artifact_id',f'{rid}:output-artifact:result','content_json','999999')
  row=self.c.execute('SELECT content_json FROM artifacts WHERE artifact_id=?',(f'{rid}:receipt',)).fetchone()
  d=json.loads(row[0]);d['output']={'result':999999}
  self.rewrite('artifacts','artifact_id',f'{rid}:receipt','content_json',pes.json_text(d))
  a=ra.audit(self.c);self.assertEqual(a['reconcile_status'],'fail')
  self.assertGreaterEqual(len(a['runs'][0]['failures']),4)
 def test_the_plan_and_the_intake_event_cannot_be_rewritten(self):
  rid=self.run_job();rev=ra.audit(self.c)['runs'][0]['review_id']
  self.assertRaises(sqlite3.IntegrityError,self.c.execute,'UPDATE intake_plan_reviews SET plan_json=? WHERE review_id=?',('{}',rev))
  self.assertRaises(sqlite3.IntegrityError,self.c.execute,'UPDATE events SET data_json=? WHERE run_id=?',('{}',rid))
  self.assertRaises(sqlite3.IntegrityError,self.c.execute,'UPDATE intake_approvals SET plan_sha256=? WHERE review_id=?',('0'*64,rev))
 def test_unanchored_run_is_reported_not_passed(self):
  """A run driven straight through the engine persists no plan, so nothing can be re-derived."""
  import pes_next
  i.create_session(self.c,'direct','Please count the words');i.attach(self.c,'direct',{'source':{'type':'text.raw/v1','value':'one two'}})
  a=i.assess(self.c,'direct');plan=json.loads(i.review(self.c,a['review_id'])['plan_json'])
  pes_next.Engine(self.c,'direct-1').orchestrate(plan)
  a=ra.audit(self.c)
  self.assertIn('direct-1',a['unanchored_runs']);self.assertEqual(a['reconcile_status'],'not_applicable');self.assertEqual(a['runs'],[])
 def test_operation_outside_the_pure_catalog_is_incomplete_not_failed(self):
  rid=self.run_job();op=self.c.execute('SELECT operation_id FROM tickets WHERE run_id=? ORDER BY ticket_id',(rid,)).fetchone()[0]
  with patch.dict(cap.CAPS):
   del cap.CAPS[op]
   a=ra.audit(self.c)
  self.assertEqual(a['reconcile_status'],'incomplete');self.assertEqual(a['failed_runs'],[])
  self.assertTrue(any('not a pure local capability' in s['reason'] for s in a['runs'][0]['not_rederivable']))
 def test_handler_code_that_moved_is_unverifiable_not_a_failure(self):
  """tickets is append-only, so a pinned fingerprint cannot be rewritten: a mismatch
  means the module changed, which costs the ability to check the run, not that it is wrong."""
  self.run_job()
  with patch.object(cap.Capability,'fingerprint',lambda self:'0'*64):
   a=ra.audit(self.c)
  self.assertEqual(a['reconcile_status'],'incomplete');self.assertEqual(a['failed_runs'],[])
  r=a['runs'][0];self.assertEqual(r['failures'],[])
  self.assertEqual([m['step'] for m in r['handler_code_changed']],[self.steps(r['run_id'])[0]])
  self.assertEqual(r['handler_code_changed'][0]['actual'],'0'*64)
 def failing_job(self,name='bad'):
  """A supported goal whose input the handler refuses, so the run is recorded as failed."""
  rid=self.run_job(name=name,text='Calculate net expenditure',
                   source={'type':'expense.csv/v1','value':'category,amount_cents\nFood, 42 \nTools,-2\n'},
                   expect='failed')
  return rid
 def test_a_rejected_proposal_reconciles_as_recorded(self):
  rid=self.failing_job();a=ra.audit(self.c)
  self.assertEqual(a['reconcile_status'],'pass');self.assertEqual(a['failed_runs'],[])
  r=a['runs'][0];self.assertEqual(r['failures'],[]);self.assertEqual(r['not_rederivable'],[])
  self.assertTrue(r['rejected_as_recorded'])
  self.assertEqual(self.c.execute('SELECT COUNT(*) FROM proof_checks').fetchone()[0],0)
 def test_steps_behind_a_rejected_step_are_checked_for_being_cancelled(self):
  rid=self.failing_job();a=ra.audit(self.c);r=a['runs'][0]
  self.assertTrue(r['cancelled_as_recorded'])
  for sid in r['cancelled_as_recorded']:
   self.assertEqual(self.c.execute('SELECT current_state FROM tickets WHERE ticket_id=?',(f'{rid}:t:{sid}',)).fetchone()[0],'cancelled')
 def test_success_recorded_for_work_the_plan_rejects_is_caught(self):
  rid=self.failing_job();sid=ra.audit(self.c)['runs'][0]['rejected_as_recorded'][0]['step']
  self.c.execute("UPDATE attempts SET status='succeeded',result_json='4000' WHERE ticket_id=?",(f'{rid}:t:{sid}',));self.c.commit()
  a=ra.audit(self.c);self.assertEqual(a['reconcile_status'],'fail')
  self.assertTrue(any('for work the plan cannot produce' in f['issue'] for f in a['runs'][0]['failures']))
 def test_rejection_recorded_for_work_that_succeeds_is_caught(self):
  rid=self.run_job();last=self.steps(rid)[-1]
  self.c.execute("UPDATE attempts SET status='failed' WHERE ticket_id=?",(f'{rid}:t:{last}',));self.c.commit()
  a=ra.audit(self.c);self.assertEqual(a['reconcile_status'],'fail')
  self.assertIn('stored attempt records a rejection the plan does not produce',[f['issue'] for f in a['runs'][0]['failures']])
 def test_receipt_carrying_output_for_a_rejected_proposal_is_caught(self):
  rid=self.failing_job()
  row=self.c.execute('SELECT content_json FROM artifacts WHERE artifact_id=?',(f'{rid}:receipt',)).fetchone()
  d=json.loads(row[0]);d['output']={'result':4000}
  self.rewrite('artifacts','artifact_id',f'{rid}:receipt','content_json',pes.json_text(d))
  a=ra.audit(self.c);self.assertEqual(a['reconcile_status'],'fail')
  self.assertIn('receipt carries output for a proposal the plan rejects',[f['issue'] for f in a['runs'][0]['failures']])
 def test_cli_exit_codes(self):
  rid=self.run_job()
  def run():return subprocess.run([sys.executable,'pes_release.py','--db',str(self.path),'reconcile'],capture_output=True,text=True)
  ok=run();self.assertEqual(ok.returncode,0);self.assertEqual(json.loads(ok.stdout)['reconcile_status'],'pass')
  self.rewrite('attempts','ticket_id',f'{rid}:t:{self.steps(rid)[-1]}','result_json','999999')
  bad=run();self.assertEqual(bad.returncode,2);self.assertEqual(json.loads(bad.stdout)['reconcile_status'],'fail')
 def test_health_still_reports_ok_on_a_forged_database(self):
  """health audits structure, not values; that is why reconcile exists beside it."""
  rid=self.run_job();self.rewrite('attempts','ticket_id',f'{rid}:t:{self.steps(rid)[-1]}','result_json','999999')
  self.assertEqual(q.audit(self.c)['integrity'],'ok');self.assertEqual(ra.audit(self.c)['reconcile_status'],'fail')
if __name__=='__main__':unittest.main()
