"""Runtime 0.8 verification using isolated synthetic working databases."""
import json,sqlite3,tempfile,unittest
from pathlib import Path
from dataclasses import replace
from unittest.mock import patch
import pes,pes_next as nxt,capabilities as cap,development as d,experience

class DevelopmentTests(unittest.TestCase):
 def setUp(self):
  temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.path=Path(temp.name)/'work.db';pes.initialize(self.path);self.c=pes.connect(self.path);self.addCleanup(self.c.close)
 def audit(self):return d.audit(self.c)
 def proposal(self,op='words.count/v1'):
  a=self.audit();return d.propose(self.c,a['audit_id'],op)
 def approve(self,p):return d.approve(self.c,p['proposal_id'],p['review_sha256'],'test operator')
 def run_case(self,p):self.approve(p);return d.execute(self.c,p['proposal_id'])
 def count(self,t):return self.c.execute('SELECT count(*) FROM '+t).fetchone()[0]
 def test_clean(self):self.assertEqual(self.count('development_audits'),0);self.assertEqual(self.count('implementation_refs'),0)
 def test_audit(self):
  a=self.audit();self.assertEqual(len(a['components']),69);self.assertEqual(len(a['findings']),11);self.assertTrue(all(f['status']=='mapping_gap' for f in a['findings']));self.assertGreater(a['symbol_count'],100);self.assertEqual(self.count('development_audits'),1)
 def test_scan_not_authorized(self):self.audit();self.assertEqual(self.count('capability_contracts'),13);self.assertEqual(self.count('runs'),0)
 def test_proposal_has_typed_ticket(self):
  p=self.proposal();self.assertEqual(p['review']['plan']['steps'][0]['operation'],'words.count/v1');self.assertEqual(p['review']['expected_result'],3);self.assertEqual(self.count('implementation_refs'),0)
 def test_unknown_capability(self):a=self.audit();self.assertRaises(cap.ContractError,d.propose,self.c,a['audit_id'],'unknown/v1')
 def test_external_not_eligible(self):a=self.audit();self.assertRaises(cap.ContractError,d.propose,self.c,a['audit_id'],'connector.http.get/v1')
 def test_no_approval(self):p=self.proposal();self.assertRaises(cap.ContractError,d.execute,self.c,p['proposal_id']);self.assertEqual(self.count('runs'),0)
 def test_bad_approval(self):p=self.proposal();self.assertRaises(cap.ContractError,d.approve,self.c,p['proposal_id'],'0'*64,'test');self.assertEqual(self.count('development_approvals'),0)
 def test_no_actor(self):p=self.proposal();self.assertRaises(cap.ContractError,d.approve,self.c,p['proposal_id'],p['review_sha256'],' ')
 def test_applied(self):
  p=self.proposal();r=self.run_case(p);self.assertEqual(r['output'],{'result':3});self.assertEqual(r['development']['outcome']['outcome'],'applied');self.assertEqual(self.count('implementation_refs'),2);self.assertEqual(len(r['proof']),1);self.assertEqual(r['proof'][0]['result'],'pass');self.assertEqual(r['tickets'][0]['current_state'],'completed')
 def test_second_domain(self):
  p=self.proposal('rows.net/v1');r=self.run_case(p);self.assertEqual(r['output']['result'],4000);self.assertEqual(self.count('implementation_refs'),2)
 def test_audit_feedback(self):
  p=self.proposal();self.run_case(p);a=self.audit();f=next(x for x in a['findings'] if x['operation']=='words.count/v1');self.assertEqual(f['status'],'mapped');self.assertFalse(f['missing_refs']);self.assertRaises(cap.ContractError,d.propose,self.c,a['audit_id'],'words.count/v1')
 def test_replay(self):p=self.proposal();a=self.run_case(p);self.assertEqual(a,d.execute(self.c,p['proposal_id']));self.assertEqual(self.count('runs'),1);self.assertEqual(self.count('implementation_refs'),2)
 def test_stale_source(self):
  p=self.proposal();self.approve(p)
  with patch.object(d,'snapshot',return_value={'changed':'x'}):self.assertRaises(cap.ContractError,d.execute,self.c,p['proposal_id'])
  self.assertEqual(self.count('runs'),0)
 def test_stale_revision(self):
  p=self.proposal();self.approve(p);self.c.execute("UPDATE capability_contracts SET implementation_sha256=? WHERE operation_id='words.count/v1'",('0'*64,));self.assertRaises(cap.ContractError,d.execute,self.c,p['proposal_id']);self.assertEqual(self.count('runs'),0)
 def test_immutable(self):
  p=self.proposal();self.approve(p)
  for table in ('development_audits','development_proposals','development_approvals'):
   self.assertRaises(sqlite3.IntegrityError,self.c.execute,'DELETE FROM '+table)
 def test_rejected_proof(self):
  p=self.proposal();self.approve(p);old=cap.CAPS['words.count/v1']
  def reject(a,v):return False
  reject.__name__=old.verifier.__name__
  with patch.dict(cap.CAPS,{old.id:replace(old,verifier=reject)}):r=d.execute(self.c,p['proposal_id'])
  self.assertEqual(r['run']['status'],'failed');self.assertEqual(r['development']['outcome']['outcome'],'rejected');self.assertEqual(self.count('implementation_refs'),0)
 def test_independent_fixture_mismatch(self):
  p=self.proposal();self.approve(p);old=cap.CAPS['words.count/v1']
  def wrong(a):return 999
  def accept(a,v):return True
  wrong.__name__=old.handler.__name__;accept.__name__=old.verifier.__name__
  with patch.dict(cap.CAPS,{old.id:replace(old,handler=wrong,verifier=accept)}):r=d.execute(self.c,p['proposal_id'])
  self.assertEqual(r['run']['status'],'completed');self.assertEqual(r['development']['outcome']['outcome'],'rejected');self.assertEqual(self.count('implementation_refs'),0)
 def test_collision(self):p=self.proposal();self.approve(p);nxt.Engine(self.c,p['run_id']).orchestrate(p['review']['plan']);self.assertRaises(cap.ContractError,d.execute,self.c,p['proposal_id']);self.assertEqual(self.count('implementation_refs'),0)
 def test_stale_mapping(self):
  p=self.proposal();a=self.audit();q=d.propose(self.c,a['audit_id'],'words.count/v1');self.approve(q);self.run_case(p);self.assertRaises(cap.ContractError,d.execute,self.c,q['proposal_id'])
 def test_corrupted_receipt(self):
  p=self.proposal();self.run_case(p);self.c.execute("UPDATE artifacts SET content_json='{}' WHERE artifact_id IN (SELECT artifact_id FROM exports WHERE run_id=?)",(p['run_id'],));self.assertRaises(ValueError,d.execute,self.c,p['proposal_id'])
 def test_migration_idempotent(self):
  p=self.proposal();self.run_case(p);d.install(self.path);self.assertEqual(self.count('development_outcomes'),1);self.assertEqual(self.c.execute('PRAGMA integrity_check').fetchone()[0],'ok');self.assertFalse(self.c.execute('PRAGMA foreign_key_check').fetchall())
 def test_no_experience_pollution(self):
  p=self.proposal();self.run_case(p);self.assertEqual(experience.refresh(self.c)['imported'],0);self.assertEqual(self.count('experience_observations'),0)
if __name__=='__main__':unittest.main(verbosity=2)
