import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import pes

HERE = Path(__file__).resolve().parent

class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name)/"work.db"
        self.cli("init", code=0)

    def cli(self,*args,code):
        result = subprocess.run([sys.executable,str(HERE/"pes.py"),"--db",str(self.db),*args],
                                capture_output=True,text=True,cwd=HERE)
        self.assertEqual(result.returncode,code,result.stderr)
        return result

    def run_case(self, *extra, run_id="case", intent=pes.INTENT, code=0):
        return self.cli("run","--id",run_id,"--intent",intent,*extra,code=code)

    def test_verified_end_to_end(self):
        r = json.loads(self.run_case("--csv","demo.csv").stdout)
        self.assertEqual(r["run"]["status"],"completed")
        self.assertEqual(r["output"],{"amount_cents_by_category":{"Food":2000,"Tools":2000},"row_count":4,"total_cents":4000})
        self.assertEqual(len(r["routing"]),3)
        self.assertEqual(len(r["tree"]),3)
        self.assertEqual([x["result"] for x in r["proof"]],["pass","pass"])
        self.assertEqual(len(r["state_updates"]),2)
        release = next(t["event_id"] for t in r["transitions"] if t["object_ref"]=="case:t2" and t["to_state"]=="ready")
        accepted = next(s["event_id"] for s in r["state_updates"] if s["target_id"]=="case:t1")
        self.assertLess(accepted,release)
        self.assertEqual(json.loads(self.cli("show","--id","case",code=0).stdout),r)
        with sqlite3.connect(self.db) as c:
            self.assertEqual(c.execute("pragma integrity_check").fetchone()[0],"ok")
            self.assertEqual(c.execute("pragma foreign_key_check").fetchall(),[])
            self.assertEqual(c.execute("select count(*) from exports").fetchone()[0],1)

    def test_missing_resource_stops_at_intake(self):
        r = json.loads(self.run_case(code=2).stdout)
        self.assertEqual(r["intent"][0]["status"],"clarification")
        self.assertEqual(r["tickets"],[])
        self.assertIsNone(r["output"])
        self.assertEqual(r["validation"][0]["result"],"fail")

    def test_unsupported_intent_does_not_execute(self):
        r = json.loads(self.run_case("--csv","demo.csv",intent="Delete all my files",code=2).stdout)
        self.assertEqual(r["intent"][0]["status"],"rejected")
        self.assertEqual(r["attempts"],[])

    def test_invalid_csv_records_failure_and_never_runs_successor(self):
        source = Path(self.tmp.name)/"bad.csv"
        source.write_text("category,amount_cents\nFood,3.5\n")
        r = json.loads(self.run_case("--csv",str(source),code=2).stdout)
        self.assertEqual(r["run"]["status"],"failed")
        self.assertEqual(r["failures"][0]["error_code"],"invalid_input")
        self.assertEqual([t["current_state"] for t in r["tickets"]],["failed","cancelled"])
        self.assertEqual(len(r["attempts"]),1)
        self.assertEqual(r["state_updates"],[])

    def test_proof_rejection_does_not_unlock_or_publish(self):
        c = pes.connect(self.db)
        self.addCleanup(c.close)
        faulty = list(pes.OPERATIONS)
        item = list(faulty[0])
        item[2] = lambda _: [["Food",99999]]
        faulty[0] = tuple(item)
        with patch.object(pes,"OPERATIONS",faulty):
            r = pes.Run(c,"fault").run(pes.INTENT,pes.read_data(HERE/"demo.csv"))
        self.assertEqual(r["proof"][0]["result"],"fail")
        self.assertEqual(r["failures"][0]["error_code"],"proof_rejected")
        self.assertEqual(r["tickets"][1]["current_state"],"cancelled")
        self.assertIsNone(r["output"])
        self.assertEqual(r["state_updates"],[])

    def test_same_run_replays_without_more_attempts(self):
        before = self.run_case("--csv","demo.csv").stdout
        after = self.run_case("--csv","demo.csv").stdout
        self.assertEqual(before,after)
        with sqlite3.connect(self.db) as c:
            self.assertEqual(c.execute("select count(*) from attempts").fetchone()[0],2)

    def test_same_run_cannot_be_reused_for_different_request(self):
        self.run_case("--csv","demo.csv")
        self.assertIn("different inputs",self.run_case("--csv","demo.csv",intent="different",code=1).stderr)

    def test_init_refuses_to_replace_database(self):
        initial = self.db.read_bytes()
        self.cli("init",code=1)
        self.assertEqual(initial,self.db.read_bytes())

    def test_corrupt_receipt_is_not_returned(self):
        self.run_case("--csv","demo.csv")
        with sqlite3.connect(self.db) as c:
            c.execute("UPDATE artifacts SET content_json='{}' WHERE artifact_id='case:receipt'")
        self.assertIn("integrity check",self.cli("show","--id","case",code=1).stderr)

if __name__=="__main__":
    unittest.main(verbosity=2)
