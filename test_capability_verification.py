import unittest, zipfile, sqlite3
import test_capability_mapping as fixtures
import capability_mapping as mapping, capability_verification as v, repository_bridge as repo, pes_next as nxt, connectivity as con
from capabilities import ContractError
class VerificationTests(fixtures.MappingTests):
    def setUp(self):
        super().setUp()
        with zipfile.ZipFile(self.archive,'w') as z:
            z.writestr('app.py','raise RuntimeError("never execute")\ndef double(x: int) -> int: return x*2\ndef unsafe(x: int) -> int: return abs(x)\n')
        self.repo_ref=repo.grant(self.c,'repo',self.archive,'test')
        self.run_source();self.rows=mapping.map_run(self.c,'map')
        self.spec={'inputs':{'x':{'type':'integer'}},'output':{'type':'integer'},'cases':[{'inputs':{'x':2},'expected':4},{'inputs':{'x':-3},'expected':-6}],'approved_by':'test','permission':'verification_only'}
    def test_pass(self):
        before=self.c.execute('select count(*) from operations').fetchone()[0]
        r=v.verify(self.c,self.rows[0]['candidate_id'],self.spec)
        self.assertEqual(r['status'],'passed');self.assertEqual(r,v.verify(self.c,self.rows[0]['candidate_id'],self.spec))
        self.assertFalse(r['evidence']['execution_authorized']);self.assertEqual(before,self.c.execute('select count(*) from operations').fetchone()[0])
        with self.assertRaises(sqlite3.IntegrityError):self.c.execute('delete from candidate_verifications')
    def test_wrong_expected(self):
        self.spec['cases'][0]['expected']=99
        self.assertEqual(v.verify(self.c,self.rows[0]['candidate_id'],self.spec)['status'],'failed')
    def test_call_rejected(self):
        self.assertEqual(v.verify(self.c,self.rows[1]['candidate_id'],self.spec)['status'],'failed')
    def test_permission(self):
        self.spec['permission']='execute'
        with self.assertRaises(ContractError):v.verify(self.c,self.rows[0]['candidate_id'],self.spec)
    def test_revoked(self):
        con.revoke(self.c,self.repo_ref['value'],'test')
        with self.assertRaises(ContractError):v.verify(self.c,self.rows[0]['candidate_id'],self.spec)
for cls in fixtures.MappingTests.__mro__:
    for name in cls.__dict__:
        if name.startswith('test_') and name not in VerificationTests.__dict__:setattr(VerificationTests,name,None)
