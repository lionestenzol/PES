"""Runtime 0.7 recovery verification, isolated databases."""
import copy,json,sqlite3,tempfile,unittest
from pathlib import Path
from dataclasses import replace
from unittest.mock import patch
import pes,pes_next as nxt,capabilities as cap,resilience as r,experience as e
BAD='category,amount_cents\nFood, 42 \nTools,-2\n'
AMBIG='category,amount_cents\nFood,3.5\n'
GOOD='category,amount_cents\nFood,350\n'
class RecoveryTests(unittest.TestCase):
 def setUp(self):
  d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup);self.path=Path(d.name)/'work.db';pes.initialize(self.path);self.c=pes.connect(self.path);self.addCleanup(self.c.close)
 def original(self,raw=BAD,rid='bad'):
  p=nxt.discover(self.c,'Calculate net expenditure',{'source':{'type':'expense.csv/v1','value':raw}},'expense.net/v1');return nxt.Engine(self.c,rid).orchestrate(p)
 def proposal(self,raw=BAD,corrected=None):
  self.original(raw);return r.propose(self.c,'bad',corrected)
 def approve(self,p):return r.approve(self.c,p['case_id'],p['review_sha256'],'test operator')
 def execute(self,p):self.approve(p);return r.execute(self.c,p['case_id'])
 def test_clean(self):self.assertEqual(self.c.execute('SELECT count(*) FROM recovery_cases').fetchone()[0],0)
 def test_diagnosis(self):self.original();d=r.diagnose(self.c,'bad');self.assertTrue(d['eligible']);self.assertEqual(d['failure']['error_code'],'invalid_input')
 def test_format_repair(self):
  p=self.proposal();self.assertEqual(p['diagnosis']['repair_mode'],'format_only');self.assertEqual(self.execute(p)['output']['result'],40)
 def test_no_invented_amount(self):
  self.original(AMBIG);self.assertRaises(cap.ContractError,r.propose,self.c,'bad');self.assertEqual(self.c.execute('SELECT count(*) FROM recovery_cases').fetchone()[0],0)
 def test_supplied_correction(self):
  p=self.proposal(AMBIG,GOOD);self.assertEqual(p['diagnosis']['repair_mode'],'operator_supplied');self.assertEqual(self.execute(p)['output']['result'],350)
 def test_invalid_correction_rejected(self):self.original();self.assertRaises(ValueError,r.propose,self.c,'bad',AMBIG)
 def test_no_approval(self):p=self.proposal();self.assertRaises(cap.ContractError,r.execute,self.c,p['case_id']);self.assertEqual(self.c.execute('SELECT count(*) FROM runs').fetchone()[0],1)
 def test_wrong_approval(self):p=self.proposal();self.assertRaises(cap.ContractError,r.approve,self.c,p['case_id'],'0'*64,'test')
 def test_immutable_review(self):
  p=self.proposal();self.assertRaises(sqlite3.IntegrityError,self.c.execute,'UPDATE recovery_cases SET plan_json=\'{}\' WHERE case_id=?',(p['case_id'],))
 def test_replay_idempotent(self):
  p=self.proposal();a=self.execute(p);b=r.execute(self.c,p['case_id']);self.assertEqual(a,b);self.assertEqual(self.c.execute('SELECT count(*) FROM runs').fetchone()[0],2)
 def test_original_receipt_preserved(self):
  a=self.original();p=r.propose(self.c,'bad');self.execute(p);self.assertEqual(nxt.Engine(self.c,'bad').show(),a);self.assertEqual(self.c.execute("SELECT status FROM runs WHERE run_id='bad'").fetchone()[0],'failed');self.assertEqual(self.c.execute("SELECT status FROM failures WHERE run_id='bad'").fetchone()[0],'resolved')
 def test_lineage_and_resolution(self):
  p=self.proposal();v=self.execute(p);self.assertEqual(v['run']['parent_run_id'],'bad');self.assertEqual(v['recovery']['root_run_id'],'bad');row=self.c.execute('SELECT * FROM resolutions').fetchone();self.assertEqual(row['troubleshooting_run_id'],v['run']['run_id']);self.assertEqual(row['troubleshooting_ticket_id'],v['run']['run_id']+':t:'+p['diagnosis']['failed_step']);self.assertEqual(v['recovery']['outcome']['outcome'],'completed')
 def test_reject_completed_parent(self):self.original(GOOD);self.assertRaises(cap.ContractError,r.diagnose,self.c,'bad')
 def test_single_case(self):self.proposal();self.assertRaises(cap.ContractError,r.propose,self.c,'bad')
 def test_corrupted_parent_receipt(self):
  p=self.proposal();self.c.execute("UPDATE artifacts SET content_json='{}' WHERE artifact_id IN (SELECT artifact_id FROM exports WHERE run_id='bad')");self.assertRaises(ValueError,self.approve,p)
 def test_stale_revision(self):
  p=self.proposal();self.c.execute("UPDATE capability_contracts SET implementation_sha256=? WHERE operation_id='csv.normalize/v1'",('0'*64,));self.assertRaises(cap.ContractError,self.approve,p)
 def test_proof_rejection_escalates(self):
  self.original(GOOD,'ok');p=nxt.discover(self.c,'Net',{'source':{'type':'expense.csv/v1','value':GOOD}},'expense.net/v1');old=cap.CAPS['rows.net/v1']
  def reject(a,v):return False
  reject.__name__=old.verifier.__name__
  with patch.dict(cap.CAPS,{'rows.net/v1':replace(old,verifier=reject)}):nxt.Engine(self.c,'proofbad').orchestrate(p)
  d=r.diagnose(self.c,'proofbad');self.assertFalse(d['eligible']);self.assertIn('proof_rejected',d['reason'])
 def test_failed_recovery_does_not_resolve(self):
  p=self.proposal();self.approve(p);old=cap.CAPS['rows.net/v1']
  def reject(a,v):return False
  reject.__name__=old.verifier.__name__
  with patch.dict(cap.CAPS,{'rows.net/v1':replace(old,verifier=reject)}):v=r.execute(self.c,p['case_id'])
  self.assertEqual(v['run']['status'],'failed');self.assertEqual(self.c.execute("SELECT status FROM failures WHERE run_id='bad'").fetchone()[0],'open');self.assertEqual(self.c.execute('SELECT count(*) FROM resolutions').fetchone()[0],0)
 def test_child_collision(self):
  p=self.proposal();self.approve(p);nxt.Engine(self.c,p['child_run_id']).orchestrate(p['plan']);self.assertRaises(cap.ContractError,r.execute,self.c,p['case_id'])
 def test_experience_records_both(self):
  p=self.proposal();self.execute(p);self.assertEqual(e.refresh(self.c)['imported'],2);x=e.stats(self.c)['patterns'][0];self.assertEqual((x['successes'],x['failures']),(1,1))
 def test_migration_idempotent(self):
  p=self.proposal();self.execute(p);r.install(self.path);self.assertEqual(self.c.execute('SELECT count(*) FROM recovery_outcomes').fetchone()[0],1);self.assertEqual(self.c.execute('PRAGMA integrity_check').fetchone()[0],'ok');self.assertFalse(self.c.execute('PRAGMA foreign_key_check').fetchall())
 def test_depth_budget(self):
  # Controlled fault injection: parser fails at execution, after the review preflight succeeded.
  self.original();old=cap.CAPS['csv.normalize/v1']
  def fail(a):raise pes.DataError('injected data failure')
  fail.__name__=old.handler.__name__
  parent='bad'
  for idx in range(2):
   p=r.propose(self.c,parent,GOOD.replace('350',str(350+idx)));self.approve(p)
   with patch.dict(cap.CAPS,{'csv.normalize/v1':replace(old,handler=fail)}):v=r.execute(self.c,p['case_id'])
   self.assertEqual(v['run']['status'],'failed');parent=v['run']['run_id']
  d=r.diagnose(self.c,parent);self.assertFalse(d['eligible']);self.assertIn('budget',d['reason'])
if __name__=='__main__':unittest.main(verbosity=2)
