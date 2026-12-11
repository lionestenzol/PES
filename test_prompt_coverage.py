"""Scoped tests for data migration 010, compartment prompt specifications."""
import json, sqlite3, subprocess, sys, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import prompt_coverage as pc


class PromptCoverage(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.db = Path(self.dir.name) / 'pes.db'
        cp = subprocess.run([sys.executable, str(HERE / 'pes_release.py'), '--db', str(self.db), 'init'],
                            cwd=HERE, capture_output=True, text=True)
        self.assertEqual(cp.returncode, 0, cp.stderr)
        self.addCleanup(self.dir.cleanup)

    def rows(self, sql, args=()):
        c = sqlite3.connect(f'file:{self.db}?mode=ro', uri=True)
        c.row_factory = sqlite3.Row
        try:
            return [dict(r) for r in c.execute(sql, args)]
        finally:
            c.close()

    def test_specs_match_mapping(self):
        data = pc.specs()
        self.assertEqual({e['id'] for e in data}, set(pc.MAPPING))
        for e in data:
            for key in ('whatNeedsToKnow', 'whatNeedsToProduce', 'whatCanStopIt', 'whatHappensNext'):
                self.assertTrue(e[key], f"{e['id']} {key} is empty")

    def test_load_is_idempotent(self):
        self.assertEqual(pc.install(self.db), (14, 14))
        self.assertEqual(pc.install(self.db), (0, 0))
        self.assertEqual(len(self.rows('SELECT 1 FROM prompt_index WHERE role=?', (pc.ROLE,))), 14)

    def test_slots_parent_into_existing_hierarchy(self):
        pc.install(self.db)
        for r in self.rows('SELECT slot_id,parent_slot_id,component_id,mechanism,status FROM prompt_index WHERE role=?',
                           (pc.ROLE,)):
            code = r['parent_slot_id'].split(':', 1)[1]
            self.assertEqual(r['component_id'], f'{pc.VERSION}:{code}')
            self.assertEqual(r['status'], 'candidate')
            parent = self.rows('SELECT mechanism FROM prompt_index WHERE slot_id=?', (r['parent_slot_id'],))
            self.assertEqual(len(parent), 1, f"missing parent for {r['slot_id']}")
            self.assertEqual(r['mechanism'], parent[0]['mechanism'])

    def test_coexists_with_initial_coverage(self):
        """The new role must not displace the original 69 coverage slots."""
        before = len(self.rows("SELECT 1 FROM prompt_index WHERE role='initial component coverage'"))
        pc.install(self.db)
        after = len(self.rows("SELECT 1 FROM prompt_index WHERE role='initial component coverage'"))
        self.assertEqual(before, after)
        self.assertEqual(before, 69)

    def test_nothing_is_approved_and_no_control_registered(self):
        pc.install(self.db)
        self.assertEqual(len(self.rows("SELECT 1 FROM prompt_versions WHERE prompt_version_id LIKE 'promptspec:%'"
                                       " AND status<>'draft'")), 0)
        for r in self.rows("SELECT input_schema_json,output_schema_json FROM prompt_versions"
                           " WHERE prompt_version_id LIKE 'promptspec:%'"):
            self.assertIsNone(r['input_schema_json'])
            self.assertIsNone(r['output_schema_json'])
        self.assertEqual(len(self.rows('SELECT 1 FROM prompt_controls')), 0)

    def test_bodies_carry_every_section(self):
        pc.install(self.db)
        bodies = self.rows("SELECT prompt_version_id,body FROM prompt_versions WHERE prompt_version_id LIKE 'promptspec:%'")
        self.assertEqual(len(bodies), 14)
        for r in bodies:
            for heading, _ in pc.SECTIONS:
                self.assertIn(heading, r['body'], f"{r['prompt_version_id']} missing {heading}")
            self.assertIn('TEMPLATE SNIPPET', r['body'])

    def test_migration_recorded(self):
        pc.install(self.db)
        self.assertEqual(self.rows('SELECT description FROM schema_migrations WHERE version=?',
                                   (pc.MIGRATION,))[0]['description'],
                         'Compartment prompt specifications imported as candidate slots')

    def test_database_stays_healthy(self):
        pc.install(self.db)
        c = sqlite3.connect(f'file:{self.db}?mode=ro', uri=True)
        try:
            self.assertEqual(c.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
            self.assertEqual(c.execute('PRAGMA foreign_key_check').fetchall(), [])
        finally:
            c.close()
        cp = subprocess.run([sys.executable, str(HERE / 'pes_release.py'), '--db', str(self.db), 'health'],
                            cwd=HERE, capture_output=True, text=True)
        self.assertEqual(cp.returncode, 0, cp.stderr)
        h = json.loads(cp.stdout)
        self.assertEqual(h['integrity'], 'ok')
        self.assertEqual(h['foreign_key_violations'], [])
        self.assertEqual(h['unmapped_storage'], [])
        self.assertEqual(h['architecture']['index_status'], 'pass')
        self.assertEqual(h['architecture']['index_gaps'], [])

    def test_absent_component_is_refused(self):
        """A mapping that names a missing component must stop, not insert partially."""
        original = dict(pc.MAPPING)
        pc.MAPPING['P-01'] = '9.9'
        try:
            with self.assertRaises(SystemExit):
                pc.install(self.db)
        finally:
            pc.MAPPING.clear()
            pc.MAPPING.update(original)
        self.assertEqual(len(self.rows('SELECT 1 FROM prompt_index WHERE role=?', (pc.ROLE,))), 0)


if __name__ == '__main__':
    unittest.main()
