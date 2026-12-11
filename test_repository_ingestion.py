import unittest,zipfile
from unittest.mock import patch
import test_ingestion as fixtures
import repository_bridge as repo, ingestion_runtime as ir, ingestion as ing, pes_next as nxt, connectivity as con
from capabilities import ContractError
class RepositoryTests(fixtures.IngestionTests):
    def setUp(self):
        super().setUp();repo.install(self.c);ir.install(self.c,repository=True)
        self.archive=self.root/'repo.zip'
        with zipfile.ZipFile(self.archive,'w') as z:
            z.writestr('app.py','raise RuntimeError("must not run")\nimport math\nclass C:\n def f(self): return math.sqrt(4)\n')
            z.writestr('empty.py','')
        self.repo_ref=repo.grant(self.c,'repo',self.archive,'test')
    def plan(self):return nxt.discover(self.c,'Map repository',{'source':self.repo_ref},repo.OUT)
    def test_graph_no_execution(self):
        before=self.c.execute('select count(*) from operations').fetchone()[0]
        r=nxt.Engine(self.c,'repo').orchestrate(self.plan());self.assertEqual(r['run']['status'],'completed')
        self.assertEqual(r['ingestion'][0]['resource_type'],'python_repository_snapshot')
        self.assertEqual(len(r['output']['result']),2)
        self.assertEqual(r['output']['result'][0]['functions'],['C.f'])
        self.assertEqual(r['output']['result'][0]['classes'],['C'])
        self.assertEqual(r['output']['result'][0]['imports'],['math'])
        self.assertEqual(r['output']['result'][0]['calls'],['math.sqrt'])
        self.assertEqual(self.c.execute("select count(*) from facts where predicate like 'python.%'").fetchone()[0],6)
        self.assertEqual(self.c.execute('select count(*) from operations').fetchone()[0],before)
        self.assertEqual(nxt.Engine(self.c,'again').orchestrate(self.plan())['ingestion'][0]['snapshot_id'],r['ingestion'][0]['snapshot_id'])
    def test_changed(self):
        p=self.plan();self.archive.write_bytes(b'changed')
        r=nxt.Engine(self.c,'changed').orchestrate(p);self.assertEqual(r['run']['status'],'failed');self.assertFalse(r['ingestion'])
    def test_repository_revoked(self):
        p=self.plan();con.revoke(self.c,self.repo_ref['value'],'test')
        r=nxt.Engine(self.c,'revoked').orchestrate(p);self.assertEqual(r['run']['status'],'failed');self.assertFalse(r['ingestion'])
    def test_unsafe_archive(self):
        bad=self.root/'bad.zip'
        with zipfile.ZipFile(bad,'w') as z:z.writestr('../bad.py','pass')
        with self.assertRaises(ContractError):repo.grant(self.c,'bad',bad,'test')
    def test_proof_failure(self):
        with patch.object(repo,'verify',return_value=False):r=nxt.Engine(self.c,'fail').orchestrate(self.plan())
        self.assertEqual(r['run']['status'],'failed');self.assertFalse(r['ingestion']);self.assertFalse(ing.history(self.c,'repo'))
for name in fixtures.IngestionTests.__dict__:
    if name.startswith('test_'):setattr(RepositoryTests,name,None)
