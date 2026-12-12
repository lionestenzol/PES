import json,sqlite3,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import intelligence as i, pes, pes_next as nxt, capabilities as cap
class IntakeTests(unittest.TestCase):
 def setUp(self):
  tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.path=Path(tmp.name)/'work.db';pes.initialize(self.path);i.migrate(self.path);self.c=pes.connect(self.path);self.addCleanup(self.c.close)
 def start(self,goal='Prepare an expense report',data=True):
  i.create_session(self.c,'s',goal)
  if data:i.attach(self.c,'s',{'source':{'type':'expense.csv/v1','value':cap.FIXTURE}})
 def approve(self,r):return i.approve(self.c,r['review_id'],r['plan_sha256'])
 def test_missing_then_supplied(self):
  self.start(data=False);r=i.assess(self.c,'s');self.assertEqual(r['decision']['status'],'clarification');self.assertIsNone(r['plan']);i.attach(self.c,'s',{'source':{'type':'expense.csv/v1','value':cap.FIXTURE}});r=i.assess(self.c,'s');self.assertEqual(r['decision']['goal'],'expense.report/v1');self.assertEqual(len(r['plan']['steps']),4);self.approve(r);out=i.execute(self.c,r['review_id']);self.assertEqual(out['run']['status'],'completed');self.assertIn('4000 cents',out['output']['result'])
 def test_natural_language_text(self):
  self.start('Please count the words',False);i.attach(self.c,'s',{'text':{'type':'text.raw/v1','value':'a b A'}});r=i.assess(self.c,'s');self.assertEqual(r['decision']['goal'],'text.count/v1');self.approve(r);self.assertEqual(i.execute(self.c,r['review_id'])['output']['result'],3)
 def test_ambiguous_sources(self):
  self.start();i.attach(self.c,'s',{'other':{'type':'expense.csv/v1','value':'category,amount_cents\nNew,50\n'}});r=i.assess(self.c,'s');self.assertEqual(r['decision']['status'],'clarification');self.assertIn('other',r['decision']['question']);r=i.assess(self.c,'s',lambda m:i.select_sources(m,'expense.net/v1',['other']),'human');self.approve(r);self.assertEqual(i.execute(self.c,r['review_id'])['output']['result'],50)
 def test_ambiguous_goal_then_answer(self):
  self.start('Please analyze my spending');self.assertEqual(i.assess(self.c,'s')['decision']['status'],'clarification');i.add_message(self.c,'s','expense.net/v1');r=i.assess(self.c,'s');self.assertEqual(r['decision']['goal'],'expense.net/v1')
 def test_negation_and_compound(self):
  self.start('Prepare an expense report and word count');self.assertEqual(i.assess(self.c,'s')['decision']['status'],'clarification');i.add_message(self.c,'s','Do not calculate anything');self.assertEqual(i.assess(self.c,'s')['decision']['status'],'clarification')
 def test_no_implicit_execution(self):
  self.start();r=i.assess(self.c,'s');self.assertRaises(cap.ContractError,i.execute,self.c,r['review_id']);self.assertEqual(self.c.execute('select count(*) from runs').fetchone()[0],0)
 def test_wrong_approval_hash(self):
  self.start();r=i.assess(self.c,'s');self.assertRaises(cap.ContractError,i.approve,self.c,r['review_id'],'0'*64)
 def test_changed_intent_invalidates_approval(self):
  self.start();r=i.assess(self.c,'s');self.approve(r);i.add_message(self.c,'s','Actually only net expenditure');self.assertRaises(cap.ContractError,i.execute,self.c,r['review_id']);self.assertEqual(self.c.execute('select count(*) from runs').fetchone()[0],0)
 def test_new_decision_invalidates_prior(self):
  self.start();r=i.assess(self.c,'s');self.approve(r);i.assess(self.c,'s');self.assertRaises(cap.ContractError,i.execute,self.c,r['review_id'])
 def test_catalog_change_invalidates_review(self):
  self.start();r=i.assess(self.c,'s');self.approve(r);self.c.execute("update capability_contracts set verification_status='retired' where operation_id='rows.count/v1'");self.assertRaises(cap.ContractError,i.execute,self.c,r['review_id'])
 def test_model_metadata_only(self):
  self.start('Count word frequency',False);i.attach(self.c,'s',{'source':{'type':'text.raw/v1','value':'PRIVATE_MARKER_529'}});m,_=i.context(self.c,'s');self.assertNotIn('PRIVATE_MARKER_529',json.dumps(i.model_request(m)))
 def test_external_proposal(self):
  self.start('Could you tell me how much I used?');r=i.assess(self.c,'s',lambda m:i.decision('proposed','expense.net/v1',['source'],reason='net requested'),'mock-model');self.approve(r);self.assertEqual(i.execute(self.c,r['review_id'])['output']['result'],4000)
 def test_model_invented_goal_or_source(self):
  self.start();
  for goal,sources in [('unregistered/v1',['source']),('expense.net/v1',['invented'])]:
   r=i.assess(self.c,'s',lambda m:i.decision('proposed',goal,sources),'mock');self.assertEqual(r['decision']['status'],'rejected');self.assertIsNone(r['plan'])
 def test_model_extra_code_rejected(self):
  self.start();d=i.decision('proposed','expense.net/v1',['source']);d['code']='print(123)';r=i.assess(self.c,'s',lambda m:d,'mock');self.assertEqual(r['decision']['status'],'rejected')
 def test_wrong_source_type(self):
  self.start();r=i.assess(self.c,'s',lambda m:i.decision('proposed','text.count/v1',['source']),'mock');self.assertEqual(r['decision']['status'],'clarification')
 def test_model_exception_persisted(self):
  self.start();
  def fail(m):raise RuntimeError('offline failure')
  r=i.assess(self.c,'s',fail,'mock');self.assertEqual(r['decision']['status'],'rejected');self.assertIn('offline failure',i.history(self.c,'s')['decisions'][0]['response_json'])
 def test_http_adapter_mock(self):
  self.start();d=i.decision('proposed','expense.net/v1',['source']);raw=json.dumps({'choices':[{'message':{'content':json.dumps(d)}}]}).encode()
  from unittest.mock import MagicMock
  opener=MagicMock();opener.open.return_value.__enter__.return_value.read.return_value=raw
  with patch.object(i.urllib.request,'build_opener',return_value=opener):
   r=i.assess(self.c,'s',lambda m:i.external_model(m,'https://example.invalid/chat','test-model','secret'),'mock-http')
  self.assertEqual(r['decision']['status'],'proposed');self.assertNotIn('secret',json.dumps(i.history(self.c,'s')))
 def test_http_disallows_plain_remote(self):
  self.start();m,_=i.context(self.c,'s');self.assertRaises(cap.ContractError,i.external_model,m,'http://example.invalid/chat','test')
 def test_strict_json(self):
  self.assertRaises(cap.ContractError,i.strict_json,'{"a":1,"a":2}');self.assertRaises(cap.ContractError,i.strict_json,'{"a":NaN}')
 def test_failed_execution_link_and_replay(self):
  self.start(data=False);i.attach(self.c,'s',{'source':{'type':'expense.csv/v1','value':'category,amount_cents\nFood,3.5\n'}});r=i.assess(self.c,'s');self.approve(r);receipt=i.execute(self.c,r['review_id']);self.assertEqual(receipt['run']['status'],'failed');self.assertEqual(i.execute(self.c,r['review_id']),receipt);self.assertEqual(i.history(self.c,'s')['decisions'][0]['run_id'],receipt['run']['run_id'])
 def test_success_replay_and_history(self):
  self.start();r=i.assess(self.c,'s');self.approve(r);receipt=i.execute(self.c,r['review_id']);count=self.c.execute('select count(*) from attempts').fetchone()[0];self.assertEqual(i.execute(self.c,r['review_id']),receipt);self.assertEqual(self.c.execute('select count(*) from attempts').fetchone()[0],count);self.assertEqual(i.history(self.c,'s')['decisions'][0]['run_id'],receipt['run']['run_id'])
 def test_append_only(self):
  self.start();r=i.assess(self.c,'s');self.approve(r)
  for statement in ["update intake_dialogue set content='tamper'",'delete from intake_sources','delete from intake_approvals','update intake_plan_reviews set plan_json=\'{}\'']:
   self.assertRaises(sqlite3.IntegrityError,self.c.execute,statement)
 def test_migration_preserves_existing_runs(self):
  p=nxt.discover(self.c,'old',{'source':{'type':'expense.csv/v1','value':cap.FIXTURE}},'expense.net/v1');receipt=nxt.Engine(self.c,'legacy').orchestrate(p);i.migrate(self.path);self.assertEqual(nxt.Engine(self.c,'legacy').show(),receipt);self.assertEqual(self.c.execute('pragma foreign_key_check').fetchall(),[])
 def test_clean_registry(self):
  self.assertEqual(self.c.execute('select count(*) from components').fetchone()[0],69);self.assertEqual(len(nxt.inventory(self.c)),11);self.assertEqual(self.c.execute('select count(*) from intake_sessions').fetchone()[0],0);self.assertEqual(self.c.execute('pragma integrity_check').fetchone()[0],'ok')
if __name__=='__main__':unittest.main(verbosity=2)
