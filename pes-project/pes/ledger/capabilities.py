"""Explicit, trusted local capability implementations. No dynamic import/eval."""
from collections import Counter
from dataclasses import dataclass
import datetime as dt, hashlib, re
from pathlib import Path
from . import pes

S = {'type':'string','minLength':1}
I = {'type':'integer'}
ROW = {'type':'array','prefixItems':[S,I],'minItems':2,'maxItems':2}
TYPES = {
 'expense.csv/v1': ('Expense CSV, integer cents',S),
 'expense.rows/v1': ('Normalized category and integer-cent pairs',{'type':'array','items':ROW}),
 'expense.summary/v1': ('Category totals and row count',{'type':'object','properties':{'amount_cents_by_category':{'type':'object','additionalProperties':I},'row_count':{'type':'integer','minimum':0},'total_cents':I},'required':['amount_cents_by_category','row_count','total_cents'],'additionalProperties':False}),
 'expense.count/v1': ('Number of rows',{'type':'integer','minimum':0}),
 'expense.report/v1': ('Reconciled report in text',S),
 'expense.net/v1': ('Net integer cents',I),
 'expense.categories/v1': ('Sorted distinct categories',{'type':'array','items':S}),
 'text.raw/v1': ('Nonempty Unicode text',S),
 'text.words/v1': ('Casefolded whitespace-delimited tokens',{'type':'array','items':S}),
 'text.frequency/v1': ('Token frequencies',{'type':'object','additionalProperties':{'type':'integer','minimum':1}}),
 'text.count/v1': ('Number of tokens',{'type':'integer','minimum':0}),
 'schedule.request/v1': ('Week scheduling snapshot, integer minutes',{'type':'object','properties':{'week_of':S,'commitments':{'type':'array','items':{'type':'object','properties':{'id':S,'planned_duration':{'type':'integer','minimum':1},'owner':S,'earliest_start':S,'latest_end':S,'deadline':S},'required':['id','planned_duration','owner'],'additionalProperties':False}},'fixed_events':{'type':'array','items':{'type':'object','properties':{'id':S,'event_date':S,'start_time':S,'end_time':S,'resource':S,'blocks_time':{'type':'boolean'}},'required':['id','event_date','start_time','end_time','resource'],'additionalProperties':False}},'capacity':{'type':'object','properties':{'schedule_limit_minutes':{'type':'integer','minimum':0}},'required':['schedule_limit_minutes'],'additionalProperties':False},'links':{'type':'array','items':{'type':'object','properties':{'from_id':S,'to_id':S,'link_type':S},'required':['from_id','to_id','link_type'],'additionalProperties':False}},'card_states':{'type':'object','additionalProperties':S}},'required':['week_of','commitments','fixed_events','capacity','links','card_states'],'additionalProperties':False}),
 'schedule.plan/v1': ('Proposed week blocks awaiting verification',{'type':'array','items':{'type':'object','properties':{'card_id':S,'date':S,'start':S,'end':S,'duration':{'type':'integer','minimum':1},'owner':S},'required':['card_id','date','start','end','duration','owner'],'additionalProperties':False}}),
 'schedule.validated/v1': ('Week plan proved feasible against its snapshot',{'type':'object','properties':{'week_of':S,'blocks':{'type':'array','items':{'type':'object','properties':{'card_id':S,'date':S,'start':S,'end':S,'duration':{'type':'integer','minimum':1},'owner':S},'required':['card_id','date','start','end','duration','owner'],'additionalProperties':False}},'scheduled_minutes':{'type':'integer','minimum':0},'schedule_limit_minutes':{'type':'integer','minimum':0},'card_count':{'type':'integer','minimum':0}},'required':['week_of','blocks','scheduled_minutes','schedule_limit_minutes','card_count'],'additionalProperties':False}),
 'schedule.report/v1': ('Rendered week plan in text',S),
}
class ContractError(ValueError): pass

def validate(value, schema, path='$'):
    """Fail-closed subset used by this registry, not full JSON Schema."""
    allowed={'type','properties','required','additionalProperties','items','prefixItems','minItems','maxItems','minLength','minimum'}
    if set(schema)-allowed: raise ContractError(f'{path}: unsupported schema keyword')
    kind=schema.get('type')
    typ={'string':str,'integer':int,'array':list,'object':dict,'boolean':bool}.get(kind)
    if typ is None or type(value) is not typ: raise ContractError(f'{path}: expected {kind}')
    if kind=='string' and len(value)<schema.get('minLength',0): raise ContractError(f'{path}: too short')
    if kind=='integer' and 'minimum' in schema and value<schema['minimum']: raise ContractError(f'{path}: below minimum')
    if kind=='array':
        if len(value)<schema.get('minItems',0) or len(value)>schema.get('maxItems',1000000): raise ContractError(f'{path}: array length')
        for i,v in enumerate(value):
            parts=schema.get('prefixItems',[])
            if i<len(parts): validate(v,parts[i],f'{path}[{i}]')
            elif 'items' in schema: validate(v,schema['items'],f'{path}[{i}]')
    if kind=='object':
        props=schema.get('properties',{})
        if set(schema.get('required',[]))-set(value): raise ContractError(f'{path}: missing property')
        for k,v in value.items():
            if k in props: validate(v,props[k],path+'.'+k)
            elif schema.get('additionalProperties') is False: raise ContractError(f'{path}: unexpected property {k}')
            elif isinstance(schema.get('additionalProperties'),dict): validate(v,schema['additionalProperties'],path+'.'+k)
    return value

def normalize(a): return pes.parse(a['csv'])
def check_normalize(a,r): return pes.verify_parse(a['csv'],r)
def summarize(a): return pes.total(a['rows'])
def check_summary(a,r): return pes.verify_total(a['rows'],r)
def count(a): return len(a['rows'])
def check_count(a,r): return r==sum(1 for _ in a['rows'])
def net(a): return sum(x[1] for x in a['rows'])
def check_net(a,r): return r==pes.total(a['rows'])['total_cents']
def categories(a): return sorted({x[0] for x in a['rows']})
def check_categories(a,r): return r==sorted(Counter(x[0] for x in a['rows']))
def report(a):
    s=a['summary']; n=a['count']
    if s['row_count']!=n: raise pes.DataError('Independent row count disagrees with summary')
    lines=[f'{k}: {v} cents' for k,v in sorted(s['amount_cents_by_category'].items())]
    return '\n'.join(lines+[f'Rows: {n}',f'Net: {s["total_cents"]} cents'])
def check_report(a,r):
    s=a['summary']; parts=r.splitlines(); expected={f'{k}: {v} cents' for k,v in s['amount_cents_by_category'].items()}
    return s['row_count']==a['count'] and s['total_cents']==sum(s['amount_cents_by_category'].values()) and len(parts)==len(expected)+2 and set(parts[:-2])==expected and parts[-2:]==[f'Rows: {a["count"]}',f'Net: {s["total_cents"]} cents']
def tokenize(a): return a['text'].casefold().split()
def check_tokens(a,r): return r==re.findall(r'\S+',a['text'].casefold())
def frequency(a): return dict(Counter(a['words']))
def check_frequency(a,r):
    import itertools
    return r=={w:sum(1 for _ in group) for w,group in itertools.groupby(sorted(a['words']))}
def word_count(a): return len(a['words'])
def check_word_count(a,r): return r==sum(1 for w in a['words'])
# ---------------------------------------------------------------- scheduling
# Ported from pes-project/pes/path_d/service.py:_validate_proposal (Sept PES).
# Durations and limits are integer MINUTES: no floats, matching the integer-cent
# discipline used elsewhere in this registry.
WORK_START_MINUTE, WORK_END_MINUTE = 9*60, 17*60

def _at(day, clock):
    return dt.datetime.fromisoformat(day+'T'+clock)

def _monday(week_of):
    d = dt.date.fromisoformat(week_of)
    return d - dt.timedelta(days=d.weekday())

def schedule_errors(request, plan):
    """Deterministic feasibility check. Returns sorted unique error strings."""
    errors = []
    cards = {c['id']: c for c in request['commitments']}
    monday = _monday(request['week_of'])
    seen = set()
    intervals = {}
    total = 0
    for block in plan:
        cid = block['card_id']
        if cid in seen: errors.append('duplicate proposed card: '+cid)
        seen.add(cid)
        card = cards.get(cid)
        if not card:
            errors.append('unknown proposed card: '+cid); continue
        try:
            start, end = _at(block['date'], block['start']), _at(block['date'], block['end'])
        except ValueError as exc:
            errors.append(cid+': malformed proposed block: '+str(exc)); continue
        duration = block['duration']
        if duration != card['planned_duration'] or end-start != dt.timedelta(minutes=duration):
            errors.append(cid+': proposed duration is invalid')
        if not (monday <= start.date() <= monday+dt.timedelta(days=4)):
            errors.append(cid+': proposed outside working week')
        if start.hour*60+start.minute < WORK_START_MINUTE or end.hour*60+end.minute > WORK_END_MINUTE:
            errors.append(cid+': proposed outside working hours')
        if card.get('earliest_start') and start < _at(*card['earliest_start'].split('T')):
            errors.append(cid+': starts before earliest start')
        limit = card.get('latest_end') or card.get('deadline')
        if limit and end > _at(*limit.split('T')):
            errors.append(cid+': ends after hard limit')
        intervals.setdefault(block['owner'], []).append((start, end, cid))
        total += duration
    if total > request['capacity']['schedule_limit_minutes']:
        errors.append('proposal exceeds PES schedule limit')
    for event in request['fixed_events']:
        # A fixed event claims its resource only if it blocks time. A calendar block
        # marked free is on the week to be seen, not to be defended: it reports no
        # conflict and absorbs none. The field is optional and absent reads as
        # claiming, so a request written before the distinction existed still means
        # exactly what it meant then and re-derives to the same answer.
        if not event.get('blocks_time', True): continue
        intervals.setdefault(event['resource'], []).append(
            (_at(event['event_date'], event['start_time']), _at(event['event_date'], event['end_time']), 'fixed:'+event['id']))
    for resource, values in intervals.items():
        values.sort()
        # Every overlapping pair, not only neighbouring ones. A long interval can run
        # past the interval after it and collide with the one beyond, which a scan of
        # neighbours alone never names. Sorted by start, nothing beginning at or after
        # this interval's end can overlap it, so the inner scan stops there and the
        # work stays proportional to the conflicts reported.
        for i, (start, end, label) in enumerate(values):
            for other_start, other_end, other in values[i+1:]:
                if other_start >= end: break
                errors.append('resource overlap for '+resource+': '+label+' and '+other)
    placed = {b['card_id']: b for b in plan if b['card_id'] in cards}
    for link in request['links']:
        source, target, kind = link['from_id'], link['to_id'], link['link_type']
        if kind in ('blocks', 'requires') and target in placed:
            if source in placed:
                if _at(placed[source]['date'], placed[source]['end']) > _at(placed[target]['date'], placed[target]['start']):
                    errors.append('dependency order violated: '+source+' before '+target)
            elif request['card_states'].get(source) not in ('Verified', 'Done'):
                errors.append('unmet dependency: '+source+' before '+target)
        if kind == 'excludes' and source in placed and target in placed:
            errors.append('excluded cards both scheduled: '+source+', '+target)
    return sorted(set(errors))

def schedule_check(a):
    errors = schedule_errors(a['request'], a['plan'])
    if errors: raise ContractError('Schedule rejected: '+'; '.join(errors))
    return {'week_of': a['request']['week_of'],
            'blocks': sorted(a['plan'], key=lambda b: (b['date'], b['start'], b['card_id'])),
            'scheduled_minutes': sum(b['duration'] for b in a['plan']),
            'schedule_limit_minutes': a['request']['capacity']['schedule_limit_minutes'],
            'card_count': len(a['plan'])}

def check_schedule(a, r):
    """Independent re-derivation: own overlap scan and own arithmetic."""
    plan, request = a['plan'], a['request']
    if len(r['blocks']) != len(plan) or sorted(map(pes.json_text, r['blocks'])) != sorted(map(pes.json_text, plan)):
        return False
    minutes = 0
    for b in plan:
        span = _at(b['date'], b['end']) - _at(b['date'], b['start'])
        if span != dt.timedelta(minutes=b['duration']): return False
        minutes += int(span.total_seconds()//60)
    busy = []
    for b in plan: busy.append((b['owner'], _at(b['date'], b['start']), _at(b['date'], b['end'])))
    for e in request['fixed_events']:
        # Same rule, independently applied: a non-blocking event is not a claim.
        if e.get('blocks_time', True): busy.append((e['resource'], _at(e['event_date'], e['start_time']), _at(e['event_date'], e['end_time'])))
    for i in range(len(busy)):
        for j in range(i+1, len(busy)):
            if busy[i][0] == busy[j][0] and busy[i][1] < busy[j][2] and busy[j][1] < busy[i][2]: return False
    return (r['week_of'] == request['week_of'] and r['card_count'] == len(plan)
            and r['scheduled_minutes'] == minutes
            and minutes <= r['schedule_limit_minutes'] == request['capacity']['schedule_limit_minutes'])

def schedule_render(a):
    v = a['validated']
    lines = ['Week of '+v['week_of']]
    for b in v['blocks']:
        lines.append(b['date']+' '+b['start']+'-'+b['end']+'  '+b['card_id']+' ('+b['owner']+')')
    lines.append('Blocks: '+str(v['card_count']))
    lines.append('Scheduled: '+str(v['scheduled_minutes'])+' of '+str(v['schedule_limit_minutes'])+' minutes')
    return '\n'.join(lines)

def check_schedule_report(a, r):
    v = a['validated']
    if not r.startswith('Week of '+v['week_of']): return False
    if r.count('\n')+1 != len(v['blocks'])+3: return False
    for b in v['blocks']:
        if b['date']+' '+b['start']+'-'+b['end']+'  '+b['card_id'] not in r: return False
    return ('Blocks: '+str(v['card_count']) in r
            and 'Scheduled: '+str(v['scheduled_minutes'])+' of '+str(v['schedule_limit_minutes'])+' minutes' in r)

@dataclass(frozen=True)
class Capability:
    id: str; label: str; ports: dict; output: str; handler: object; verifier: object; proof: str
    def input_schema(self):
        return {'type':'object','properties':{k:TYPES[v][1] for k,v in self.ports.items()},'required':sorted(self.ports),'additionalProperties':False}
    def fingerprint(self):
        # Pin the local module and legacy helper source together. Source files are trusted installation artifacts.
        h=hashlib.sha256()
        for file in (Path(__file__),Path(pes.__file__)):
            h.update(file.read_bytes())
        h.update(self.id.encode());return h.hexdigest()
CAPS={c.id:c for c in [
 Capability('csv.normalize/v1','Normalize expenses',{'csv':'expense.csv/v1'},'expense.rows/v1',normalize,check_normalize,'Reconcile each normalized row with source CSV'),
 Capability('rows.summary/v1','Group category totals',{'rows':'expense.rows/v1'},'expense.summary/v1',summarize,check_summary,'Independently reconcile groups and total'),
 Capability('rows.count/v1','Count rows',{'rows':'expense.rows/v1'},'expense.count/v1',count,check_count,'Independent iteration count'),
 Capability('rows.net/v1','Calculate net',{'rows':'expense.rows/v1'},'expense.net/v1',net,check_net,'Reconcile against grouped totals'),
 Capability('rows.categories/v1','List categories',{'rows':'expense.rows/v1'},'expense.categories/v1',categories,check_categories,'Reconcile sorted distinct categories'),
 Capability('summary.report/v1','Render reconciled report',{'summary':'expense.summary/v1','count':'expense.count/v1'},'expense.report/v1',report,check_report,'Verify independent count, total and rendered category lines'),
 Capability('text.tokenize/v1','Tokenize text',{'text':'text.raw/v1'},'text.words/v1',tokenize,check_tokens,'Reconcile casefolded whitespace-delimited tokens'),
 Capability('words.frequency/v1','Calculate word frequencies',{'words':'text.words/v1'},'text.frequency/v1',frequency,check_frequency,'Independently count each unique token'),
 Capability('words.count/v1','Count words',{'words':'text.words/v1'},'text.count/v1',word_count,check_word_count,'Independent iteration count'),
 Capability('schedule.check/v1','Verify proposed week plan',{'request':'schedule.request/v1','plan':'schedule.plan/v1'},'schedule.validated/v1',schedule_check,check_schedule,'Independently re-derive overlaps, durations and capacity for the proposed week'),
 Capability('schedule.render/v1','Render verified week plan',{'validated':'schedule.validated/v1'},'schedule.report/v1',schedule_render,check_schedule_report,'Verify each rendered block line, block count and scheduled minutes'),
]}
EXECUTOR='local:pure/v2'
FIXTURE='category,amount_cents\nFood,1299\nTools,2500\nFood,701\nTools,-500\n'
SCHED_REQUEST={'week_of':'2026-12-14','commitments':[{'id':'c1','planned_duration':90,'owner':'me'},{'id':'c2','planned_duration':60,'owner':'me'}],'fixed_events':[{'id':'standup','event_date':'2026-12-15','start_time':'12:00','end_time':'12:30','resource':'me'}],'capacity':{'schedule_limit_minutes':600},'links':[{'from_id':'c1','to_id':'c2','link_type':'requires'}],'card_states':{}}
SCHED_PLAN=[{'card_id':'c1','date':'2026-12-15','start':'09:00','end':'10:30','duration':90,'owner':'me'},{'card_id':'c2','date':'2026-12-15','start':'13:00','end':'14:00','duration':60,'owner':'me'}]
SCHED_IN={'request':SCHED_REQUEST,'plan':SCHED_PLAN}
SCHED_OUT={'week_of':'2026-12-14','blocks':SCHED_PLAN,'scheduled_minutes':150,'schedule_limit_minutes':600,'card_count':2}
SCHED_TEXT='Week of 2026-12-14\n2026-12-15 09:00-10:30  c1 (me)\n2026-12-15 13:00-14:00  c2 (me)\nBlocks: 2\nScheduled: 150 of 600 minutes'
def fixtures():
    rows=[['Food',1299],['Tools',2500],['Food',701],['Tools',-500]]
    summary={'amount_cents_by_category':{'Food':2000,'Tools':2000},'row_count':4,'total_cents':4000}
    return {'csv.normalize/v1':({'csv':FIXTURE},rows),'rows.summary/v1':({'rows':rows},summary),'rows.count/v1':({'rows':rows},4),'rows.net/v1':({'rows':rows},4000),'rows.categories/v1':({'rows':rows},['Food','Tools']),'summary.report/v1':({'summary':summary,'count':4},'Food: 2000 cents\nTools: 2000 cents\nRows: 4\nNet: 4000 cents'),'text.tokenize/v1':({'text':'Alpha beta ALPHA'},['alpha','beta','alpha']),'words.frequency/v1':({'words':['alpha','beta','alpha']},{'alpha':2,'beta':1}),'words.count/v1':({'words':['alpha','beta','alpha']},3),'schedule.check/v1':(SCHED_IN,SCHED_OUT),'schedule.render/v1':({'validated':SCHED_OUT},SCHED_TEXT)}
def install(c):
    """Explicit migration/registration; fail on existing conflicting contracts."""
    for filename in ('002_capabilities.sql','003_code_inventory.sql'):
        for statement in (Path(__file__).with_name('migrations')/filename).read_text().split(';'):
            if statement.strip(): c.execute(statement)
    for tid,(desc,schema) in TYPES.items():
        c.execute('INSERT OR IGNORE INTO data_types VALUES(?,?,?)',(tid,desc,pes.json_text(schema)))
        if c.execute('SELECT schema_json FROM data_types WHERE type_id=?',(tid,)).fetchone()[0]!=pes.json_text(schema): raise ContractError('Type version conflict: '+tid)
    c.execute("INSERT OR IGNORE INTO objects(object_id,object_type,label) VALUES(?,'executor','Approved pure local handlers')",(EXECUTOR,))
    c.execute("INSERT OR IGNORE INTO executors VALUES(?,'system','local:pure/v2',1)",(EXECUTOR,))
    for cap in CAPS.values():
        a,expected=fixtures()[cap.id];validate(a,cap.input_schema());actual=cap.handler(a);validate(actual,TYPES[cap.output][1]);
        if actual!=expected or cap.verifier(a,actual) is not True: raise ContractError('Fixture failed: '+cap.id)
        c.execute('INSERT OR IGNORE INTO operations VALUES(?,?,?,?,?,1,1)',(cap.id,cap.label,'local:'+cap.handler.__name__,pes.json_text(cap.input_schema()),pes.json_text(TYPES[cap.output][1])))
        c.execute('INSERT OR IGNORE INTO capability_contracts VALUES(?,?,?,?,?,?,?)',(cap.id,cap.output,cap.verifier.__name__,cap.proof,cap.fingerprint(),'verified','builtin-fixtures/v1'))
        for name,tid in cap.ports.items(): c.execute('INSERT OR IGNORE INTO capability_ports VALUES(?,?,?)',(cap.id,name,tid))
        c.execute('INSERT OR IGNORE INTO executor_operations VALUES(?,?)',(EXECUTOR,cap.id))
        resolve(c,cap.id)
    c.execute("INSERT OR IGNORE INTO schema_migrations(version,description) VALUES(2,'Persistent typed capabilities and plan proposals')")
    c.execute("INSERT OR IGNORE INTO schema_migrations(version,description) VALUES(3,'Static Python code inventory')")
    for code, tables in {'2.2':['data_types','capability_contracts','code_scans','code_symbols'], '2.3':['capability_ports','code_symbols'], '2.7':['capability_ports'], '3.7':['plan_proposals'], '3.8':['capability_contracts','capability_ports'], '3.9':['capability_contracts'], '3.16':['run_outputs'], '4.3':['code_symbols']}.items():
        for table in tables: c.execute('INSERT OR IGNORE INTO storage_map VALUES(?,?,?)',(pes.VERSION+':'+code,table,'Runtime 0.3 additive storage'))

def resolve(c,op):
    cap=CAPS.get(op)
    row=c.execute('SELECT o.*,a.* FROM operations o JOIN capability_contracts a USING(operation_id) JOIN executor_operations x USING(operation_id) JOIN executors e USING(executor_id) WHERE o.operation_id=? AND e.executor_id=? AND e.enabled=1',(op,EXECUTOR)).fetchone()
    if not cap or not row or row['verification_status']!='verified': raise ContractError('Operation unavailable or not approved: '+op)
    ports=dict(c.execute('SELECT port_name,type_id FROM capability_ports WHERE operation_id=?',(op,)).fetchall())
    if (ports!=cap.ports or row['output_type_id']!=cap.output or row['handler_ref']!='local:'+cap.handler.__name__ or row['validator_ref']!=cap.verifier.__name__ or row['implementation_sha256']!=cap.fingerprint() or row['input_schema_json']!=pes.json_text(cap.input_schema()) or row['output_schema_json']!=pes.json_text(TYPES[cap.output][1]) or row['deterministic']!=1): raise ContractError('Installed code/registry mismatch: '+op)
    for tid in set(ports.values())|{cap.output}:
        if c.execute('SELECT schema_json FROM data_types WHERE type_id=?',(tid,)).fetchone()[0]!=pes.json_text(TYPES[tid][1]): raise ContractError('Stored type contract mismatch: '+tid)
    return cap
