from pathlib import Path
import sqlite3,json,hashlib
from build import create,seed,VERSION,ROOT
c=create(':memory:');seed(c)
checks=[]
def ok(name,condition):
    assert condition,name
    checks.append({'test':name,'result':'PASS'})
def rejects(name,sql,args=()):
    try:c.execute(sql,args)
    except sqlite3.IntegrityError as e: checks.append({'test':name,'result':'PASS','rejection':str(e)})
    else: raise AssertionError(name+' did not reject')
def obj(id,kind,label=None):c.execute('INSERT INTO objects(object_id,object_type,run_id,label) VALUES(?,?,?,?)',(id,kind,'DEMO',label or id))
def j(v):return json.dumps(v,sort_keys=True,separators=(',',':'))
def event(kind,id,data):return c.execute('INSERT INTO events(run_id,object_id,event_type,actor_ref,data_json) VALUES(?,?,?,?,?)',('DEMO',id,kind,'test_harness',j(data))).lastrowid
def transition(machine,id,to):
    table,key,state=('tickets','ticket_id','current_state') if machine=='ticket' else ('runs','run_id','status')
    old=c.execute(f'SELECT {state} FROM {table} WHERE {key}=?',(id,)).fetchone()[0]
    with c:
        c.execute(f'UPDATE {table} SET {state}=? WHERE {key}=?',(to,id))
        ev=event('state_transition',id if machine=='ticket' else None,{'from':old,'to':to,'object':id})
        c.execute('INSERT INTO state_transitions(event_id,machine,object_ref,from_state,to_state) VALUES(?,?,?,?,?)',(ev,machine,id,old,to))
ok('architecture source coverage',c.execute("SELECT count(DISTINCT section_id) FROM component_sources WHERE section_id<>'D1'").fetchone()[0]==30)
ok('all components mapped to valid schema objects',not c.execute('SELECT storage_name FROM storage_map WHERE storage_name NOT IN (SELECT name FROM sqlite_master)').fetchall())
ok('every component has storage and candidate prompt coverage',not c.execute('SELECT * FROM v_component_coverage WHERE storage_count=0 OR prompt_candidate_count=0').fetchall())
c.execute('INSERT INTO runs(run_id,version_id) VALUES(?,?)',('DEMO',VERSION));c.execute("INSERT INTO intake_messages(message_id,run_id,ordinal,role,content) VALUES('M','DEMO',1,'human','Add 2 and 3, then verify the result.')")
obj('I','intent');c.execute("INSERT INTO intents(intent_id,run_id,source_message_id,parsed_goal) VALUES('I','DEMO','M','Add and verify two integers')")
c.execute("INSERT INTO intent_items(item_id,intent_id,kind,description,value_json,required,status) VALUES('R','I','requirement','two integer inputs','[2,3]',1,'missing')")
rejects('missing requirement blocks validation',"UPDATE intents SET status='validated' WHERE intent_id='I'")
c.execute("UPDATE intent_items SET status='confirmed' WHERE item_id='R'")
c.execute("INSERT INTO validations(validation_id,intent_id,gate,check_name,result) VALUES('V','I','intake','gate_decision','pass')")
c.execute("UPDATE intents SET status='validated' WHERE intent_id='I'")
transition('run','DEMO','parsed');transition('run','DEMO','validated')
obj('F','fact','Inputs');c.execute("INSERT INTO facts(fact_id,subject_id,predicate,value_json,source_ref,epistemic_status) VALUES('F','I','inputs','[2,3]','M','asserted')")
obj('RES','resource','Python');c.execute("INSERT INTO resources(resource_id,resource_type,locator,purpose,availability,authorization) VALUES('RES','runtime','local','integer arithmetic','available','not_required')")
c.execute("INSERT INTO object_links(from_id,to_id,relation,context_run_id) VALUES('F','RES','processed_by','DEMO')")
for x in ['F','RES']:c.execute('INSERT INTO run_context(context_id,run_id,object_id,snapshot_json) VALUES(?,?,?,?)',('CTX'+x,'DEMO',x,j({'object':x})))
c.execute("INSERT INTO prerequisites(prerequisite_id,run_id,description,related_object_id,status,source_ref) VALUES('PRE','DEMO','Python available','RES','satisfied','RES')")
obj('P','plan');c.execute("INSERT INTO plans(plan_id,run_id,intent_id,revision_no,status) VALUES('P','DEMO','I',1,'draft')")
for i,(x,label,parent,kind) in enumerate([('W0','Arithmetic report',None,'group'),('W1','Add', 'W0','action'),('W2','Verify','W0','action')],1):
    obj(x,'work_item',label);c.execute('INSERT INTO work_items VALUES(?,?,?,?,?,?)',(x,'P',parent,i,kind,label))
c.execute("INSERT INTO work_dependencies VALUES('P','W1','W2','sum complete','PRE')")
rejects('work dependency cycle rejected',"INSERT INTO work_dependencies VALUES('P','W2','W1','cycle',NULL)")
rejects('hierarchy cycle rejected',"UPDATE work_items SET parent_work_id='W1' WHERE work_id='W0'")
ok('list/tree share all 3 work identities',c.execute('SELECT count(*) FROM v_work_list').fetchone()[0]==c.execute('SELECT count(*) FROM v_work_tree').fetchone()[0]==3)
obj('PROC','process');c.execute("INSERT INTO processes(process_id,plan_id,status) VALUES('PROC','P','approved')")
for x,w,k in [('N0',None,'start'),('N1','W1','task'),('N2','W2','task'),('N3',None,'end')]:obj(x,'process_node');c.execute('INSERT INTO process_nodes VALUES(?,?,?,?,?)',(x,'PROC',w,k,x))
for i,(a,b) in enumerate([('N0','N1'),('N1','N2'),('N2','N3')]):c.execute('INSERT INTO process_flows(flow_id,process_id,from_node_id,to_node_id) VALUES(?,?,?,?)',(str(i),'PROC',a,b))
c.execute("UPDATE plans SET status='approved' WHERE plan_id='P'")
transition('run','DEMO','planned');transition('run','DEMO','structured')
obj('EX','executor');c.execute("INSERT INTO executors VALUES('EX','system','local',1)")
for i in (1,2):
    op='OP'+str(i);t='T'+str(i);w='W'+str(i);n='N'+str(i)
    c.execute('INSERT INTO operations VALUES(?,?,?,?,?,?,?)',(op,'add' if i==1 else 'verify','test_harness','{}','{}',1,1));c.execute('INSERT INTO executor_operations VALUES(?,?)',('EX',op));obj(t,'ticket')
    c.execute('INSERT INTO tickets(ticket_id,run_id,plan_id,process_node_id,work_id,operation_id,input_json,requirements_json,expected_output_json,destination_ref,idempotency_key) VALUES(?,?,?,?,?,?,?,?,?,?,?)',(t,'DEMO','P',n,w,op,'[2,3]','{}','{}','EX','DEMO:'+t))
    c.execute('INSERT INTO proof_requirements VALUES(?,?,?,?,?,?)',('PR'+str(i),t,'output must match expected','test_validator','{}',1))
c.execute("INSERT INTO ticket_dependencies VALUES('DEMO','T1','T2')")
rejects('ticket dependency cycle rejected',"INSERT INTO ticket_dependencies VALUES('DEMO','T2','T1')")
rejects('dependent ticket blocked',"UPDATE tickets SET current_state='ready' WHERE ticket_id='T2'")
transition('run','DEMO','ticketed');transition('run','DEMO','ready');transition('run','DEMO','executing')
for i in (1,2):
    t='T'+str(i);a='A'+str(i);ev='E'+str(i);pr='PR'+str(i);asg='AS'+str(i)
    transition('ticket',t,'ready');c.execute('INSERT INTO assignments(assignment_id,ticket_id,executor_id,status) VALUES(?,?,?,?)',(asg,t,'EX','sent'))
    transition('ticket',t,'sent');c.execute("UPDATE assignments SET status='received',received_at=CURRENT_TIMESTAMP WHERE assignment_id=?",(asg,));transition('ticket',t,'received');transition('ticket',t,'executing')
    obj(a,'attempt'); result=sum([2,3]) if i==1 else (sum([2,3])==2+3)
    c.execute('INSERT INTO attempts(attempt_id,ticket_id,assignment_id,attempt_no,status,result_json) VALUES(?,?,?,?,?,?)',(a,t,asg,1,'succeeded',j(result)))
    transition('ticket',t,'executed');obj(ev,'evidence');c.execute('INSERT INTO evidence(evidence_id,attempt_id,kind,payload_json) VALUES(?,?,?,?)',(ev,a,'computed_result',j(result)))
    transition('ticket',t,'proof_submitted');transition('ticket',t,'proof_checked')
    rejects('T'+str(i)+' completion without accepted proof rejected',f"UPDATE tickets SET current_state='completed' WHERE ticket_id='{t}'")
    verified=(result==5 if i==1 else result is True)
    c.execute('INSERT INTO proof_checks(check_id,requirement_id,attempt_id,evidence_id,result,validator_ref,details_json) VALUES(?,?,?,?,?,?,?)',('C'+str(i),pr,a,ev,'pass' if verified else 'fail','test_validator',j({'verified':verified})))
    transition('ticket',t,'completed'); c.execute("UPDATE assignments SET status='finished' WHERE assignment_id=?",(asg,))
    if i==1:ok('T2 unlocks after T1 proof and completion',c.execute("SELECT count(*) FROM v_eligible_tickets WHERE ticket_id='T2'").fetchone()[0]==1)
transition('run','DEMO','result');transition('run','DEMO','proof_check');transition('run','DEMO','completed')
rejects('audit event mutation rejected',"UPDATE events SET event_type='fake' WHERE event_id=1")
ok('foreign key integrity',not c.execute('PRAGMA foreign_key_check').fetchall());ok('SQLite integrity',c.execute('PRAGMA integrity_check').fetchone()[0]=='ok')
c.row_factory=sqlite3.Row
receipt={'mode':'schema_test_demo_not_production_runtime','original_input':'Add 2 and 3, then verify the result.','run':dict(c.execute('SELECT * FROM runs').fetchone()),'intent':dict(c.execute('SELECT * FROM intents').fetchone()),'knowledge':[dict(r) for r in c.execute('SELECT * FROM facts')],'resources':[dict(r) for r in c.execute('SELECT * FROM resources')],'prerequisites':[dict(r) for r in c.execute('SELECT * FROM prerequisites')],'list':[dict(r) for r in c.execute('SELECT * FROM v_work_list ORDER BY ordinal')],'tree':[dict(r) for r in c.execute('SELECT * FROM v_work_tree ORDER BY path')],'dependencies':[dict(r) for r in c.execute('SELECT * FROM v_dependency_graph')],'graph':[dict(r) for r in c.execute('SELECT * FROM v_graph_edges')],'process':[dict(r) for r in c.execute('SELECT * FROM v_process_routing')],'tickets':[dict(r) for r in c.execute('SELECT * FROM tickets')],'attempts':[dict(r) for r in c.execute('SELECT * FROM attempts')],'proof':[dict(r) for r in c.execute('SELECT * FROM proof_checks')],'events':[dict(r) for r in c.execute('SELECT * FROM events ORDER BY event_id')],'transitions':[dict(r) for r in c.execute('SELECT * FROM state_transitions')],'failures':[],'output':{'sum':5,'verified':True}}
(ROOT/'example_receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
(ROOT/'test_results.json').write_text(json.dumps({'passed':len(checks),'checks':checks},indent=2)+'\n')
print(len(checks),'checks passed; demo final status:',receipt['run']['status'])
