import unittest
from unittest.mock import patch
import test_ingestion as fixtures
import ingestion_runtime as ir, ingestion as ing, pes, pes_next as nxt, sqlite_discovery as d
class AutomaticTests(fixtures.IngestionTests):
    def setUp(self):
        super().setUp();ir.install(self.c)
    def test_automatic_receipt(self):
        r=self.discover();a=r['ingestion'][0]
        self.assertEqual(len(ing.history(self.c,'external')),1)
        self.assertEqual(ing.history(self.c,'external')[0]['receipt_sha256'],pes.digest(pes.json_text(r)))
        self.assertTrue(any(x['field_name']=='schema_snapshot' for x in r['state_updates']))
        self.assertEqual(nxt.Engine(self.c,'first').show(),r)
        self.assertEqual(self.discover('again')['ingestion'][0]['snapshot_id'],a['snapshot_id'])
        self.assertEqual(len(ing.history(self.c,'external')),1)
    def test_projection_failure_rolls_back(self):
        def fail(*args):
            original(*args);raise ValueError('projection failed')
        original=ing.project
        p=nxt.discover(self.c,'Discover schema',{'source':self.ref},d.OUT)
        with patch.object(ing,'project',side_effect=fail):
            r=nxt.Engine(self.c,'failure').orchestrate(p)
        self.assertEqual(r['run']['status'],'failed')
        self.assertFalse(r['ingestion'])
        self.assertEqual(self.c.execute("SELECT count(*) FROM facts WHERE predicate LIKE 'sqlite.%'").fetchone()[0],0)
        self.assertFalse(ing.history(self.c,'external'))
    def test_failed_proof_no_projection(self):
        p=nxt.discover(self.c,'Discover schema',{'source':self.ref},d.OUT)
        with patch.object(d,'verify',return_value=False):
            r=nxt.Engine(self.c,'proof-failure').orchestrate(p)
        self.assertEqual(r['run']['status'],'failed')
        self.assertFalse(r['ingestion'])
        self.assertFalse(ing.history(self.c,'external'))
# Inherited tests cover manual semantics and are not valid for auto mode after revocation.
for name in list(fixtures.IngestionTests.__dict__):
    if name.startswith('test_'):setattr(AutomaticTests,name,None)
# unittest ignores non-callable methods.
