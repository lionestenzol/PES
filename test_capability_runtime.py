"""Regression and adversarial checks for generic runtime 0.3 (standard library)."""
import copy,json,sqlite3,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import pes,pes_next as nxt,capabilities as cap

class GenericRuntimeTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.db=Path(tmp.name)/'work.db';pes.initialize(self.db);self.c=pes.connect(self.db);self.addCleanup(self.c.close)
        self.inputs={'source':{'type':'expense.csv/v1','value':cap.FIXTURE}}
    def plan(self,goal='expense.report/v1',inputs=None):return nxt.discover(self.c,'User-approved '+goal,inputs or self.inputs,goal)
    def run_plan(self,p,id='case'):return nxt.Engine(self.c,id).orchestrate(p)
    def assert_stopped(self,r):self.assertEqual(r['run']['status'],'failed');self.assertIsNone(r['output'])
    def test_registry_exists_before_runs(self):
        self.assertEqual(len(nxt.inventory(self.c)),11);self.assertEqual(self.c.execute('select count(*) from runs').fetchone()[0],0)
        self.assertEqual(self.c.execute('select count(*) from components').fetchone()[0],69)
    def test_four_discovered_plans_same_engine(self):
        cases=[('expense.report/v1',None,'Food: 2000 cents\nTools: 2000 cents\nRows: 4\nNet: 4000 cents'),('expense.net/v1',None,4000),('expense.categories/v1',None,['Food','Tools']),('text.frequency/v1',{'input':{'type':'text.raw/v1','value':'a A b'}},{'a':2,'b':1})]
        for i,(goal,inputs,expected) in enumerate(cases):
            with self.subTest(goal=goal):
                r=self.run_plan(self.plan(goal,inputs),str(i));self.assertEqual(r['run']['status'],'completed');self.assertEqual(r['output']['result'],expected);self.assertTrue(all(x['result']=='pass' for x in r['proof']));self.assertEqual(len(r['tickets']),len(r['proof']))
    def test_dag_join_and_out_of_order_proposal(self):
        p=self.plan();p['steps'].reverse();r=self.run_plan(p);self.assertEqual(r['run']['status'],'completed');self.assertEqual(len(r['tickets']),4)
        report=next(t for t in r['tickets'] if t['operation_id']=='summary.report/v1');deps=[d for d in r['dependencies'] if d['scope']=='ticket' and d['successor_id']==report['ticket_id']];self.assertEqual(len(deps),2)
        ready=next(x['event_id'] for x in r['transitions'] if x['object_ref']==report['ticket_id'] and x['to_state']=='ready')
        for d in deps:self.assertLess(next(x['event_id'] for x in r['state_updates'] if x['target_id']==d['predecessor_id']),ready)
    def test_multi_output_plan(self):
        p=self.plan();summary=next(x['id'] for x in p['steps'] if x['operation']=='rows.summary/v1');p['outputs']['summary']={'step':summary};r=self.run_plan(p);self.assertEqual(r['output']['summary']['total_cents'],4000)
    def test_new_data_not_canned(self):
        p=self.plan('expense.net/v1',{'source':{'type':'expense.csv/v1','value':'category,amount_cents\nNew,12\nNew,-4\nOther,9\n'}});self.assertEqual(self.run_plan(p)['output']['result'],17)
    def test_unknown_operation_rejected_before_dispatch(self):
        p=self.plan();p['steps'][0]['operation']='arbitrary:python';r=self.run_plan(p);self.assert_stopped(r);self.assertEqual(r['attempts'],[]);self.assertEqual(r['tickets'],[])
    def test_incompatible_binding_rejected(self):
        p=self.plan();step=next(x for x in p['steps'] if x['operation']=='rows.summary/v1');step['bindings']['rows']={'input':'source'};r=self.run_plan(p);self.assert_stopped(r);self.assertIn('Type mismatch',r['stop_reason']);self.assertEqual(r['attempts'],[])
    def test_missing_binding_rejected(self):
        p=self.plan();p['steps'][-1]['bindings']={};r=self.run_plan(p);self.assert_stopped(r);self.assertEqual(r['tickets'],[])
    def test_input_schema_rejected(self):
        p=self.plan();p['inputs']['source']['value']=False;r=self.run_plan(p);self.assert_stopped(r);self.assertIn('expected string',r['stop_reason'])
    def test_unrelated_work_rejected(self):
        p=self.plan('expense.net/v1');normalize=p['steps'][0]['id'];p['steps'].append({'id':'unused','operation':'rows.count/v1','bindings':{'rows':{'step':normalize}}});r=self.run_plan(p);self.assert_stopped(r);self.assertIn('unrelated',r['stop_reason'])
    def test_disabled_registry_executor_blocks(self):
        p=self.plan();self.c.execute('UPDATE executors SET enabled=0 WHERE executor_id=?',(cap.EXECUTOR,));r=self.run_plan(p);self.assert_stopped(r);self.assertEqual(r['attempts'],[])
    def test_tampered_handler_ref_blocks(self):
        p=self.plan();self.c.execute("UPDATE operations SET handler_ref='local:unknown' WHERE operation_id='csv.normalize/v1'");r=self.run_plan(p);self.assert_stopped(r);self.assertIn('registry mismatch',r['stop_reason'])
    def test_bad_csv_stops_downstream(self):
        p=self.plan('expense.report/v1',{'source':{'type':'expense.csv/v1','value':'category,amount_cents\nFood,3.5\n'}});r=self.run_plan(p);self.assert_stopped(r);self.assertEqual(len(r['attempts']),1);self.assertEqual(r['failures'][0]['error_code'],'invalid_input');self.assertEqual(r['state_updates'],[])
    def test_unexpected_handler_exception_persists(self):
        p=self.plan();
        with patch.object(pes,'parse',side_effect=RuntimeError('synthetic fault')):r=self.run_plan(p)
        self.assert_stopped(r);self.assertEqual(r['failures'][0]['error_code'],'handler_exception');self.assertEqual(r['attempts'][0]['status'],'failed');self.assertEqual(nxt.Engine(self.c,'case').show(),r)
    def test_wrong_output_type_fails(self):
        p=self.plan('expense.net/v1');
        with patch.object(pes,'parse',return_value=[['Food','bad']]):r=self.run_plan(p)
        self.assert_stopped(r);self.assertEqual(r['failures'][0]['error_code'],'contract_violation');self.assertEqual(r['state_updates'],[])
    def test_proof_rejection(self):
        p=self.plan();
        with patch.object(pes,'verify_parse',return_value=False):r=self.run_plan(p)
        self.assert_stopped(r);self.assertEqual(r['proof'][0]['result'],'fail');self.assertEqual(r['failures'][0]['error_code'],'proof_rejected');self.assertEqual(len(r['attempts']),1)
    def test_validator_exception(self):
        p=self.plan();
        with patch.object(pes,'verify_parse',side_effect=RuntimeError('synthetic validator fault')):r=self.run_plan(p)
        self.assert_stopped(r);self.assertEqual(r['failures'][0]['error_code'],'validator_exception');self.assertEqual(r['proof'][0]['result'],'fail')
    def test_orchestration_exception_keeps_history(self):
        p=self.plan();
        with patch.object(nxt.Engine,'execute_ticket',side_effect=RuntimeError('dispatch fault')):r=self.run_plan(p)
        self.assert_stopped(r);self.assertEqual(r['failures'][0]['error_code'],'orchestration_exception');self.assertTrue(r['events']);self.assertTrue(all(t['current_state']=='cancelled' for t in r['tickets']))
    def test_replay_idempotency_and_input_conflict(self):
        p=self.plan();r=self.run_plan(p);before=self.c.execute('select count(*) from attempts').fetchone()[0];self.assertEqual(self.run_plan(p),r);self.assertEqual(self.c.execute('select count(*) from attempts').fetchone()[0],before);p['intent']='different';self.assertRaises(cap.ContractError,self.run_plan,p)
    def test_receipt_tamper_rejected(self):
        self.run_plan(self.plan());self.c.execute("UPDATE artifacts SET content_json='{}' WHERE artifact_id='case:receipt'");self.assertRaises(ValueError,nxt.Engine(self.c,'case').show)
    def test_receipt_and_integrity(self):
        r=self.run_plan(self.plan());self.assertTrue(r['proposal']);self.assertTrue(r['artifacts']);self.assertTrue(r['operations']);self.assertEqual(r['event_high_water'],r['events'][-1]['event_id']);self.assertEqual(self.c.execute('pragma integrity_check').fetchone()[0],'ok');self.assertEqual(self.c.execute('pragma foreign_key_check').fetchall(),[])
    def test_unreachable_goal(self):
        self.assertRaises(cap.ContractError,nxt.discover,self.c,'Wrong type',self.inputs,'text.count/v1')
    def test_migration_preserves_legacy_run(self):
        import build
        old=self.db.with_name('old.db');c=build.create(old);build.seed(c);c.close();c=pes.connect(old);legacy=pes.Run(c,'legacy').run(pes.INTENT,cap.FIXTURE);c.close();nxt.migrate(old);nxt.migrate(old);c=pes.connect(old)
        try:self.assertEqual(pes.Run(c,'legacy').show(),legacy);self.assertEqual(len(nxt.inventory(c)),11);self.assertEqual(c.execute('pragma foreign_key_check').fetchall(),[])
        finally:c.close()
    def test_code_index_never_imports_and_never_authorizes(self):
        import index_code
        root=self.db.parent/'repo';root.mkdir();(root/'sample.py').write_text('raise RuntimeError("must never execute")\ndef compute(value):\n    return abs(value)\n')
        (root/'bad.py').write_text('def broken(\n')
        r=index_code.scan(root);index_code.store(self.c,r)
        self.assertEqual(len(r['symbols']),1);self.assertEqual(r['symbols'][0]['qualified_name'],'compute');self.assertIn('abs',r['symbols'][0]['calls']);self.assertEqual(len(r['errors']),1)
        self.assertEqual(self.c.execute('select count(*) from code_symbols').fetchone()[0],1);self.assertEqual(len(nxt.inventory(self.c)),11)
if __name__=='__main__':unittest.main(verbosity=2)
