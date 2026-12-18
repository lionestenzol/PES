"""PES Runtime 0.3: typed capability discovery, plan validation and generic DAG execution."""
import argparse, copy, json, re, sqlite3, sys
from pathlib import Path
from collections import deque
from . import pes
from . import capabilities as cap
from . import registered_candidates as con

MAX_STEPS=64
MAX_INPUT=256*1024
# How much of a refusal is kept in attempts.stderr and failures.description. The
# bound stops an unbounded exception message filling the ledger; it is wide enough
# to hold every conflict a real week names. A message that does not fit is stored
# marked, so a cut list never reads as the whole list, and anything comparing a
# recomputed message against the record must put it through cut() first.
MESSAGE_LIMIT=4096
TRUNCATED=' ... [message truncated]'
def cut(text):
    return text if len(text)<=MESSAGE_LIMIT else text[:MESSAGE_LIMIT-len(TRUNCATED)]+TRUNCATED
FORMAT='pes/plan/v1'

def name(s):
    if not isinstance(s,str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,47}',s): raise cap.ContractError('Invalid identifier: '+str(s))
    return s

def exact(obj, keys):
    if not isinstance(obj,dict) or set(obj)!=set(keys): raise cap.ContractError('Expected fields: '+', '.join(keys))

def load_json(path):
    with open(path,'rb') as f: raw=f.read(MAX_INPUT+1)
    if len(raw)>MAX_INPUT: raise cap.ContractError('Plan exceeds 256 KiB')
    def pairs(p):
        d={}
        for k,v in p:
            if k in d: raise cap.ContractError('Duplicate JSON key: '+k)
            d[k]=v
        return d
    return json.loads(raw,object_pairs_hook=pairs,parse_constant=lambda x: (_ for _ in ()).throw(cap.ContractError('Invalid JSON number')))

def inventory(c):
    result=[]
    for row in c.execute('SELECT operation_id FROM capability_contracts ORDER BY operation_id'):
        try: item=con.resolve(c,row[0])
        except cap.ContractError: continue
        result.append({'operation':item.id,'inputs':item.ports,'output':item.output,'proof':item.proof})
    return result

def check_plan(c,p):
    con.hydrate(c)
    exact(p,['format','intent','inputs','steps','outputs'])
    if p['format']!=FORMAT or not isinstance(p['intent'],str) or not p['intent'].strip(): raise cap.ContractError('Missing intent or unsupported plan format')
    if not isinstance(p['inputs'],dict) or not 1<=len(p['inputs'])<=MAX_STEPS: raise cap.ContractError('Invalid inputs')
    if not isinstance(p['steps'],list) or not 1<=len(p['steps'])<=MAX_STEPS: raise cap.ContractError('Invalid number of steps')
    if not isinstance(p['outputs'],dict) or not 1<=len(p['outputs'])<=MAX_STEPS: raise cap.ContractError('Missing outputs')
    for k,v in p['inputs'].items():
        name(k);exact(v,['type','value']);tid=v['type']
        if not isinstance(tid,str) or tid not in cap.TYPES: raise cap.ContractError('Unknown input type')
        row=c.execute('SELECT schema_json FROM data_types WHERE type_id=?',(tid,)).fetchone()
        if not row or row[0]!=pes.json_text(cap.TYPES[tid][1]): raise cap.ContractError('Unapproved input type')
        cap.validate(v['value'],json.loads(row[0]))
    steps={};ops={};deps={}
    for s in p['steps']:
        exact(s,['id','operation','bindings']); sid=name(s['id'])
        if sid in steps: raise cap.ContractError('Duplicate step '+sid)
        if not isinstance(s['operation'],str): raise cap.ContractError('Invalid operation reference')
        steps[sid]=s;ops[sid]=con.resolve(c,s['operation']);deps[sid]=set()
    for sid,s in steps.items():
        op=ops[sid];exact(s['bindings'],op.ports.keys())
        for port,b in s['bindings'].items():
            if not isinstance(b,dict) or len(b)!=1: raise cap.ContractError('Binding must name input or step')
            if 'input' in b and isinstance(b['input'],str) and b['input'] in p['inputs']: tid=p['inputs'][b['input']]['type']
            elif 'step' in b and isinstance(b['step'],str) and b['step'] in steps:
                pred=b['step'];tid=ops[pred].output;deps[sid].add(pred)
            else: raise cap.ContractError('Unknown binding in '+sid)
            if tid!=op.ports[port]: raise cap.ContractError(f'Type mismatch {sid}.{port}: {tid} != {op.ports[port]}')
            if isinstance(op,con.Connector):
                if 'input' not in b: raise cap.ContractError('Connector requires explicit granted source input')
                con.get_grant(c,op.kind,p['inputs'][b['input']]['value'])
    for k,v in p['outputs'].items():
        name(k);exact(v,['step'])
        if not isinstance(v['step'],str) or v['step'] not in steps: raise cap.ContractError('Unknown output step')
    ordered=[]
    while len(ordered)<len(steps):
        ready=[s for s in steps if s not in ordered and deps[s]<=set(ordered)]
        if not ready: raise cap.ContractError('Dependency cycle')
        ordered.extend(ready)
    used={v['step'] for v in p['outputs'].values()}; todo=list(used)
    while todo:
        for d in deps[todo.pop()]:
            if d not in used: used.add(d);todo.append(d)
    if used!=set(steps): raise cap.ContractError('Plan contains work unrelated to declared outputs')
    return steps,ops,deps,ordered

def discover(c,intent,inputs,goal):
    """Bounded forward search of typed ports, one representative per type.
    This finds a feasible type path, not necessarily an optimal or semantically appropriate plan."""
    con.hydrate(c)
    if goal not in cap.TYPES: raise cap.ContractError('Unknown goal type')
    if not isinstance(inputs,dict) or not inputs: raise cap.ContractError('Provide named typed inputs')
    for k,v in inputs.items():
        name(k);exact(v,['type','value'])
        if not isinstance(v['type'],str) or v['type'] not in cap.TYPES: raise cap.ContractError('Unknown input type')
        cap.validate(v['value'],cap.TYPES[v['type']][1])
    known={}
    for k,v in inputs.items(): known.setdefault(v['type'],{'input':k})
    ops=inventory(c);steps=[]
    # Require a real producing operation, even if goal is supplied as input.
    produced={}
    for _ in range(len(cap.TYPES)+1):
        changed=False
        for o in ops:
            if o['output'] in produced or not all(t in known for t in o['inputs'].values()): continue
            sid='s'+str(len(steps)+1);steps.append({'id':sid,'operation':o['operation'],'bindings':{k:copy.deepcopy(known[t]) for k,t in o['inputs'].items()}})
            ref={'step':sid};produced[o['output']]=ref
            if o['output'] not in known: known[o['output']]=ref;changed=True
            if o['output']==goal: break
        if goal in produced or not changed:break
    if goal not in produced: raise cap.ContractError('No compatible capability path for '+goal)
    selected={s['id']:s for s in steps}; keep=set(); todo=[produced[goal]['step']]
    while todo:
        sid=todo.pop()
        if sid in keep:continue
        keep.add(sid);todo.extend(b['step'] for b in selected[sid]['bindings'].values() if 'step' in b)
    p={'format':FORMAT,'intent':intent,'inputs':inputs,'steps':[s for s in steps if s['id'] in keep],'outputs':{'result':produced[goal]}}
    check_plan(c,p);return p

class Engine(pes.Run):
    workflow='capability-plan/v1'
    def event(self,kind,uid=None,**data):
        return self.execute('INSERT INTO events(run_id,object_id,event_type,actor_ref,data_json) VALUES(?,?,?,?,?)',self.run_id,uid,kind,'pes-local/v2',pes.json_text(data)).lastrowid
    def receipt(self,output,reason=None):
        from . import lifecycle_audit
        lifecycle_audit.check(self.c,self.run_id)
        return super().receipt(output,reason)
    def extend_receipt(self,payload):
        r=self.run_id
        queries={
            'proposal':'SELECT * FROM plan_proposals WHERE run_id=?',
            'objects':'SELECT * FROM objects WHERE run_id=? ORDER BY object_id',
            'artifacts':'SELECT a.* FROM artifacts a JOIN objects o ON o.object_id=a.artifact_id WHERE o.run_id=? ORDER BY a.artifact_id',
            'comparisons':'SELECT c.* FROM intent_comparisons c JOIN intents i USING(intent_id) WHERE i.run_id=?',
            'resolutions':'SELECT x.* FROM resolutions x JOIN failures f USING(failure_id) WHERE f.run_id=?',
            'operations':'SELECT DISTINCT o.*,k.output_type_id,k.validator_ref,k.implementation_sha256,k.verification_status FROM operations o JOIN capability_contracts k USING(operation_id) JOIN tickets t USING(operation_id) WHERE t.run_id=?',
            'capability_ports':'SELECT DISTINCT p.* FROM capability_ports p JOIN tickets t USING(operation_id) WHERE t.run_id=?',
            'outputs':'SELECT * FROM run_outputs WHERE run_id=?',
        }
        for k,q in queries.items():
            payload[k]=[{key[:-5] if key.endswith('_json') else key:json.loads(v) if key.endswith('_json') and v is not None else v for key,v in row.items()} for row in self.rows(q,r)]
        payload['format']='pes/terminal-receipt/v2';payload['event_high_water']=payload['events'][-1]['event_id']
        payload['scope']='typed DAG; sequential scheduler; approved read-only connectors or local handlers'
        if con.table(self.c):
            payload['connector_observations']=self.rows('SELECT * FROM connector_observations WHERE run_id=? ORDER BY observation_id',r)
            payload['connector_grants']=self.rows('SELECT DISTINCT g.grant_id,g.revision,g.kind,g.expected_sha256,g.max_bytes,g.approved_by FROM connector_grants g JOIN connector_observations o USING(grant_id,revision) WHERE o.run_id=?',r)
        if self.c.execute("SELECT 1 FROM sqlite_master WHERE name='registered_candidates' AND type='table'").fetchone():
            payload['registered_capabilities']=self.rows('SELECT DISTINCT q.*,v.candidate_id,v.profile,v.implementation_sha256,v.evidence_json,v.status FROM registered_candidates q JOIN candidate_verifications v USING(verification_id) JOIN tickets t USING(operation_id) WHERE t.run_id=?',r)
        from . import ingestion_runtime as ir
        ir.extend(self,payload)
    def begin(self,p,raw,fingerprint):
        self.execute('INSERT INTO runs(run_id,version_id) VALUES(?,?)',self.run_id,pes.VERSION)
        self.event('intake_received',fingerprint=fingerprint,workflow=self.workflow)
        self.execute("INSERT INTO intake_messages(message_id,run_id,ordinal,role,content) VALUES(?,?,1,'human',?)",self.ref('message'),self.run_id,raw)
        i=self.obj('intent','intent',raw)
        self.execute('INSERT INTO intents(intent_id,run_id,source_message_id,parsed_goal) VALUES(?,?,?,?)',i,self.run_id,self.ref('message'),raw)
        self.execute('INSERT INTO plan_proposals VALUES(?,?,?)',self.run_id,pes.json_text(p),fingerprint)
        self.transition('parsed')
    def validate_intent(self,p,reason=None):
        i=self.ref('intent');m=self.ref('message')
        self.execute("INSERT INTO intent_items(item_id,intent_id,kind,description,value_json,required,status,source_message_id) VALUES(?,?,'want',?,?,1,?,?)",self.ref('goal'),i,'Declared plan outputs',pes.json_text(p.get('outputs') if isinstance(p,dict) else None),'confirmed' if not reason else 'missing',m)
        self.execute("INSERT INTO validations(validation_id,intent_id,gate,check_name,result,evidence_json) VALUES(?,?,'intake','gate_decision',?,?)",self.ref('validation'),i,'fail' if reason else 'pass',pes.json_text({'reason':reason}))
        if reason:
            self.execute("UPDATE intents SET status='rejected' WHERE intent_id=?",i);self.event('intake_stopped',i,reason=reason);self.transition('failed');return
        for n,v in p['inputs'].items():
            item=self.ref('has:'+n)
            self.execute("INSERT INTO intent_items(item_id,intent_id,kind,description,value_json,required,status,source_message_id) VALUES(?,?,'has',?,?,1,'confirmed',?)",item,i,n,pes.json_text({'type':v['type'],'sha256':pes.digest(pes.json_text(v['value']))}),m)
            self.execute("INSERT INTO intent_comparisons VALUES(?,?,?,?,?,?)",self.ref('comparison:'+n),i,self.ref('goal'),item,'partial','Supplied input contributes to type-checked execution path')
        self.execute("UPDATE intents SET status='validated' WHERE intent_id=?",i);self.transition('validated')
    def materialize(self,p,checked):
        steps,ops,deps,ordered=checked;r=self.run_id;i=self.ref('intent');artifacts={}
        for n,v in p['inputs'].items():
            resource=self.obj('resource:'+n,'resource',n);art=self.obj('input:'+n,'artifact',n);fact=self.obj('fact:'+n,'fact',n+' fingerprint');artifacts[n]=art
            content=pes.json_text(v['value']);sha=pes.digest(content)
            self.execute("INSERT INTO artifacts(artifact_id,media_type,content_json,sha256) VALUES(?,'application/json',?,?)",art,content,sha)
            self.execute("INSERT INTO resources(resource_id,resource_type,locator,purpose,availability,authorization) VALUES(?,'data',?,?,'available','authorized')",resource,art,v['type'])
            self.execute("INSERT INTO facts(fact_id,subject_id,predicate,value_json,source_ref,epistemic_status) VALUES(?,?,?,?,?,'verified')",fact,resource,'sha256',pes.json_text(sha),art)
            self.link(fact,resource,'describes');self.link(resource,art,'contains')
            assertion=self.obj('asserted:'+n,'fact',n+' supplied value')
            self.execute("INSERT INTO facts(fact_id,subject_id,predicate,value_json,source_ref,epistemic_status) VALUES(?,?,?,?,?,'asserted')",assertion,resource,'supplied_value',content,self.ref('message'))
            self.link(assertion,resource,'describes')
            self.execute("INSERT INTO prerequisites(prerequisite_id,run_id,description,related_object_id,status,source_ref) VALUES(?,?,?,?,'satisfied',?)",self.ref('pre:'+n),r,'Supplied typed input',resource,art)
            self.execute('INSERT INTO run_context(context_id,run_id,object_id,snapshot_json) VALUES(?,?,?,?)',self.ref('ctx:'+n),r,resource,pes.json_text({'type':v['type'],'sha256':sha,'authorization':'supplied for run'}))
        plan=self.obj('plan','plan',p['intent']);self.execute("INSERT INTO plans(plan_id,run_id,intent_id,revision_no,status) VALUES(?,?,?,1,'draft')",plan,r,i);self.transition('planned')
        root=self.obj('work','work_item',p['intent']);self.execute("INSERT INTO work_items VALUES(?,?,NULL,1,'group',?)",root,plan,p['intent'])
        proc=self.obj('process','process','Dependency DAG projection');self.execute("INSERT INTO processes(process_id,plan_id,notation,status) VALUES(?,?,'pes_dag_v1','approved')",proc,plan)
        start=self.obj('start','process_node','Start');end=self.obj('end','process_node','End')
        self.execute("INSERT INTO process_nodes VALUES(?,?,NULL,'start','Start')",start,proc);self.execute("INSERT INTO process_nodes VALUES(?,?,NULL,'end','End')",end,proc)
        for idx,sid in enumerate(ordered,2):
            op=ops[sid];w=self.obj('w:'+sid,'work_item',op.label);node=self.obj('n:'+sid,'process_node',op.label)
            self.execute("INSERT INTO work_items VALUES(?,?,?,?,'action',?)",w,plan,root,idx,op.label);self.execute("INSERT INTO process_nodes VALUES(?,?,?,'task',?)",node,proc,w,op.label)
            for b in steps[sid]['bindings'].values():
                if 'input' in b:self.link(w,self.ref('resource:'+b['input']),'uses')
            self.link(w,con.executor(op),'runs_on')
        inventory_idx=len(ordered)+2
        for n in p['inputs']:
            w=self.obj('inventory-input:'+n,'work_item','Input '+n)
            self.execute("INSERT INTO work_items VALUES(?,?,?,?,'resource',?)",w,plan,root,inventory_idx,n);inventory_idx+=1
            self.link(w,self.ref('resource:'+n),'represents')
        for n,b in p['outputs'].items():
            w=self.obj('inventory-output:'+n,'work_item','Output '+n)
            self.execute("INSERT INTO work_items VALUES(?,?,?,?,'output',?)",w,plan,self.ref('w:'+b['step']),inventory_idx,n);inventory_idx+=1
            uid=self.obj('output-resource:'+n,'resource',n)
            self.execute("INSERT INTO resources(resource_id,resource_type,locator,purpose,availability,authorization) VALUES(?,'planned_output',?,'Declared output','unknown','authorized')",uid,w)
            self.link(w,uid,'represents')
        edges=[]
        for sid in ordered:
            for pred in sorted(deps[sid]):
                self.execute('INSERT INTO work_dependencies VALUES(?,?,?,?,NULL)',plan,self.ref('w:'+pred),self.ref('w:'+sid),'Accepted typed output required');edges.append((self.ref('n:'+pred),self.ref('n:'+sid)))
            if not deps[sid]:edges.append((start,self.ref('n:'+sid)))
            if not any(sid in d for d in deps.values()):edges.append((self.ref('n:'+sid),end))
        for n,(a,b) in enumerate(edges): self.execute('INSERT INTO process_flows(flow_id,process_id,from_node_id,to_node_id) VALUES(?,?,?,?)',self.ref('flow:'+str(n)),proc,a,b)
        self.execute("UPDATE plans SET status='approved' WHERE plan_id=?",plan);self.transition('structured')
        for sid in ordered:
            op=ops[sid];t=self.obj('t:'+sid,'ticket',op.label)
            binds={k:({'artifact':artifacts[b['input']]} if 'input' in b else {'ticket':self.ref('t:'+b['step'])}) for k,b in steps[sid]['bindings'].items()}
            self.execute('INSERT INTO tickets(ticket_id,run_id,plan_id,process_node_id,work_id,operation_id,input_json,requirements_json,expected_output_json,destination_ref,idempotency_key) VALUES(?,?,?,?,?,?,?,?,?,?,?)',t,r,plan,self.ref('n:'+sid),self.ref('w:'+sid),op.id,pes.json_text(binds),pes.json_text({'pure_local':not isinstance(op,con.Connector),'implementation_sha256':op.fingerprint()}),pes.json_text(cap.TYPES[op.output][1]),con.executor(op),t)
            self.execute('INSERT INTO proof_requirements VALUES(?,?,?,?,?,1)',t+':proof',t,op.proof,op.verifier.__name__,pes.json_text({'required':True}))
            self.link(t,self.ref('w:'+sid),'implements');self.link(t,con.executor(op),'routed_to')
        for sid in ordered:
            for pred in sorted(deps[sid]):self.execute('INSERT INTO ticket_dependencies VALUES(?,?,?)',r,self.ref('t:'+pred),self.ref('t:'+sid))
        for k,b in p['outputs'].items():self.execute('INSERT INTO run_outputs VALUES(?,?,?)',r,k,self.ref('t:'+b['step']))
        self.transition('ticketed');self.transition('ready');self.transition('executing')
    def accepted(self,ticket):
        row=self.execute("SELECT s.after_json FROM state_updates s JOIN events e USING(event_id) JOIN tickets t ON t.ticket_id=s.target_id WHERE e.run_id=? AND t.run_id=? AND t.ticket_id=? AND t.current_state='completed' AND s.field_name='accepted_output' ORDER BY s.event_id DESC LIMIT 1",self.run_id,self.run_id,ticket).fetchone()
        if not row:raise cap.ContractError('No accepted output: '+ticket)
        return json.loads(row[0])
    def input_values(self,t):
        values={}
        for k,b in json.loads(t['input_json']).items():
            if 'artifact' in b:
                row=self.execute('SELECT a.* FROM artifacts a JOIN objects o ON o.object_id=a.artifact_id WHERE a.artifact_id=? AND o.run_id=?',b['artifact'],self.run_id).fetchone()
                if not row or pes.digest(row['content_json'])!=row['sha256']:raise cap.ContractError('Missing or damaged input artifact')
                values[k]=json.loads(row['content_json'])
            else:
                if not self.execute('SELECT 1 FROM ticket_dependencies WHERE run_id=? AND predecessor_id=? AND successor_id=?',self.run_id,b['ticket'],t['ticket_id']).fetchone():raise cap.ContractError('Unbound predecessor')
                values[k]=self.accepted(b['ticket'])
        return values
    def execute_ticket(self,t):
        uid=t['ticket_id'];op=con.resolve(self.c,t['operation_id'])
        if t['destination_ref']!=con.executor(op) or json.loads(t['requirements_json'])['implementation_sha256']!=op.fingerprint() or t['expected_output_json']!=pes.json_text(cap.TYPES[op.output][1]):raise cap.ContractError('Ticket contract differs from registry')
        proof=self.execute("SELECT * FROM proof_requirements WHERE ticket_id=? AND required=1",uid).fetchall()
        if len(proof)!=1 or proof[0]['requirement_id']!=uid+':proof' or proof[0]['validator_ref']!=op.verifier.__name__ or proof[0]['description']!=op.proof or proof[0]['criteria_json']!=pes.json_text({'required':True}):raise cap.ContractError('Missing or invalid proof contract')
        a=uid+':assignment'; attempt=self.obj('attempt:'+uid.split(':')[-1],'attempt',op.label)
        self.transition('ready',uid);self.execute("INSERT INTO assignments(assignment_id,ticket_id,executor_id,status) VALUES(?,?,?,'sent')",a,uid,con.executor(op));self.transition('sent',uid)
        self.execute("UPDATE assignments SET status='received',received_at=CURRENT_TIMESTAMP WHERE assignment_id=?",a);self.transition('received',uid);self.transition('executing',uid)
        self.execute("INSERT INTO attempts(attempt_id,ticket_id,assignment_id,attempt_no,status) VALUES(?,?,?,1,'running')",attempt,uid,a)
        try:
            values=self.input_values(t);cap.validate(values,op.input_schema());result=con.read(op,self.c,self.run_id,uid,attempt,values) if isinstance(op,con.Connector) else op.handler(copy.deepcopy(values));cap.validate(result,cap.TYPES[op.output][1]);serialized=pes.json_text(result)
        except Exception as e:
            code='invalid_input' if isinstance(e,pes.DataError) else 'contract_violation' if isinstance(e,cap.ContractError) else 'handler_exception'
            self.execute("UPDATE attempts SET status='failed',finished_at=CURRENT_TIMESTAMP,error_code=?,stderr=? WHERE attempt_id=?",code,type(e).__name__+': '+cut(str(e)),attempt);self.execute("UPDATE assignments SET status='finished' WHERE assignment_id=?",a);self.transition('failed',uid)
            return self.failure(uid,attempt,code,cut(str(e)))
        self.execute("UPDATE attempts SET status='succeeded',finished_at=CURRENT_TIMESTAMP,result_json=? WHERE attempt_id=?",serialized,attempt);self.execute("UPDATE assignments SET status='finished' WHERE assignment_id=?",a);self.transition('executed',uid)
        ev=self.obj('evidence:'+uid.split(':')[-1],'evidence','Observed typed output');self.execute("INSERT INTO evidence(evidence_id,attempt_id,kind,payload_json) VALUES(?,?,'operation_result',?)",ev,attempt,serialized);self.transition('proof_submitted',uid)
        error=None
        try: passed=(con.verify(op,self.c,attempt,values,result) if isinstance(op,con.Connector) else op.verifier(copy.deepcopy(values),copy.deepcopy(result))) is True
        except Exception as e:passed=False;error=type(e).__name__+': '+cut(str(e))
        self.execute('INSERT INTO proof_checks(check_id,requirement_id,attempt_id,evidence_id,result,validator_ref,details_json) VALUES(?,?,?,?,?,?,?)',uid+':check',uid+':proof',attempt,ev,'pass' if passed else 'fail',op.verifier.__name__,pes.json_text({'accepted':passed,'error':error}));self.transition('proof_checked',uid)
        if not passed:self.transition('failed',uid);return self.failure(uid,attempt,'validator_exception' if error else 'proof_rejected',error or 'Validator rejected output',ev)
        from . import ingestion_runtime as ir
        ir.apply(self,uid,op,values,result)
        self.transition('completed',uid);event=self.event('accepted_output',uid,evidence_id=ev);self.execute("INSERT INTO state_updates(update_id,event_id,target_id,field_name,after_json) VALUES(?,?,?,'accepted_output',?)",uid+':state',event,uid,serialized)
        from . import state_feedback
        state_feedback.outputs(self,uid,result);state_feedback.source_revision(self,uid)
        return None
    def cancel_pending(self):
        for row in self.rows("SELECT ticket_id,current_state FROM tickets WHERE run_id=? AND current_state NOT IN ('completed','failed','cancelled')",self.run_id):
            self.transition('cancelled',row['ticket_id'])
    def orchestrate(self,p):
        raw=p.get('intent','Invalid plan proposal') if isinstance(p,dict) else 'Invalid plan proposal'
        if not isinstance(raw,str):raw='Invalid plan proposal'
        fingerprint=pes.digest(pes.json_text(p));self.c.execute('BEGIN IMMEDIATE')
        try:
            prior=self.execute("SELECT data_json FROM events WHERE run_id=? AND event_type='intake_received'",self.run_id).fetchone()
            if prior:
                if json.loads(prior[0])['fingerprint']!=fingerprint:raise cap.ContractError('Run ID already belongs to different inputs')
                result=self.show();self.c.commit();return result
            self.begin(p,raw,fingerprint)
            try:checked=check_plan(self.c,p)
            except (ValueError,TypeError,KeyError) as e:
                self.validate_intent({},str(e));result=self.receipt(None,str(e));self.c.commit();return result
            self.validate_intent(p);self.c.execute('SAVEPOINT materialize')
            try:self.materialize(p,checked);self.c.execute('RELEASE materialize')
            except Exception as e:
                self.c.execute('ROLLBACK TO materialize');self.c.execute('RELEASE materialize');reason='Planning exception: '+str(e)[:1000];self.record_internal_failure(reason);result=self.receipt(None,reason);self.c.commit();return result
            failure=None
            while True:
                pending=self.execute("SELECT count(*) FROM tickets WHERE run_id=? AND current_state NOT IN ('completed','failed','cancelled')",self.run_id).fetchone()[0]
                if not pending:break
                t=self.execute('SELECT * FROM v_eligible_tickets WHERE run_id=? ORDER BY ticket_id LIMIT 1',self.run_id).fetchone()
                if not t:failure='No eligible ticket; unresolved dependency';self.record_internal_failure(failure);break
                self.c.execute('SAVEPOINT dispatch')
                try:failure=self.execute_ticket(t);self.c.execute('RELEASE dispatch')
                except Exception as e:
                    self.c.execute('ROLLBACK TO dispatch');self.c.execute('RELEASE dispatch');failure='Dispatch exception: '+str(e)[:1000];self.record_internal_failure(failure,t['ticket_id'])
                if failure:break
            if failure:self.cancel_pending();output=None
            else:
                output={row['output_name']:self.accepted(row['ticket_id']) for row in self.rows('SELECT * FROM run_outputs WHERE run_id=? ORDER BY output_name',self.run_id)}
                for state in ('result','proof_check','completed'):self.transition(state)
            result=self.receipt(output,failure)
            from . import ingestion_runtime as ir
            ir.finalize(self,result)
            self.c.commit();return result
        except BaseException:self.c.rollback();raise
    def record_internal_failure(self,reason,ticket=None):
        uid=self.obj('internal_failure','failure','Orchestration failure')
        self.execute("INSERT INTO failures(failure_id,run_id,affected_ticket_id,error_code,description,status) VALUES(?,?,?,'orchestration_exception',?,'open')",uid,self.run_id,ticket,reason)
        self.event('recovery_required',uid,reason=reason,next_step='Inspect failure and submit a corrected plan as a new run')
        self.transition('failed')

def migrate(path):
    c=pes.connect(path)
    try:
        c.execute('BEGIN IMMEDIATE');cap.install(c);c.commit()
    except BaseException:c.rollback();raise
    finally:c.close()

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--db',required=True);sub=parser.add_subparsers(dest='cmd',required=True)
    sub.add_parser('init');sub.add_parser('migrate');sub.add_parser('catalog')
    p=sub.add_parser('plan');p.add_argument('--intent',required=True);g=p.add_mutually_exclusive_group(required=True);g.add_argument('--csv');g.add_argument('--inputs',help='JSON object of named typed inputs');p.add_argument('--goal',required=True)
    p=sub.add_parser('run');p.add_argument('--id',required=True);p.add_argument('--plan',required=True)
    p=sub.add_parser('show');p.add_argument('--id',required=True)
    args=parser.parse_args(argv);path=Path(args.db)
    try:
        if args.cmd=='init':pes.initialize(path);return 0
        if not path.is_file() or path.samefile(pes.BASELINE):raise cap.ContractError('Use a separate working database')
        if args.cmd=='migrate':migrate(path);return 0
        c=pes.connect(path)
        try:
            if args.cmd=='catalog':out=inventory(c)
            elif args.cmd=='plan':out=discover(c,args.intent,{'source':{'type':'expense.csv/v1','value':pes.read_data(args.csv)}} if args.csv else load_json(args.inputs),args.goal)
            else:
                if not re.fullmatch(r'[A-Za-z0-9_-]{1,64}',args.id):raise cap.ContractError('Invalid run ID')
                engine=Engine(c,args.id);out=engine.orchestrate(load_json(args.plan)) if args.cmd=='run' else engine.show()
        finally:c.close()
        print(json.dumps(out,indent=2,ensure_ascii=False,sort_keys=True));return 2 if args.cmd=='run' and out['run']['status']!='completed' else 0
    except (OSError,ValueError,RuntimeError,sqlite3.Error) as e:print(str(e),file=sys.stderr);return 1
if __name__=='__main__':sys.exit(main())
