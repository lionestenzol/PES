import unittest,tempfile,sqlite3
from pathlib import Path
from contextlib import closing
import pes,control,pes_next as nxt,sqlite_discovery as d,ingestion as ing,connectivity as con
from capabilities import ContractError

class IngestionTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name);self.src=self.root/'external.db';self.db=self.root/'pes.db'
        with closing(sqlite3.connect(self.src)) as c:
            c.executescript('CREATE TABLE parent(id INTEGER PRIMARY KEY); CREATE TABLE child(pk INTEGER PRIMARY KEY,p INTEGER REFERENCES PARENT(id)); INSERT INTO parent VALUES(7);');c.commit()
        pes.initialize(self.db);control.install(self.db)
        self.c=pes.connect(self.db);self.addCleanup(self.c.close)
        d.install(self.c);ing.install(self.c)
        self.ref=d.grant(self.c,'external',self.src,'test')
    def discover(self,run='first',ref=None):
        plan=nxt.discover(self.c,'Discover schema',{'source':ref or self.ref},d.OUT)
        r=nxt.Engine(self.c,run).orchestrate(plan)
        self.assertEqual(r['run']['status'],'completed')
        return r
    def test_ingest_graph_and_provenance(self):
        self.discover();before=self.src.read_bytes();sid=ing.ingest(self.c,'first')
        self.assertEqual(self.src.read_bytes(),before)
        self.assertEqual(self.c.execute("select count(*) from facts where predicate='sqlite.table'").fetchone()[0],2)
        self.assertEqual(self.c.execute("select count(*) from facts where predicate='sqlite.column'").fetchone()[0],3)
        self.assertEqual(self.c.execute("select count(*) from v_knowledge_graph where relation='declares_foreign_key_to'").fetchone()[0],1)
        self.assertEqual(self.c.execute('select authorization from resources where resource_id=?',(sid,)).fetchone()[0],'unknown')
        self.assertEqual(ing.history(self.c,'external')[0]['run_id'],'first')
    def test_duplicate_and_restart(self):
        self.discover();sid=ing.ingest(self.c,'first');self.discover('second')
        self.assertEqual(ing.ingest(self.c,'second'),sid)
        with closing(pes.connect(self.db)) as c:self.assertEqual(len(ing.history(c,'external')),1)
    def test_changed_source_requires_approval(self):
        self.discover();sid=ing.ingest(self.c,'first')
        with closing(sqlite3.connect(self.src)) as c:c.execute('ALTER TABLE child ADD COLUMN note TEXT');c.commit()
        with self.assertRaises(ContractError):ing.ingest(self.c,'first')
        ref=d.grant(self.c,'external',self.src,'test');self.discover('second',ref)
        self.assertNotEqual(ing.ingest(self.c,'second'),sid)
        self.assertEqual(len(ing.history(self.c,'external')),2)
    def test_revoked(self):
        self.discover();con.revoke(self.c,self.ref['value'],'test')
        with self.assertRaises(ContractError):ing.ingest(self.c,'first')
        self.assertEqual(ing.history(self.c,'external'),[])
    def test_failed_run(self):
        p=nxt.discover(self.c,'Discover schema',{'source':self.ref},d.OUT)
        with closing(sqlite3.connect(self.src)) as c:c.execute('CREATE TABLE changed(x)');c.commit()
        self.assertEqual(nxt.Engine(self.c,'bad').orchestrate(p)['run']['status'],'failed')
        with self.assertRaises(ContractError):ing.ingest(self.c,'bad')
        self.assertEqual(ing.history(self.c,'external'),[])
    def test_receipt_tamper(self):
        self.discover();self.c.execute("UPDATE artifacts SET content_json='{}' WHERE artifact_id='first:receipt'")
        with self.assertRaises(ValueError):ing.ingest(self.c,'first')
        self.assertEqual(ing.history(self.c,'external'),[])
    def test_integrity_and_immutable_ledger(self):
        self.discover();ing.ingest(self.c,'first')
        self.assertEqual(self.c.execute('pragma integrity_check').fetchone()[0],'ok')
        self.assertFalse(self.c.execute('pragma foreign_key_check').fetchall())
        with self.assertRaises(sqlite3.IntegrityError):self.c.execute('DELETE FROM ingestion_snapshots')
        ing.install(self.c);self.assertEqual(len(ing.history(self.c,'external')),1)
if __name__=='__main__':unittest.main()
