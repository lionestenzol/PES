"""PES 0.6: evidence-backed, value-free plan reuse for approved local capabilities."""
import argparse, copy, json, re, sqlite3, sys
from contextlib import closing
from pathlib import Path
from . import pes; from . import pes_next as nxt; from . import capabilities as cap; from . import connectivity; from . import intelligence
ROOT=Path(__file__).parent
VERSION='pes/pattern/v1'
MIN_SUCCESS=1

def installed(c):
    return bool(c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='experience_patterns'").fetchone())

def install(path):
    connectivity.install(path)
    with closing(pes.connect(path)) as c,intelligence.tx(c):
        for s in (ROOT/'migrations/006_experience.sql').read_text().split(';'):
            if s.strip():c.execute(s)
        for t in ('experience_patterns','experience_observations','experience_operation_observations'):
            for verb in ('UPDATE','DELETE'):
                c.execute(f"CREATE TRIGGER IF NOT EXISTS {t}_no_{verb.lower()} BEFORE {verb} ON {t} BEGIN SELECT RAISE(ABORT,'experience history is append-only'); END")
        c.execute("INSERT OR IGNORE INTO schema_migrations(version,description) VALUES(6,'Value-free verified workflow patterns and reliability observations')")
        for code,tables in {'2.1':['experience_observations','experience_patterns'],'2.3':['experience_operation_observations'],'3.7':['experience_patterns'],'3.13':['experience_operation_observations'],'3.14':['experience_observations'],'4.9':['experience_patterns','experience_observations']}.items():
            for t in tables:c.execute('INSERT OR IGNORE INTO storage_map VALUES(?,?,?)',(pes.VERSION+':'+code,t,'Runtime 0.6 additive storage'))

def hash_obj(x):return pes.digest(pes.json_text(x))

def template(c,p):
    """Normalize names, strip values/intent, pin current approved implementation. No connectors."""
    steps,ops,deps,ordered=nxt.check_plan(c,p)
    if set(p['outputs'])!={'result'}:raise cap.ContractError('Experience v1 requires one result output')
    if any(isinstance(o,connectivity.Connector) for o in ops.values()):raise cap.ContractError('External observations are not reusable local patterns')
    types={n:v['type'] for n,v in p['inputs'].items()}
    if len(set(types.values()))!=len(types):raise cap.ContractError('Repeated input type requires explicit planning')
    used={b['input'] for s in steps.values() for b in s['bindings'].values() if 'input' in b}
    if used!=set(types):raise cap.ContractError('Unused inputs in pattern')
    roots={n:'i'+str(i+1) for i,n in enumerate(sorted(types,key=types.get))}
    # Canonicalize DAG by recursive expression, not authored step IDs or ordering.
    sig={}
    for sid in ordered:
        s=steps[sid];sig[sid]=pes.json_text([s['operation'],{k: ['input',roots[b['input']]] if 'input' in b else ['step',hash_obj(sig[b['step']])] for k,b in sorted(s['bindings'].items())}])
    remaining=set(steps);ordered=[]
    while remaining:
        eligible=sorted((s for s in remaining if deps[s]<=set(ordered)),key=lambda s:(sig[s],s))
        ordered.extend(eligible);remaining.difference_update(eligible)
    ids={s:'s'+str(i+1) for i,s in enumerate(ordered)}
    return {'format':VERSION,'goal':ops[p['outputs']['result']['step']].output,'inputs':{roots[n]:t for n,t in types.items()},'steps':[{'id':ids[s],'operation':steps[s]['operation'],'revision':ops[s].fingerprint(),'bindings':{k: {'input':roots[b['input']]} if 'input' in b else {'step':ids[b['step']]} for k,b in steps[s]['bindings'].items()}} for s in ordered],'outputs':{'result':{'step':ids[p['outputs']['result']['step']]}}}

def capture(c,rid):
    """Import one committed run from its checked receipt; never execute historical code."""
    if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='development_proposals'").fetchone() and c.execute('SELECT 1 FROM development_proposals WHERE run_id=?',(rid,)).fetchone():return False
    if c.execute('SELECT 1 FROM experience_observations WHERE run_id=?',(rid,)).fetchone():return False
    r=nxt.Engine(c,rid).show()
    db=c.execute('SELECT status FROM runs WHERE run_id=?',(rid,)).fetchone()
    if r.get('format')!='pes/terminal-receipt/v2' or r['run']['run_id']!=rid or not db or db[0]!=r['run']['status'] or db[0] not in ('completed','failed'):raise cap.ContractError('Not a matching terminal typed run')
    row=c.execute('SELECT proposal_json,fingerprint FROM plan_proposals WHERE run_id=?',(rid,)).fetchone()
    if not row or hash_obj(json.loads(row[0]))!=row[1] or r.get('proposal',[{}])[0].get('fingerprint')!=row[1] or r['proposal'][0].get('proposal')!=json.loads(row[0]):raise cap.ContractError('Plan/receipt mismatch')
    p=json.loads(row[0]);t=template(c,p);pid=hash_obj(t)
    tickets={x['ticket_id']:dict(x) for x in c.execute('SELECT * FROM tickets WHERE run_id=?',(rid,))}
    expected={rid+':t:'+s['id']:s for s in p['steps']}
    if set(tickets)!=set(expected) or len(r['tickets'])!=len(tickets):raise cap.ContractError('Incomplete ticket materialization')
    actual={x['ticket_id']:x for x in r['tickets']}
    for tid,s in expected.items():
        q=tickets[tid];o=cap.resolve(c,s['operation']);v=actual.get(tid,{})
        if q['operation_id']!=o.id or json.loads(q['requirements_json']).get('implementation_sha256')!=o.fingerprint() or v.get('requirements')!=json.loads(q['requirements_json']) or v.get('operation_id')!=o.id or v.get('current_state')!=q['current_state']:raise cap.ContractError('Historical operation contract or ticket mismatch')
    observations=[]
    receipt_attempts={a['attempt_id']:a for a in r['attempts']}
    receipt_checks={a['check_id']:a for a in r['proof']}
    for a in c.execute('SELECT a.* FROM attempts a JOIN tickets t USING(ticket_id) WHERE t.run_id=? ORDER BY a.attempt_id',(rid,)):
        q=tickets[a['ticket_id']];checks=[dict(x) for x in c.execute('SELECT * FROM proof_checks WHERE attempt_id=? ORDER BY rowid',(a['attempt_id'],))]
        ar=receipt_attempts.get(a['attempt_id'],{})
        if ar.get('status')!=a['status'] or ar.get('ticket_id')!=a['ticket_id'] or ar.get('result')!=(json.loads(a['result_json']) if a['result_json'] is not None else None):raise cap.ContractError('Attempt/receipt mismatch')
        if any(receipt_checks.get(x['check_id'],{}).get('result')!=x['result'] or receipt_checks.get(x['check_id'],{}).get('evidence_id')!=x['evidence_id'] for x in checks):raise cap.ContractError('Proof/receipt mismatch')
        reqs=[x[0] for x in c.execute('SELECT requirement_id FROM proof_requirements WHERE ticket_id=? AND required=1',(q['ticket_id'],))]
        latest={x['requirement_id']:x for x in checks}
        proof=bool(reqs) and all(k in latest and latest[k]['result']=='pass' and c.execute('SELECT 1 FROM evidence WHERE evidence_id=? AND attempt_id=?',(latest[k]['evidence_id'],a['attempt_id'])).fetchone() for k in reqs)
        accepted= a['status']=='succeeded' and q['current_state']=='completed' and proof and a['attempt_no']==c.execute('SELECT max(attempt_no) FROM attempts WHERE ticket_id=?',(q['ticket_id'],)).fetchone()[0]
        if accepted:
            update=c.execute("SELECT s.after_json FROM state_updates s JOIN events e USING(event_id) WHERE target_id=? AND field_name='accepted_output' AND e.run_id=? ORDER BY e.event_id DESC LIMIT 1",(q['ticket_id'],rid)).fetchone()
            if not update or update[0]!=a['result_json']:raise cap.ContractError('Accepted output mismatch')
        outcome='accepted' if accepted else 'execution_failed' if a['status']=='failed' else 'proof_failed' if any(x['result']=='fail' for x in checks) else 'unaccepted'
        observations.append((a['attempt_id'],rid,q['operation_id'],json.loads(q['requirements_json'])['implementation_sha256'],outcome))
    if len(observations)!=len(receipt_attempts):raise cap.ContractError('Attempt count mismatch')
    if db[0]=='completed' and ({q['ticket_id'] for q in tickets.values() if q['current_state']=='completed'}!=set(tickets) or sum(a[-1]=='accepted' for a in observations)!=len(tickets)):raise cap.ContractError('Completed run lacks accepted proof')
    sha=c.execute("SELECT a.sha256 FROM exports e JOIN artifacts a USING(artifact_id) WHERE e.run_id=? AND e.export_kind='terminal_receipt'",(rid,)).fetchone()[0]
    failures=sorted({x[0] for x in c.execute('SELECT error_code FROM failures WHERE run_id=?',(rid,))})
    c.execute('INSERT OR IGNORE INTO experience_patterns(pattern_id,goal_type,template_json) VALUES(?,?,?)',(pid,t['goal'],pes.json_text(t)))
    c.execute('INSERT INTO experience_observations(run_id,pattern_id,receipt_sha256,outcome,step_count,failure_codes_json) VALUES(?,?,?,?,?,?)',(rid,pid,sha,db[0],len(tickets),pes.json_text(failures)))
    c.executemany('INSERT INTO experience_operation_observations VALUES(?,?,?,?,?)',observations)
    return True

def refresh(c):
    """Explicit/incremental backfill; skipped runs are reported, never silently counted."""
    if not installed(c):raise cap.ContractError('Run experience migrate first')
    result={'imported':0,'already_indexed':0,'skipped':[]}
    with intelligence.tx(c):
        result['already_indexed']=c.execute('SELECT count(*) FROM experience_observations').fetchone()[0]
        ids=[r[0] for r in c.execute("SELECT r.run_id FROM runs r JOIN plan_proposals p USING(run_id) WHERE r.status IN ('completed','failed') AND NOT EXISTS(SELECT 1 FROM experience_observations o WHERE o.run_id=r.run_id) ORDER BY r.run_id")]
        for rid in ids:
            c.execute('SAVEPOINT capture')
            try:
                result['imported']+=int(capture(c,rid));c.execute('RELEASE capture')
            except (ValueError,KeyError,TypeError,IndexError,sqlite3.IntegrityError) as e:
                c.execute('ROLLBACK TO capture');c.execute('RELEASE capture');result['skipped'].append({'run_id':rid,'reason':str(e)[:200]})
    return result

def stats(c):
    patterns=[dict(r) for r in c.execute("SELECT p.pattern_id,p.goal_type,count(o.run_id) AS runs,sum(o.outcome='completed') AS successes,sum(o.outcome='failed') AS failures,max(o.step_count) AS steps FROM experience_patterns p JOIN experience_observations o USING(pattern_id) GROUP BY p.pattern_id ORDER BY p.goal_type,p.pattern_id")]
    for r in patterns:r['smoothed_success_rate']=(r['successes']+1)/(r['runs']+2)
    operations=[dict(r) for r in c.execute("SELECT operation_id,revision_sha256,count(*) AS attempts,sum(outcome='accepted') AS accepted,sum(outcome='execution_failed') AS execution_failed,sum(outcome='proof_failed') AS proof_failed,sum(outcome='unaccepted') AS unaccepted FROM experience_operation_observations GROUP BY operation_id,revision_sha256 ORDER BY operation_id,revision_sha256")]
    return {'patterns':patterns,'operations':operations,'scope':'Observed outcomes, not causal estimates or guarantees'}

def instantiate(c,t,intent,inputs,goal):
    if t['format']!=VERSION or t['goal']!=goal:raise cap.ContractError('Pattern goal mismatch')
    by_type={v['type']:n for n,v in inputs.items()}
    if len(by_type)!=len(inputs) or set(by_type)!=set(t['inputs'].values()):raise cap.ContractError('Pattern input types mismatch')
    names={k:by_type[v] for k,v in t['inputs'].items()}
    steps=[]
    for s in t['steps']:
        o=cap.resolve(c,s['operation'])
        if o.fingerprint()!=s['revision']:raise cap.ContractError('Pattern revision stale')
        steps.append({'id':s['id'],'operation':s['operation'],'bindings':{k:{'input':names[b['input']]} if 'input' in b else dict(b) for k,b in s['bindings'].items()}})
    p={'format':nxt.FORMAT,'intent':intent,'inputs':copy.deepcopy(inputs),'steps':steps,'outputs':copy.deepcopy(t['outputs'])}
    nxt.check_plan(c,p);return p

def intact_history(c,pid):
    for row in c.execute("SELECT o.receipt_sha256,a.sha256,a.content_json FROM experience_observations o LEFT JOIN exports e ON e.run_id=o.run_id AND e.export_kind='terminal_receipt' LEFT JOIN artifacts a ON a.artifact_id=e.artifact_id WHERE o.pattern_id=?",(pid,)):
        if row[2] is None or row[0]!=row[1] or pes.digest(row[2])!=row[0]:return False
    return True

def choose(c,intent,inputs,goal):
    """Compare matching verified patterns; new inputs always validated; never execute here."""
    if not installed(c):return nxt.discover(c,intent,inputs,goal),{'strategy':'fresh-discovery','reason':'Experience migration not installed'}
    summary=refresh(c);rows=[r for r in stats(c)['patterns'] if r['goal_type']==goal];rows.sort(key=lambda r:(-r['smoothed_success_rate'],r['steps'],-r['successes'],r['pattern_id']))
    for r in rows:
        if r['successes']<MIN_SUCCESS or r['successes']<=r['failures']:continue
        t=json.loads(c.execute('SELECT template_json FROM experience_patterns WHERE pattern_id=?',(r['pattern_id'],)).fetchone()[0])
        if hash_obj(t)!=r['pattern_id'] or not intact_history(c,r['pattern_id']):continue
        try:p=instantiate(c,t,intent,inputs,goal)
        except (ValueError,KeyError,TypeError):continue
        return p,{'strategy':'historical-pattern','pattern':r,'refresh':summary,'policy':'exact input types and current revisions; successes > failures; Laplace ranking; human review still required'}
    return nxt.discover(c,intent,inputs,goal),{'strategy':'fresh-discovery','refresh':summary,'reason':'No eligible successful historical pattern'}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--db',required=True);sub=p.add_subparsers(dest='cmd',required=True)
    for cmd in ('init','migrate','refresh','stats'):sub.add_parser(cmd)
    q=sub.add_parser('plan');q.add_argument('--intent',required=True);q.add_argument('--inputs',required=True);q.add_argument('--goal',required=True)
    a=p.parse_args();path=Path(a.db)
    try:
        if a.cmd=='init':pes.initialize(path);return
        if not path.is_file() or path.samefile(pes.BASELINE):raise cap.ContractError('Use a separate working database')
        if a.cmd=='migrate':install(path);return
        with closing(pes.connect(path)) as c:
            if a.cmd=='refresh':out=refresh(c)
            elif a.cmd=='stats':out=stats(c)
            else:
                plan,selection=choose(c,a.intent,nxt.load_json(a.inputs),a.goal);out={'plan':plan,'selection':selection}
        print(json.dumps(out,indent=2,sort_keys=True))
    except (OSError,ValueError,sqlite3.Error) as e:print(str(e),file=sys.stderr);return 1
if __name__=='__main__':sys.exit(main())
