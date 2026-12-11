import unittest, tempfile, sqlite3, json
from pathlib import Path
from contextlib import closing
import pes,workspace,pes_next as nxt,capabilities as cap,prompt_control as pc,conditional_routing as branch,architecture_audit as arch,intelligence as intel

class AcceptanceGapTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.c=pes.connect(workspace.prepare(Path(t.name)/'work.db'));self.addCleanup(self.c.close)
    def plan(self):
        return nxt.discover(self.c,'Count the words',{'source':{'type':'text.raw/v1','value':'one two three'}},'text.count/v1')
    def run_fixture(self):
        return nxt.Engine(self.c,'fixture').orchestrate(self.plan())
    def test_prompt_contract_gate(self):
        r=self.run_fixture();ticket=r['tickets'][0]['ticket_id']
        obj=lambda fields:{'type':'object','properties':fields,'required':list(fields),'additionalProperties':False}
        s=obj({'value':{'type':'integer'}});o=obj({'route':{'type':'string'}})
        routes={'ok':pes.VERSION+':3.13','failure':pes.VERSION+':3.15'}
        for scope in ('macro','micro'):
            slot='SLOT:0.2' if scope=='macro' else 'SLOT:0.3'
            with self.assertRaises(cap.ContractError):pc.register(self.c,slot,scope,'Test',{},o,['R05'],routes)
            vid=pc.register(self.c,slot,scope,'Describe evidence; no execution',s,o,['R05'],routes)
            self.assertEqual(pc.definition(self.c,vid)['rules'],['R05'])
            def invoke(checks,callback,values={'value':3},t=ticket):
                return pc.invoke(self.c,vid,values,callback,checks=checks,run='fixture',ticket=t)
            callback=lambda _: {'route':'ok'}
            self.assertEqual(invoke({'R05':True},callback)['status'],'succeeded')
            def must_not_run(_):self.fail('Failed input or gate invoked proposer')
            self.assertEqual(invoke({'R05':False},must_not_run)['status'],'blocked')
            self.assertEqual(invoke({'R05':True},must_not_run,{})['status'],'blocked')
            result=invoke({'R05':True},lambda _: {'route':'unknown'})
            self.assertEqual(result['status'],'failed');self.assertEqual(result['next_component'],routes['failure'])
            with self.assertRaises(cap.ContractError):invoke({'R05':True},callback,t='unknown')
            with self.assertRaises(cap.ContractError):pc.definition(self.c,'unknown')
            self.assertEqual(self.c.execute('select count(*) from prompt_control_events where ticket_id=? and version_id=?',(ticket,vid)).fetchone()[0],4)
    def test_actual_intake_control(self):
        intel.create_session(self.c,'s','Count words')
        intel.attach(self.c,'s',{'source':{'type':'text.raw/v1','value':'one two'}})
        r=intel.assess(self.c,'s')
        self.assertTrue(r['requires_approval'])
        ev=self.c.execute("select * from prompt_control_events where session_id='s'").fetchone()
        self.assertEqual(ev['status'],'succeeded');self.assertEqual(ev['next_component'],pes.VERSION+':1.7')
        intel.approve(self.c,r['review_id'],r['plan_sha256'])
        self.assertEqual(intel.execute(self.c,r['review_id'])['output'],{'result':2})
    def test_exclusive_routes(self):
        intent='Select approved report'
        inputs={'source':{'type':'text.raw/v1','value':'one two two'}}
        p=nxt.discover(self.c,intent,inputs,'text.count/v1')
        q=nxt.discover(self.c,intent,inputs,'text.frequency/v1')
        for choice,expected in ((True,3),(False,{'one':1,'two':2})):
            spec={'intent':intent,'condition':choice,'true_plan':p,'false_plan':q}
            rev=branch.review(self.c,spec)
            with self.assertRaises(cap.ContractError):branch.execute(self.c,str(choice),spec,'wrong','test')
            result=branch.execute(self.c,str(choice),spec,rev['sha256'],'test')
            self.assertEqual(result['output']['result'],expected)
            self.assertEqual(result['conditional_routing']['selected'],'true_plan' if choice else 'false_plan')
            self.assertEqual({t['operation_id'] for t in result['tickets']},{s['operation'] for s in spec[result['conditional_routing']['selected']]['steps']})
            self.assertEqual(self.c.execute("select count(*) from process_nodes where kind='exclusive_gateway' and process_id=?",(str(choice)+':process',)).fetchone()[0],1)
            self.assertEqual(branch.execute(self.c,str(choice),spec,rev['sha256'],'test'),result)
    def test_database_relationships(self):
        r=self.run_fixture();ticket=r['tickets'][0]['ticket_id']
        statements=[
            ("INSERT INTO component_links(from_id,to_id,relation) VALUES('unknown','unknown','bad')",()),
            ("INSERT INTO prompt_index(slot_id,component_id,role,mechanism,required_inputs,expected_outputs,stop_conditions,next_step) VALUES('bad','unknown','bad','ai','x','y','z','n')",()),
            ("INSERT INTO objects(object_id,object_type,label) VALUES(?,'ticket','duplicate')",(ticket,)),
            ("INSERT INTO object_links(from_id,to_id,relation) VALUES(?,'unknown','bad')",(ticket,)),
            ("INSERT INTO events(run_id,object_id,event_type,actor_ref,data_json) VALUES('fixture','unknown','bad','test','{}')",()),
            ("INSERT INTO state_updates(update_id,event_id,target_id,field_name,after_json) VALUES('bad',-1,?,'bad','{}')",(ticket,)),
            ("UPDATE tickets SET current_state='executing' WHERE ticket_id=?",(ticket,)),
        ]
        for sql,args in statements:
            with self.subTest(sql=sql),self.assertRaises(sqlite3.IntegrityError):self.c.execute(sql,args)
        self.assertTrue(self.c.execute('select count(*) from component_links').fetchone()[0])
        self.assertFalse(self.c.execute('pragma foreign_key_check').fetchall())
    def test_structured_intent(self):
        import structured_intake as si
        a={'goal':'text.count/v1','target':'document A','parameters':{'source':'one two'},'constraints':[{'parameter':'source','equals':'one two'}],'sources':{'source':{'type':'text.raw/v1','value':'one two'}}}
        b={'goal':'text.frequency/v1','target':'document B','parameters':{'source':'a a'},'constraints':[{'parameter':'source','equals':'b'}],'sources':{'source':{'type':'text.raw/v1','value':'a a'}}}
        rows=si.prepare(self.c,'batch','Count A; analyze B',[a,b])
        self.assertEqual([r['status'] for r in rows],['ready','blocked'])
        self.assertEqual(rows[0]['fields'],a);self.assertTrue(any(g['reason']=='conflict' for g in rows[1]['gaps']))
        with self.assertRaises(cap.ContractError):intel.assess(self.c,rows[1]['session'])
        r=intel.assess(self.c,rows[0]['session'],lambda m:intel.select_sources(m,a['goal'],['source']))
        intel.approve(self.c,r['review_id'],r['plan_sha256']);self.assertEqual(intel.execute(self.c,r['review_id'])['output'],{'result':2})
    def test_output_state_and_inventory(self):
        import lifecycle_audit as audit
        r=self.run_fixture()
        self.assertEqual({x['kind'] for x in r['list']},{'group','resource','action','output'})
        self.assertGreaterEqual(max(x['depth'] for x in r['tree']),2)
        self.assertTrue(any(x['resource_type']=='planned_output' and x['availability']=='available' for x in r['resources']))
        self.assertTrue(any(x['predicate']=='accepted_output' and x['epistemic_status']=='verified' and x['value']==3 for x in r['knowledge']))
        self.assertTrue(any(x['relation']=='produces' for x in r['graph']))
        self.assertTrue(audit.check(self.c,'fixture'))
        self.c.execute("DELETE FROM state_updates WHERE field_name='accepted_output' AND target_id IN (SELECT ticket_id FROM tickets WHERE run_id='fixture')")
        with self.assertRaises(cap.ContractError):audit.check(self.c,'fixture')
    def test_dependency_cycle_and_missing_inventory(self):
        p=self.plan();p['steps'][0]['bindings']={'text':{'step':p['steps'][-1]['id']}}
        with self.assertRaises(cap.ContractError):nxt.check_plan(self.c,p)
        p=self.plan();p['steps'][0]['bindings']={}
        with self.assertRaises(cap.ContractError):nxt.check_plan(self.c,p)
        r=self.run_fixture();root=next(x['work_id'] for x in r['tree'] if x['depth']==0);child=next(x['work_id'] for x in r['tree'] if x['depth']==1)
        with self.assertRaises(sqlite3.IntegrityError):self.c.execute('UPDATE work_items SET parent_work_id=? WHERE work_id=?',(child,root))
    def test_source_revision(self):
        import sqlite_discovery as d,repository_bridge as repo,ingestion_runtime as ir,state_feedback as sf
        source=Path(self.c.execute('pragma database_list').fetchone()[2]).with_name('src.db')
        with closing(sqlite3.connect(source)) as c:c.execute('CREATE TABLE t(id INTEGER)');c.commit()
        d.install(self.c);ir.install(self.c)
        def run(n):
            ref=d.grant(self.c,'src',source,'tester')
            return nxt.Engine(self.c,n).orchestrate(nxt.discover(self.c,'Inspect schema',{'source':ref},d.OUT))
        first=run('one')
        with closing(sqlite3.connect(source)) as c:c.execute('ALTER TABLE t ADD COLUMN name TEXT');c.commit()
        second=run('two')
        rows=self.c.execute("select * from facts where predicate='observed_source_revision' order by rowid").fetchall()
        self.assertEqual(len(rows),2);self.assertEqual(rows[1]['supersedes_id'],rows[0]['fact_id'])
        self.assertTrue(any(x['relation']=='supersedes' for x in second['graph']))
        with self.assertRaises(cap.ContractError):sf.outputs(nxt.Engine(self.c,'two'),'unknown',42)
    def test_missing_index_detected(self):
        self.c.execute("DELETE FROM prompt_index WHERE slot_id='SLOT:0.14'")
        self.assertEqual(arch.audit(self.c)['index_status'],'fail')
        self.c.execute("DELETE FROM component_links WHERE relation='nominal_pipeline' AND from_id=?",(pes.VERSION+':1.1',))
        self.assertTrue(any(x['issue']=='Missing component connection' for x in arch.audit(self.c)['index_gaps']))

    def test_context_and_assertions(self):
        r=self.run_fixture()
        self.assertTrue(r['context'] and r['prerequisites'])
        self.assertTrue(any(x['kind']=='has' and x['source_message_id'] for x in r['requirements']))
        self.assertTrue(any(x['predicate']=='supplied_value' and x['epistemic_status']=='asserted' for x in r['knowledge']))
        self.assertTrue(any(x['predicate']=='sha256' and x['epistemic_status']=='verified' for x in r['knowledge']))
        self.assertTrue(any(x['relation']=='uses' for x in r['graph']))
        self.assertTrue(r['state_updates'] and r['transitions'])
        p=self.plan();p['steps'][0]['bindings']={'text':{'input':'missing'}}
        bad=nxt.Engine(self.c,'unresolved').orchestrate(p)
        self.assertEqual(bad['run']['status'],'failed')
        self.assertIn('Unknown binding',bad['stop_reason'])
        self.assertFalse(bad['tickets'])
        self.assertEqual(bad['validation'][0]['result'],'fail')
    def test_proof_contract_required(self):
        p=self.plan()
        bad=dict(p,steps=[dict(p['steps'][0])]);del bad['steps'][0]['operation']
        self.assertEqual(nxt.Engine(self.c,'missing-op').orchestrate(bad)['run']['status'],'failed')
        r=self.run_fixture()
        self.assertTrue(r['proof_requirements'])
        class MissingProof(nxt.Engine):
            def materialize(self,p,checked):
                super().materialize(p,checked)
                self.c.execute("DELETE FROM proof_requirements WHERE ticket_id IN (SELECT ticket_id FROM tickets WHERE run_id=?)",(self.run_id,))
        bad=MissingProof(self.c,'no-proof').orchestrate(p)
        self.assertEqual(bad['run']['status'],'failed')
        self.assertIsNone(bad['output'])
        self.assertFalse(bad['attempts'])

    def test_corrupt_reference_detected(self):
        import control
        self.c.execute('PRAGMA foreign_keys=OFF')
        self.c.execute("INSERT INTO component_links(from_id,to_id,relation) VALUES('missing','missing','broken')")
        self.c.execute('PRAGMA foreign_keys=ON')
        violations=self.c.execute('PRAGMA foreign_key_check').fetchall()
        self.assertTrue(any(x[0]=='component_links' for x in violations))
    def test_type_compatible_dependency_cycle(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        p=self.plan()
        p['steps']=[{'id':'a','operation':'fixture','bindings':{'text':{'step':'b'}}},{'id':'b','operation':'fixture','bindings':{'text':{'step':'a'}}}]
        p['outputs']={'result':{'step':'a'}}
        with patch.object(nxt.con,'resolve',return_value=SimpleNamespace(ports={'text':'text.raw/v1'},output='text.raw/v1')):
            with self.assertRaisesRegex(cap.ContractError,'Dependency cycle'):nxt.check_plan(self.c,p)
