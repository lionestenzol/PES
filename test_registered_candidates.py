import unittest,sqlite3
from contextlib import closing
import test_capability_verification as fixtures
import registered_candidates as reg, capability_verification as v, pes_next as nxt, pes, connectivity as con
from capabilities import ContractError
class RegistrationTests(fixtures.VerificationTests):
    def registered(self):
        r=v.verify(self.c,self.rows[0]['candidate_id'],self.spec)
        return reg.register(self.c,r['verification_id'],'test operator')
    def plan_registered(self,op,x):
        return nxt.discover(self.c,'Double the integer',{'x':{'type':op.ports['x'],'value':x}},op.output)
    def test_end_to_end(self):
        op=self.registered();p=self.plan_registered(op,21)
        self.assertEqual(p['steps'][0]['operation'],op.id)
        self.c.close()
        with closing(pes.connect(self.db)) as c:
            r=nxt.Engine(c,'execute').orchestrate(p)
            self.assertEqual(r['run']['status'],'completed');self.assertEqual(r['output'],{'result':42})
            self.assertEqual(r['proof'][0]['result'],'pass')
            self.assertEqual(nxt.Engine(c,'execute').show(),r)
            self.assertEqual(nxt.Engine(c,'execute').orchestrate(p),r)
            self.assertEqual(c.execute('pragma integrity_check').fetchone()[0],'ok')
            self.assertFalse(c.execute('pragma foreign_key_check').fetchall())
    def test_failed_verification_not_registered(self):
        r=v.verify(self.c,self.rows[1]['candidate_id'],self.spec)
        with self.assertRaises(ContractError):reg.register(self.c,r['verification_id'],'test')
    def test_approval(self):
        r=v.verify(self.c,self.rows[0]['candidate_id'],self.spec)
        with self.assertRaises(ContractError):reg.register(self.c,r['verification_id'],'')
    def test_revocation(self):
        op=self.registered();p=self.plan_registered(op,21)
        con.revoke(self.c,self.repo_ref['value'],'test')
        r=nxt.Engine(self.c,'revoked').orchestrate(p)
        self.assertNotEqual(r['run']['status'],'completed');self.assertFalse(r['attempts'])
    def test_execution_failure(self):
        op=self.registered();r=nxt.Engine(self.c,'bad').orchestrate(self.plan_registered(op,10**10))
        self.assertEqual(r['run']['status'],'failed');self.assertTrue(r['failures']);self.assertIsNone(r['output'])
    def test_recovery(self):
        import resilience as recovery
        op=self.registered();bad=nxt.Engine(self.c,'bad').orchestrate(self.plan_registered(op,10**10))
        p=recovery.propose(self.c,'bad',21)
        with self.assertRaises(ContractError):recovery.execute(self.c,p['case_id'])
        recovery.approve(self.c,p['case_id'],p['review_sha256'],'test operator')
        r=recovery.execute(self.c,p['case_id'])
        self.assertEqual(r['output'],{'result':42})
        self.assertEqual(r['run']['parent_run_id'],'bad')
        self.assertEqual(nxt.Engine(self.c,'bad').show(),bad)
        self.assertEqual(self.c.execute("SELECT status FROM failures WHERE run_id='bad'").fetchone()[0],'resolved')
    def test_registry_tamper(self):
        op=self.registered();self.c.execute("UPDATE capability_contracts SET implementation_sha256=? WHERE operation_id=?",('0'*64,op.id))
        with self.assertRaises(ContractError):reg.resolve(self.c,op.id)
for cls in fixtures.VerificationTests.__mro__:
    for name in cls.__dict__:
        if name.startswith('test_') and name not in RegistrationTests.__dict__:setattr(RegistrationTests,name,None)
