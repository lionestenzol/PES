"""Complete approved ingestion and execution via public workspace endpoints."""
import unittest,zipfile,sqlite3,subprocess,sys
from pathlib import Path
from contextlib import closing
import test_workspace as fixtures
import pes
class ReleaseWorkflowTests(fixtures.WorkspaceTests):
    def approved_run(self,session,intent,source,goal):
        self.api('start',session=session,text=intent)
        self.api('attach',session=session,name='source',**source)
        r=self.api('assess',session=session,goal=goal,sources=['source'])
        self.assertTrue(r['requires_approval'],r)
        self.queue(r)
        return self.api('work')['receipt']
    def test_repository_full_interface(self):
        self.api('enable-ingestion')
        archive=Path(self.tmp.name)/'source.zip'
        with zipfile.ZipFile(archive,'w') as z:z.writestr('maths.py','def double(x: int) -> int: return x*2\n')
        grant=self.api('grant-snapshot',kind='repository',grant_id='repo',locator=str(archive),actor='test')
        r=self.approved_run('repo','Map approved repository',grant,'python.repository/v1')
        self.assertEqual(r['run']['status'],'completed')
        candidate=self.api('map-candidates',run=r['run']['run_id'])[0]
        spec={'inputs':{'x':{'type':'integer'}},'output':{'type':'integer'},'cases':[{'inputs':{'x':2},'expected':4},{'inputs':{'x':-3},'expected':-6}],'approved_by':'test','permission':'verification_only'}
        v=self.api('verify-candidate',candidate_id=candidate['candidate_id'],spec=spec)
        op=self.api('register-candidate',verification_id=v['verification_id'],actor='test')
        # New Python process: no in-memory types carried from registration.
        script="""import pes,intelligence as i,sys
c=pes.connect(sys.argv[1]);i.create_session(c,'restart','Double 21');i.attach(c,'restart',{'source':{'type':sys.argv[2],'value':21}});print(i.assess(c,'restart',lambda m:i.select_sources(m,sys.argv[3],['source'])))"""
        proc=subprocess.run([sys.executable,'-c',script,str(self.path),op['inputs']['x'],op['output']],capture_output=True,text=True)
        self.assertEqual(proc.returncode,0,proc.stderr);self.assertIn("'requires_approval': True",proc.stdout)
        r=self.approved_run('double','Double 21',{'type':op['inputs']['x'],'value':21},op['output'])
        self.assertEqual(r['output'],{'result':42});self.assertTrue(r['registered_capabilities'])
        bad=self.approved_run('bad','Double invalid number',{'type':op['inputs']['x'],'value':10**10},op['output'])
        self.assertEqual(bad['run']['status'],'failed')
        recovery=self.api('recover',run=bad['run']['run_id'],corrected=21)
        self.queue(recovery,'recovery');fixed=self.api('work')['receipt']
        self.assertEqual(fixed['output'],{'result':42})
        self.assertEqual(self.api('receipt',run=bad['run']['run_id']),bad)
        self.api('revoke',**grant['value'],reason='test')
        self.assertFalse(next(c for c in self.api('catalog') if c['operation']==op['operation'])['available'])
    def test_architecture_index(self):
        a=self.api('health')['architecture']
        self.assertEqual(len(a['components']),69);self.assertEqual(a['index_status'],'pass')
        with closing(pes.connect(self.path)) as c:
            self.assertRaises(sqlite3.IntegrityError,c.execute,"UPDATE prompt_index SET parent_slot_id='missing' WHERE slot_id='SLOT:1'")
            c.execute("UPDATE prompt_index SET parent_slot_id=NULL WHERE slot_id='SLOT:1'")
        self.assertEqual(self.api('health')['architecture']['index_status'],'fail')
    def test_cli_clean_install(self):
        db=Path(self.tmp.name)/'cli.db'
        for cmd in ('init','health','catalog'):
            p=subprocess.run([sys.executable,'pes_release.py','--db',str(db),cmd],capture_output=True,text=True)
            self.assertEqual(p.returncode,0,p.stderr)
            import json
            result=json.loads(p.stdout)
            if cmd=='health':self.assertEqual(result['integrity'],'ok');self.assertFalse(result['foreign_key_violations'])
            if cmd=='catalog':self.assertTrue(any(x['available'] for x in result))
    def test_sqlite_full_interface(self):
        self.api('enable-ingestion')
        src=Path(self.tmp.name)/'source.db'
        with closing(sqlite3.connect(src)) as c:c.execute('CREATE TABLE data(id INTEGER PRIMARY KEY)');c.commit()
        grant=self.api('grant-snapshot',kind='sqlite',grant_id='schema',locator=str(src),actor='test')
        r=self.approved_run('schema','Inspect schema',grant,'sqlite.schema/v1')
        self.assertEqual(r['run']['status'],'completed')
        self.assertEqual(r['ingestion'][0]['resource_type'],'sqlite_schema_snapshot')
for k in fixtures.WorkspaceTests.__dict__:
    if k.startswith('test_') and k not in ReleaseWorkflowTests.__dict__:setattr(ReleaseWorkflowTests,k,None)
