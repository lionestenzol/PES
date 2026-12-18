"""Audit the canonical component and prompt index. No prompt generation."""
from . import pes; from . import build
def install(c):
    c.execute('BEGIN IMMEDIATE')
    try:
        # Relate initial coverage slots according to canonical component hierarchy.
        c.execute("""UPDATE prompt_index AS child SET parent_slot_id=(
          SELECT p.slot_id FROM components x JOIN prompt_index p ON p.component_id=x.parent_id
          WHERE x.component_id=child.component_id AND p.role='initial component coverage')
          WHERE child.role='initial component coverage' AND child.parent_slot_id IS NULL""")
        c.commit()
    except BaseException:c.rollback();raise

def audit(c):
    rows=[dict(r) for r in c.execute("""SELECT x.code,x.component_id,x.parent_id,x.name,p.slot_id,p.parent_slot_id,p.mechanism,p.status,
      (SELECT count(*) FROM storage_map s WHERE s.component_id=x.component_id) AS storage_count,
      (SELECT count(*) FROM prompt_versions v WHERE v.slot_id=p.slot_id AND v.status='approved') AS approved_versions
      FROM components x LEFT JOIN prompt_index p ON p.component_id=x.component_id AND p.role='initial component coverage' ORDER BY x.code""")]
    gaps=[]
    slots={r['component_id']:r['slot_id'] for r in rows}
    for r in rows:
        if not r['slot_id'] or not r['storage_count']:gaps.append({'code':r['code'],'issue':'Missing index or storage'})
        if r['parent_id'] and (not r['parent_slot_id'] or r['parent_slot_id']!=slots.get(r['parent_id'])):gaps.append({'code':r['code'],'issue':'Missing or incorrect parent slot'})
    actual={(a,b,r) for a,b,r in c.execute('SELECT from_id,to_id,relation FROM component_links')}
    expected={(pes.VERSION+':'+a,pes.VERSION+':'+b,'nominal_pipeline') for a,b in zip(build.FLOW,build.FLOW[1:])}
    expected|={(pes.VERSION+':'+a,pes.VERSION+':'+b,r) for a,b,r in build.EXTRA}
    for a,b,r in sorted(expected-actual):gaps.append({'code':a,'issue':'Missing component connection','target':b,'relation':r})
    return {'components':rows,'index_gaps':gaps,'index_status':'pass' if not gaps else 'fail','scope':'Initial component-level index only; does not establish complete prompt requirements or execution proof.'}
