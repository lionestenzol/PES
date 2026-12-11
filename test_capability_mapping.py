import unittest,zipfile,sqlite3,json
import test_repository_ingestion as fixtures
import repository_bridge as repo, pes_next as nxt, capability_mapping as mapping, connectivity as con
from capabilities import ContractError
class MappingTests(fixtures.RepositoryTests):
    def setUp(self):
        super().setUp()
        with zipfile.ZipFile(self.archive,'w') as z:
            z.writestr('app.py','raise RuntimeError("never execute")\ndef f(x: int, /, y=2, *, z: str="a") -> int:\n return helper(x)\ndef helper(x): return x\n')
        self.repo_ref=repo.grant(self.c,'repo',self.archive,'test')
    def run_source(self):
        return nxt.Engine(self.c,'map').orchestrate(self.plan())
    def test_mapping(self):
        self.run_source();before=self.c.execute('select count(*) from operations').fetchone()[0]
        rows=mapping.map_run(self.c,'map');self.assertEqual(len(rows),2)
        d=json.loads(rows[0]['contract_json']);self.assertEqual(d['inputs'][0]['annotation'],'int');self.assertIsNone(d['inputs'][1]['annotation']);self.assertEqual(d['output_annotation'],'int')
        self.assertEqual(d['dependencies'],[{'expression':'helper','status':'unresolved'}]);self.assertFalse(d['execution_authorized'])
        self.assertEqual(rows,mapping.map_run(self.c,'map'));self.assertEqual(before,self.c.execute('select count(*) from operations').fetchone()[0])
        self.assertFalse(self.c.execute('pragma foreign_key_check').fetchall());self.assertEqual(self.c.execute('pragma integrity_check').fetchone()[0],'ok')
        with self.assertRaises(sqlite3.IntegrityError):self.c.execute('delete from capability_candidates')
    def test_changed_after_proof(self):
        self.run_source();self.archive.write_bytes(b'changed')
        with self.assertRaises(ContractError):mapping.map_run(self.c,'map')
    def test_revoked_after_proof(self):
        self.run_source();con.revoke(self.c,self.repo_ref['value'],'test')
        with self.assertRaises(ContractError):mapping.map_run(self.c,'map')
    def test_failed_run(self):
        self.archive.write_bytes(b'changed');self.run_source()
        with self.assertRaises(ContractError):mapping.map_run(self.c,'map')
for name in fixtures.RepositoryTests.__dict__:
    if name.startswith('test_') and name not in MappingTests.__dict__:setattr(MappingTests,name,None)
