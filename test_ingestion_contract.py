import unittest,json
from unittest.mock import patch
import test_ingestion as fixtures
import ingestion_runtime as ir, ingestion as ing, ingestion_contract as contracts
import connectivity as con, pes_next as nxt
class ContractTests(fixtures.IngestionTests):
    def setUp(self):
        super().setUp()
        self.text=self.root/'sample.txt';self.text.write_bytes('alpha\né\n'.encode())
        self.textref=con.grant(self.c,'file','text',str(self.text),'test')
    def run_text(self,rid):
        p=nxt.discover(self.c,'Read text',{'source':self.textref},'text.count/v1')
        return nxt.Engine(self.c,rid).orchestrate(p)
    def test_text_metadata_opt_in(self):
        ir.install(self.c)
        self.assertEqual(self.run_text('no-text')['ingestion'],[])
        ir.install(self.c,text_metadata=True)
        r=self.run_text('text');self.assertEqual(r['run']['status'],'completed')
        self.assertEqual(r['output']['result'],2)
        self.assertEqual(r['ingestion'][0]['resource_type'],'text_file_snapshot')
        fact=self.c.execute("SELECT value_json FROM facts WHERE predicate='text.metadata'").fetchone()
        meta=json.loads(fact[0]);self.assertEqual(meta['byte_count'],9);self.assertEqual(meta['character_count'],8);self.assertEqual(meta['line_count'],2)
        self.assertNotIn('alpha',fact[0])
        self.assertEqual(self.run_text('text-again')['ingestion'][0]['snapshot_id'],r['ingestion'][0]['snapshot_id'])
        self.assertEqual(len(ing.history(self.c,'text')),1)
    def test_text_contract_mismatch(self):
        ir.install(self.c,text_metadata=True)
        self.c.execute("UPDATE ingestion_contracts SET kind='wrong' WHERE operation_id='connector.file.read/v1'")
        r=self.run_text('bad');self.assertEqual(r['run']['status'],'failed');self.assertFalse(r['ingestion'])
    def test_text_failed_proof(self):
        ir.install(self.c,text_metadata=True)
        with patch.object(con,'verify',return_value=False):r=self.run_text('bad-proof')
        self.assertEqual(r['run']['status'],'failed');self.assertFalse(r['ingestion'])
    def test_text_changed_after_proof(self):
        ir.install(self.c,text_metadata=True)
        original=con.verify
        def changed(*a):
            result=original(*a);self.text.write_text('changed');return result
        with patch.object(con,'verify',side_effect=changed):r=self.run_text('changed')
        self.assertEqual(r['run']['status'],'failed');self.assertFalse(r['ingestion'])
    def test_both_types(self):
        ir.install(self.c,text_metadata=True)
        self.assertEqual(self.discover()['ingestion'][0]['resource_type'],'sqlite_schema_snapshot')
        self.assertEqual(self.run_text('text')['ingestion'][0]['resource_type'],'text_file_snapshot')
        self.assertFalse(self.c.execute('pragma foreign_key_check').fetchall())
for name in fixtures.IngestionTests.__dict__:
    if name.startswith('test_'):setattr(ContractTests,name,None)
