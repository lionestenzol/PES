"""Load the compartment prompt specifications into the canonical prompt index.

Data migration 010. No DDL: prompt_index and prompt_versions already exist.
Specifications are imported from the PES-Gemini-Remixed MASTER_PROMPT_INDEX and
land as candidate slots with draft bodies. Nothing is marked approved and no
prompt control is registered, because an executable control additionally needs
an input/output contract, policy rules and a failure route that have not been
designed or tested here. Register those with prompt_control.register.
"""
import argparse, json, sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ROLE = 'compartment prompt specification'
VERSION = 'PES-V2-DRAFT-01'
MIGRATION = 10

# Gemini prompt id -> canonical component code it specifies.
MAPPING = {
    'P-01': '1.1',   # Conversational script
    'P-02': '1.3',   # Intent sorting and binning
    'P-03': '1.7',   # Validation gate
    'P-04': '2.4',   # Knowledge graph
    'P-05': '2.7',   # Dependency discovery
    'P-06': '3.1',   # List
    'P-07': '3.2',   # Tree
    'P-08': '3.6',   # BPMN
    'P-09': '3.7',   # Ticket generation
    'P-10': '3.11',  # Middle Box execution
    'P-11': '3.13',  # Proof
    'P-12': '3.14',  # Update
    'P-13': '3.15',  # Failure and troubleshooting
    'P-14': '3.16',  # JSON payload
}

SECTIONS = [
    ('WHAT IT NEEDS TO KNOW', 'whatNeedsToKnow'),
    ('WHAT IT NEEDS TO DO', 'whatNeedsToDo'),
    ('WHAT IT NEEDS TO PRODUCE', 'whatNeedsToProduce'),
    ('WHAT IT CONNECTS TO', 'whatConnectsTo'),
    ('WHAT CAN STOP IT', 'whatCanStopIt'),
    ('WHAT HAPPENS NEXT', 'whatHappensNext'),
    ('RULES', 'rules'),
    ('GATES', 'gates'),
    ('FAILURE PATHS', 'failurePaths'),
]


def body_text(e):
    out = ['PES V2 compartment prompt specification',
           f"Source: PES-Gemini-Remixed MASTER_PROMPT_INDEX {e['id']}"
           f" (category {e['category']}, stage {e['stage']})",
           f"Compartment: {e['component']}",
           f"Title: {e['title']}", '']
    for heading, key in SECTIONS:
        out.append(heading)
        out += [f'- {line}' for line in e[key]]
        out.append('')
    out += ['TEMPLATE SNIPPET', e['templateSnippet'] or '(none supplied)']
    return '\n'.join(out)


def specs(path=None):
    data = json.loads(Path(path or ROOT / 'prompt_specs.json').read_text(encoding='utf-8'))
    missing = set(MAPPING) ^ {e['id'] for e in data}
    if missing:
        raise SystemExit(f'Specification set does not match mapping: {sorted(missing)}')
    return data


def load(c, data):
    """Insert slots and draft bodies. Idempotent."""
    added_slots = added_versions = 0
    for e in data:
        code = MAPPING[e['id']]
        component = f"{VERSION}:{code}"
        slot = f"SLOT:{e['id']}"
        parent = f"SLOT:{code}"
        row = c.execute('SELECT mechanism FROM prompt_index WHERE slot_id=?', (parent,)).fetchone()
        if not row:
            raise SystemExit(f'Parent slot {parent} is absent; run the base build first')
        if not c.execute('SELECT 1 FROM components WHERE component_id=?', (component,)).fetchone():
            raise SystemExit(f'Component {component} is absent')
        mechanism = row[0]
        added_slots += c.execute(
            'INSERT OR IGNORE INTO prompt_index'
            '(slot_id,component_id,role,mechanism,required_inputs,expected_outputs,'
            ' stop_conditions,next_step,parent_slot_id,status)'
            " VALUES(?,?,?,?,?,?,?,?,?,'candidate')",
            (slot, component, ROLE, mechanism,
             ' | '.join(e['whatNeedsToKnow']), ' | '.join(e['whatNeedsToProduce']),
             ' | '.join(e['whatCanStopIt']), ' | '.join(e['whatHappensNext']), parent)).rowcount
        added_versions += c.execute(
            'INSERT OR IGNORE INTO prompt_versions'
            '(prompt_version_id,slot_id,version_no,body,input_schema_json,output_schema_json,status)'
            " VALUES(?,?,1,?,NULL,NULL,'draft')",
            (f"promptspec:{e['id']}", slot, body_text(e))).rowcount
        for table in ('prompt_index', 'prompt_versions'):
            c.execute('INSERT OR IGNORE INTO storage_map VALUES(?,?,?)',
                      (component, table, 'Compartment prompt specification'))
    c.execute('INSERT OR IGNORE INTO schema_migrations(version,description) VALUES(?,?)',
              (MIGRATION, 'Compartment prompt specifications imported as candidate slots'))
    return added_slots, added_versions


def install(path, data_file=None):
    data = specs(data_file)
    c = sqlite3.connect(str(path))
    try:
        c.execute('PRAGMA foreign_keys=ON')
        c.execute('BEGIN IMMEDIATE')
        result = load(c, data)
        c.commit()
    except BaseException:
        c.rollback()
        raise
    finally:
        c.close()
    return result


def report(path):
    c = sqlite3.connect(f'file:{path}?mode=ro', uri=True)
    total = c.execute('SELECT count(*) FROM prompt_index').fetchone()[0]
    spec = c.execute('SELECT count(*) FROM prompt_index WHERE role=?', (ROLE,)).fetchone()[0]
    drafts = c.execute("SELECT count(*) FROM prompt_versions WHERE status='draft'").fetchone()[0]
    approved = c.execute("SELECT count(*) FROM prompt_versions WHERE status='approved'").fetchone()[0]
    controls = c.execute('SELECT count(*) FROM prompt_controls').fetchone()[0]
    covered = c.execute('SELECT count(*) FROM v_component_coverage WHERE prompt_candidate_count>1').fetchone()[0]
    c.close()
    return {'prompt_index_rows': total, 'specification_slots': spec,
            'draft_versions': drafts, 'approved_versions': approved,
            'registered_controls': controls, 'components_with_specification': covered}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db', required=True)
    p.add_argument('--specs')
    p.add_argument('--report-only', action='store_true')
    a = p.parse_args()
    if not a.report_only:
        slots, versions = install(a.db, a.specs)
        print(json.dumps({'slots_added': slots, 'draft_versions_added': versions}))
    print(json.dumps(report(a.db), indent=2))
