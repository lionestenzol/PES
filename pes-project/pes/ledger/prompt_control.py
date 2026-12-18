"""Versioned prompt control; validated data only, no authority to dispatch."""
import json
from . import capabilities as cap; from . import pes
from .ingestion import require

def install(c):
    c.execute("""CREATE TABLE IF NOT EXISTS prompt_controls(
      version_id TEXT PRIMARY KEY REFERENCES prompt_versions,
      scope TEXT NOT NULL CHECK(scope IN ('macro','micro')),
      rules_json TEXT NOT NULL CHECK(json_valid(rules_json)),
      routes_json TEXT NOT NULL CHECK(json_valid(routes_json)),
      digest TEXT NOT NULL)""")
    c.execute("""CREATE TABLE IF NOT EXISTS prompt_control_events(
      event_id INTEGER PRIMARY KEY, version_id TEXT NOT NULL REFERENCES prompt_controls,
      session_id TEXT REFERENCES intake_sessions, run_id TEXT REFERENCES runs,
      ticket_id TEXT REFERENCES tickets, input_json TEXT NOT NULL CHECK(json_valid(input_json)),
      output_json TEXT CHECK(output_json IS NULL OR json_valid(output_json)),
      status TEXT NOT NULL CHECK(status IN ('blocked','succeeded','failed')),
      next_component TEXT REFERENCES components, reason TEXT,
      created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
    if 'checks_json' not in {r[1] for r in c.execute('PRAGMA table_info(prompt_control_events)')}:
        c.execute('ALTER TABLE prompt_control_events ADD COLUMN checks_json TEXT CHECK(json_valid(checks_json))')
    for table in ('prompt_controls','prompt_control_events'):
        for verb in ('UPDATE','DELETE'):
            c.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_{verb.lower()} BEFORE {verb} ON {table} BEGIN SELECT RAISE(ABORT,'immutable prompt control'); END")
def schema_check(s,depth=0):
    require(type(s) is dict and depth<=12,'Invalid schema')
    kind=s.get('type')
    require(kind in ('object','array','string','integer','boolean'),'Missing or unsupported type')
    require(set(s)<= {'type','properties','required','additionalProperties','items','minLength','minimum','minItems','maxItems'},'Unsupported schema field')
    if kind=='object':
        require(type(s.get('properties')) is dict and type(s.get('required')) is list and set(s['required'])<=set(s['properties']) and s.get('additionalProperties') is False,'Object contract must declare fields')
        for v in s['properties'].values():schema_check(v,depth+1)
    elif kind=='array':schema_check(s.get('items'),depth+1)
def register(c,slot,scope,body,input_schema,output_schema,rules,routes):
    require(scope in ('macro','micro') and type(body) is str and body.strip(),'Prompt scope and body required')
    schema_check(input_schema);schema_check(output_schema)
    require(c.execute('SELECT 1 FROM prompt_index WHERE slot_id=?',(slot,)).fetchone(),'Unknown prompt slot')
    require(type(rules) is list and rules and all(c.execute('SELECT 1 FROM rules WHERE rule_id=?',(r,)).fetchone() for r in rules),'Unknown or missing rule')
    require(type(routes) is dict and routes and all(c.execute('SELECT 1 FROM components WHERE component_id=?',(r,)).fetchone() for r in routes.values()),'Unknown or missing route')
    require('failure' in routes,'Failure route required')
    data=[slot,scope,body,input_schema,output_schema,rules,routes];digest=pes.digest(pes.json_text(data));vid='prompt:'+digest
    c.execute('BEGIN IMMEDIATE')
    try:
        install(c)
        if not c.execute('SELECT 1 FROM prompt_controls WHERE version_id=?',(vid,)).fetchone():
            version=c.execute('SELECT coalesce(max(version_no),0)+1 FROM prompt_versions WHERE slot_id=?',(slot,)).fetchone()[0]
            c.execute("INSERT INTO prompt_versions VALUES(?,?,?,?,?,?,'approved')",(vid,slot,version,body,pes.json_text(input_schema),pes.json_text(output_schema)))
            c.execute('INSERT INTO prompt_controls VALUES(?,?,?,?,?)',(vid,scope,pes.json_text(rules),pes.json_text(routes),digest))
        c.commit();return vid
    except BaseException:c.rollback();raise
def definition(c,vid):
    r=c.execute('SELECT p.*,q.* FROM prompt_versions p JOIN prompt_controls q ON q.version_id=p.prompt_version_id WHERE prompt_version_id=?',(vid,)).fetchone()
    require(r and r['status']=='approved','Unknown or inactive prompt version')
    d=dict(r)
    for k in ('input_schema','output_schema','rules','routes'):d[k]=json.loads(d.pop(k+'_json'))
    require(pes.digest(pes.json_text([d['slot_id'],d['scope'],d['body'],d['input_schema'],d['output_schema'],d['rules'],d['routes']]))==d['digest'],'Prompt control integrity mismatch')
    return d
def invoke(c,vid,inputs,proposer,*,checks,session=None,run=None,ticket=None):
    d=definition(c,vid)
    if ticket:
        require(run and c.execute('SELECT 1 FROM tickets WHERE ticket_id=? AND run_id=?',(ticket,run)).fetchone(),'Unknown or unrelated ticket')
    if session:require(c.execute('SELECT 1 FROM intake_sessions WHERE session_id=?',(session,)).fetchone(),'Unknown session')
    if run:require(c.execute('SELECT 1 FROM runs WHERE run_id=?',(run,)).fetchone(),'Unknown run')
    require(session or run,'Invocation context required')
    status='blocked';out=None;reason=None
    try:
        cap.validate(inputs,d['input_schema'])
        require(type(checks) is dict and set(checks)==set(d['rules']) and all(v is True for v in checks.values()),'Required policy check failed or unknown')
        status='failed'
        out=proposer(inputs)
        cap.validate(out,d['output_schema'])
        route=out['route'];require(route in d['routes'] and route!='failure','Undefined output route')
        status='succeeded'
    except Exception as e:reason=str(e)[:1000]
    next_component=d['routes'][out['route']] if status=='succeeded' else d['routes']['failure']
    c.execute('INSERT INTO prompt_control_events(version_id,session_id,run_id,ticket_id,input_json,output_json,status,next_component,reason,checks_json) VALUES(?,?,?,?,?,?,?,?,?,?)',(vid,session,run,ticket,pes.json_text(inputs),pes.json_text(out) if status=='succeeded' else None,status,next_component,reason,pes.json_text(checks)))
    return {'status':status,'output':out if status=='succeeded' else None,'next_component':next_component,'reason':reason}
