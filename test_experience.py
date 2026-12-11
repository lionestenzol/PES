"""Runtime 0.6 experience and regression checks."""
import copy,json,sqlite3,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import pes,pes_next as nxt,capabilities as cap,experience as e,intelligence as i,connectivity as con
class ExperienceTests(unittest.TestCase):
 def setUp(self):
  t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.path=Path(t.name)/'work.db';pes.initialize(self.path);self.c=pes.connect(self.path);self.addCleanup(self.c.close)
  self.inputs={'source':{'type':'expense.csv/v1','value':cap.FIXTURE}}
 def plan(self,goal='expense.net/v1',inputs=None):return nxt.discover(self.c,'PRIVATE_INTENT_606',inputs or self.inputs,goal)
 def run_plan(self,rid='a',p=None):return nxt.Engine(self.c,rid).orchestrate(p or self.plan())
 def select(self,inputs=None,goal='expense.net/v1'):return e.choose(self.c,'new intent',inputs or self.inputs,goal)
 def test_clean(self):self.assertEqual(e.stats(self.c),{'patterns':[],'operations':[],'scope':'Observed outcomes, not causal estimates or guarantees'})
 def test_fresh(self):self.assertEqual(self.select()[1]['strategy'],'fresh-discovery')
 def test_reuse(self):
  self.run_plan();p,s=self.select();self.assertEqual(s['strategy'],'historical-pattern');self.assertEqual(self.run_plan('b',p)['output']['result'],4000)
 def test_new_data(self):
  self.run_plan();p,s=self.select({'fresh':{'type':'expense.csv/v1','value':'category,amount_cents\nNew,12\nNew,-4\n'}});self.assertEqual(s['strategy'],'historical-pattern');self.assertEqual(self.run_plan('b',p)['output']['result'],8);self.assertEqual(set(p['inputs']),{'fresh'})
 def test_no_value_or_intent_in_template(self):
  self.run_plan();e.refresh(self.c);s=self.c.execute('select template_json from experience_patterns').fetchone()[0];self.assertNotIn('PRIVATE_INTENT_606',s);self.assertNotIn('Food',s);self.assertNotIn('1299',s);self.assertNotIn('"value"',s)
 def test_dedup_replay(self):
  self.run_plan();self.run_plan();self.assertEqual(e.refresh(self.c)['imported'],1);self.assertEqual(e.refresh(self.c)['imported'],0);self.assertEqual(e.stats(self.c)['patterns'][0]['runs'],1)
 def test_canonical_renaming(self):
  p=self.plan('expense.report/v1');q=copy.deepcopy(p);ids={s['id']:'renamed'+s['id'] for s in q['steps']};q['inputs']['renamed']=q['inputs'].pop('source')
  for s in q['steps']:
   s['id']=ids[s['id']]
   for b in s['bindings'].values():
    if 'input' in b:b['input']='renamed'
    else:b['step']=ids[b['step']]
  q['outputs']['result']['step']=ids[q['outputs']['result']['step']];q['steps'].reverse();self.assertEqual(e.template(self.c,p),e.template(self.c,q))
 def test_failure_not_reused(self):
  p=self.plan(inputs={'source':{'type':'expense.csv/v1','value':'category,amount_cents\nFood,3.5\n'}});self.assertEqual(self.run_plan(p=p)['run']['status'],'failed');self.assertEqual(self.select()[1]['strategy'],'fresh-discovery');r=e.stats(self.c)['patterns'][0];self.assertEqual((r['successes'],r['failures']),(0,1))
 def test_failure_penalty(self):
  self.run_plan();p=self.plan(inputs={'source':{'type':'expense.csv/v1','value':'category,amount_cents\nFood,3.5\n'}});self.run_plan('bad',p);self.assertEqual(self.select()[1]['strategy'],'fresh-discovery');self.assertEqual(e.stats(self.c)['patterns'][0]['runs'],2)
 def test_capability_stats(self):
  self.run_plan();p=self.plan(inputs={'source':{'type':'expense.csv/v1','value':'bad csv'}});self.run_plan('bad',p);e.refresh(self.c);s={x['operation_id']:x for x in e.stats(self.c)['operations']};self.assertEqual(s['csv.normalize/v1']['attempts'],2);self.assertEqual(s['csv.normalize/v1']['execution_failed'],1);self.assertEqual(s['rows.net/v1']['accepted'],1)
 def test_proof_failed(self):
  from dataclasses import replace
  old=cap.CAPS['rows.net/v1'];p=self.plan()
  with patch.dict(cap.CAPS,{'rows.net/v1':replace(old,verifier=lambda a,r:False)}):
   # Preserve approved verifier identity for the test-only substitution.
   cap.CAPS['rows.net/v1'].verifier.__name__=old.verifier.__name__;r=self.run_plan(p=p)
  self.assertEqual(r['run']['status'],'failed');e.refresh(self.c);s={x['operation_id']:x for x in e.stats(self.c)['operations']};self.assertEqual(s['rows.net/v1']['proof_failed'],1)
 def test_bad_receipt_skipped(self):
  self.run_plan();self.c.execute("UPDATE artifacts SET content_json='{}' WHERE artifact_id IN (SELECT artifact_id FROM exports WHERE run_id='a')");r=e.refresh(self.c);self.assertEqual(r['imported'],0);self.assertEqual(r['skipped'][0]['run_id'],'a')
 def test_tamper_after_index(self):
  self.run_plan();e.refresh(self.c);self.c.execute("UPDATE artifacts SET content_json='{}' WHERE artifact_id IN (SELECT artifact_id FROM exports WHERE run_id='a')");self.assertEqual(self.select()[1]['strategy'],'fresh-discovery')
 def test_stale_revision(self):
  p=self.plan();t=e.template(self.c,p);t['steps'][0]['revision']='0'*64;self.assertRaises(cap.ContractError,e.instantiate,self.c,t,'new',self.inputs,'expense.net/v1')
 def test_wrong_goal(self):
  self.run_plan();self.assertEqual(self.select(goal='expense.categories/v1')[1]['strategy'],'fresh-discovery')
 def test_legacy_unsupported_shape(self):
  p=self.plan();p['outputs']['extra']=dict(p['outputs']['result']);self.run_plan(p=p);self.assertEqual(e.refresh(self.c)['skipped'][0]['run_id'],'a')
 def test_no_external_pattern(self):
  path=self.path.parent/'test.txt';path.write_text('apple pear');src=con.grant(self.c,'file','source',str(path),'test');p=self.plan('text.count/v1',{'source':src});self.assertEqual(self.run_plan(p=p)['run']['status'],'completed');self.assertEqual(e.refresh(self.c)['skipped'][0]['run_id'],'a');self.assertEqual(e.stats(self.c)['patterns'],[])
 def test_intake_reuses_and_requires_approval(self):
  self.run_plan();i.create_session(self.c,'new','Calculate net expenditure');i.attach(self.c,'new',self.inputs);r=i.assess(self.c,'new');self.assertEqual(r['planning_selection']['strategy'],'historical-pattern');self.assertRaises(cap.ContractError,i.execute,self.c,r['review_id']);i.approve(self.c,r['review_id'],r['plan_sha256']);self.assertEqual(i.execute(self.c,r['review_id'])['output']['result'],4000);self.assertIn('historical-pattern',i.history(self.c,'new')['decisions'][0]['response_json'])
 def test_append_only(self):
  self.run_plan();e.refresh(self.c)
  for s in ('DELETE FROM experience_observations','DELETE FROM experience_patterns','DELETE FROM experience_operation_observations','UPDATE experience_observations SET outcome=\'failed\''):self.assertRaises(sqlite3.IntegrityError,self.c.execute,s)
 def test_migration_existing_run(self):
  self.run_plan();e.install(self.path);self.assertEqual(e.refresh(self.c)['imported'],1);self.assertEqual(self.c.execute('pragma foreign_key_check').fetchall(),[])
 def test_competing_pattern_ranking(self):
  p=self.plan('expense.report/v1');self.run_plan('short',p);q=copy.deepcopy(p);norm=next(s for s in q['steps'] if s['operation']=='csv.normalize/v1');dup=copy.deepcopy(norm);dup['id']='duplicate';q['steps'].append(dup);next(s for s in q['steps'] if s['operation']=='rows.count/v1')['bindings']['rows']={'step':'duplicate'};self.run_plan('long1',q);self.run_plan('long2',q);out,selection=self.select(goal='expense.report/v1');self.assertEqual(selection['pattern']['successes'],2);self.assertEqual(len(out['steps']),5);self.assertEqual(len(e.stats(self.c)['patterns']),2)
if __name__=='__main__':unittest.main(verbosity=2)
