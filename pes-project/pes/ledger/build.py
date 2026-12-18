from pathlib import Path
import sqlite3, json
ROOT=Path(__file__).parent
VERSION='PES-V2-DRAFT-01'
# code | parent | name | original section(s) | know | do | produce | stop | next | storage | candidate mechanism
DATA='''ROOT||PES V2|1,2,3,27,28,29,30|Intent-to-evidence lifecycle|Govern transformation and preserve separations|Auditable work and receipt|Unresolved system rules|Intake|system_versions,runs|hybrid
0|ROOT|System and prompt architecture|3,24,25,26|System components and contracts|Define cross-system control|Versioned control definitions|Unknown component contract|Applicable component|components,prompt_index,rules|hybrid
0.1|0|Master prompt architecture|24,25,26|Component registry and control boundaries|Index intelligence needs across PES|Master coverage index|Undefined role|Macro and micro index|prompt_index,components|hybrid
0.2|0|Macro prompts|24,25,26|High-level component role|Specify cross-stage instructions|Macro slots and versions|Undefined contract|Micro prompts|prompt_index,prompt_versions|ai
0.3|0|Micro prompts|24,25,26|Specific bounded work|Specify atomic reasoning instructions|Micro slots and versions|Undefined input/output|Applicable operation|prompt_index,prompt_versions|ai
0.4|0|Prompt index|25,26|Six coverage questions|Identify prompt or non-prompt mechanism|Candidate index|Incomplete component coverage|Prompt decision|prompt_index,v_component_coverage|hybrid
0.5|0|Prompt hierarchy|24,26|Macro/micro scope|Relate parent and child slots|Prompt hierarchy|Invalid parent|Prompt selection|prompt_index|deterministic
0.6|0|Prompt-to-component relationships|24,26|Component and slot identities|Associate instructions to components|Component-slot mapping|Unknown component|Component invocation|prompt_index,components|deterministic
0.7|0|Prompt-to-ticket relationships|24,26|Ticket and prompt versions|Record prompt invocation context|Traceable ticket prompt association|Unknown ticket or version|Ticket execution|prompt_invocations|deterministic
0.8|0|Prompt inputs|24,25,26|Required context|Define and check inputs|Input contract|Missing inputs|Prompt invocation|prompt_index,prompt_versions|hybrid
0.9|0|Prompt outputs|24,25,26|Expected result|Define and validate outputs|Output contract|Invalid output|Component gate|prompt_index,prompt_versions|hybrid
0.10|0|Prompt transitions|24,26|Next component and conditions|Associate control transitions|Transition specification|No applicable transition|Next component|transition_rules,component_links,prompt_index|hybrid
0.11|0|Prompt rules|24,26|Applicable policy|Bind instruction to policy|Rule coverage|Policy conflict|Prompt gate|rules,prompt_index|hybrid
0.12|0|Prompt gates|24,26|Required checks|Decide whether invocation may proceed|Gate result|Failed required check|Invoke or stop|prompt_index,validations|hybrid
0.13|0|Prompt failure paths|24,26|Invalid invocation or output|Capture failure and route recovery|Failure record|Unrecoverable failure|Troubleshooting|failures,prompt_invocations|hybrid
0.14|0|Complete A to Z prompt coverage|25,26|All component roles|Check coverage without blindly writing prompts|Coverage report|Unmapped role|Review index|v_component_coverage,prompt_index|hybrid
1|ROOT|Intake and validation|3,4,26|Raw input and starting state|Convert input to validated intent|Validated intent or clarification|Missing required information|Knowledge and resources|intents,intake_messages,validations|hybrid
1.1|1|Conversational script|4,26|Conversation and missing fields|Select questions and gather input|Intake messages and script context|Unanswered required question|Intent parsing|scripts,intake_messages|hybrid
1.2|1|Intention parsing|4,26|Raw message and constraints|Extract operational signal without invention|Parsed intent|Ambiguous required goal|Intent sorting|intents,intent_items|ai
1.3|1|Intent sorting and binning|4,26|Parsed intents and categories|Separate compound or unrelated requests|Categorized intents|Unclear grouping|Has and wants|intents,intent_categories|hybrid
1.4|1|What the person has|4,26|Stated existing assets and information|Record starting reality with provenance|Has items|Unknown required asset|Intent comparison|intent_items,resources,facts|hybrid
1.5|1|What the person wants|4,26|Requested goal and boundaries|Capture desired state and requirements|Want and requirement items|Missing required outcome|Intent comparison|intent_items|ai
1.6|1|Intent to has relationship|4,26|Has and want items|Compare availability against outcome|Gap records|Unresolved conflict|Validation|intent_comparisons|hybrid
1.7|1|Validation gate|4,26|Required fields and baseline feasibility|Check intent and record decision|Gate decision|Required check fails or unknown|Knowledge and resources or intake|validations,intent_items,intents|hybrid
2|ROOT|Knowledge and resources|3,5,6,7,8,9,26|Validated intent|Establish relevant reality and prerequisites|Context and dependency discovery|Insufficient reality or access|Structural planning|run_context,prerequisites|hybrid
2.1|2|Knowledge|5,26|Relevant facts and history|Retrieve and distinguish verified from asserted facts|Context facts|Missing or disputed facts|Knowledge graph|facts,run_context|hybrid
2.2|2|Resources|6,26|Available capabilities and assets|Identify actual usable resources|Resource records|Unavailable or unauthorized capability|Resource mapping|resources,run_context|hybrid
2.3|2|Resource mapping|6,26|Resource location, availability and purpose|Relate resources to work and prerequisites|Mapped affordances|Missing permission or locator|Resource graph|resources,object_links|hybrid
2.4|2|Knowledge graph|5,26|Facts, entities and relationships|Expose knowledge topology|Knowledge edges|Missing relationship evidence|Knowledge-resource relationship|facts,object_links,v_knowledge_graph|hybrid
2.5|2|Resource graph|7,26|Resources and resource connections|Expose resource topology|Resource edges|Unknown resource dependency|Knowledge-resource relationship|resources,object_links,v_resource_graph|hybrid
2.6|2|Knowledge to resource relationship|8,26|Knowledge and resource graphs|Associate facts with available means|Cross-domain edges|Missing capability|Dependency discovery|object_links,run_context|hybrid
2.7|2|Dependency discovery|9,26|Context and constraints|Identify missing prerequisites and conflicts|Prerequisite matrix|Unresolved required prerequisite|List and dependency structuring|prerequisites|hybrid
3|ROOT|Execution pipeline and structural evolution|3,10,11,12,13,14,15,16,17,18,19,20,21,22,26|Validated intent and context|Structure work, execute, verify and update|Completed or failed run and receipt|Blocked work or failed proof|Delivery or troubleshooting|plans,tickets,events,exports|hybrid
3.1|3|List|10,26|Intent and required items|Inventory actions, resources and outputs|Flat work inventory|Missing required item|Tree|work_items,v_work_list|hybrid
3.2|3|Tree|10,26|Flat work inventory|Establish parent and child structure|Hierarchy|Cycle or invalid parent|Dependencies|work_items,v_work_tree|hybrid
3.3|3|Dependencies|9,10,26|Work and discovered conditions|Define prerequisite sequencing|Directed dependency records|Cycle or unmet condition|Dependency graph|work_dependencies,prerequisites|hybrid
3.4|3|Dependency graph|10,26|Directed dependencies|Expose blocked and parallel paths|Dependency projection|Invalid dependency topology|Graph|v_dependency_graph|deterministic
3.5|3|Graph|11,26|Work, resources, states and relationships|Expose multi-dimensional topology|Graph projection|Unresolved relationship|BPMN|objects,object_links,v_graph_edges|hybrid
3.6|3|BPMN|12,26|Work topology and routing conditions|Define process flow and branches|Process nodes and flows|Missing branch condition or invalid routing|Ticket generation|processes,process_nodes,process_flows,v_process_routing|hybrid
3.7|3|Ticket generation|13,26|Process and executable work|Create discrete contracts and dependencies|Tickets|Missing operation or proof criteria|Ticket routing|tickets,ticket_dependencies,proof_requirements|hybrid
3.8|3|Ticket|14,26|Work, inputs, expected outputs and rules|Represent executable contract|Ticket identity and contract|Invalid contract|Routing|tickets,proof_requirements|hybrid
3.9|3|Ticket routing|15,26|Executor capabilities and authorization|Assign compatible executor|Assignment|No authorized capable executor|Ticket lifecycle|executors,operations,executor_operations,assignments|hybrid
3.10|3|Ticket lifecycle|16,28|Ticket state, evidence and dependencies|Apply allowed transitions|State history|Invalid transition|Execution or proof|tickets,transition_rules,state_transitions|deterministic
3.11|3|Middle Box execution|17,27|Runnable ticket and handler|Perform bounded operation|Execution attempt result|Execution failure or uncertain outcome|Evidence and logs|operations,attempts,assignments|hybrid
3.12|3|Logs|19,26|Execution telemetry and object identity|Record events and history|Event records|Logging failure|State update and audit|events,attempts|deterministic
3.13|3|Proof|18,26|Result and proof criteria|Validate evidence against requirement|Proof checks|Failed or absent proof|Completion or troubleshooting|evidence,proof_requirements,proof_checks,artifacts|hybrid
3.14|3|Update|20,26|Accepted results and evidence|Apply state changes and reevaluate eligibility|State update and eligible work|Conflict or failed commit|Next eligible work|state_updates,state_transitions,v_eligible_tickets|deterministic
3.15|3|Failure and troubleshooting|21,26,28|Failure evidence and affected work|Create recovery intent and ticket, record resolution|Recovery run and resolution|Retry limit or unresolved failure|Re-enter affected process|failures,resolutions,runs,tickets|hybrid
3.16|3|JSON payload|22,26,30|Versioned run and audit records|Export complete lifecycle snapshot|JSON receipt and hash|Incomplete export or missing evidence|Final output|exports,artifacts,events|deterministic
4|ROOT|System-wide connections|3,23,26|All canonical identities and relationships|Maintain traceability across stages|Connected operational record|Broken reference|Applicable component|objects,object_links,component_links|deterministic
4.1|4|Component identity|23,26|System version and component code|Assign stable identity|Component record|Duplicate identity|Component relationships|components|deterministic
4.2|4|Component relationships|23,26|Component identities|Store typed relationships|Component links|Unknown endpoint|Connected architecture|component_links|deterministic
4.3|4|Component location|23,26|Parent, code and implementation locator|Locate architectural and implemented component|Location references|Unknown location|Component discovery|components,implementation_refs,objects|deterministic
4.4|4|Component connections|23,26|Components and interface contracts|Trace cross-system connections|Connection graph|Unmapped connection|Applicable component|component_links,storage_map|hybrid
4.5|4|Ticket to dependency|23,26|Ticket and prerequisites|Connect ticket to predecessors|Ticket dependency|Cycle or unmet predecessor|Eligibility|ticket_dependencies,v_eligible_tickets|deterministic
4.6|4|Ticket to graph|23,26|Ticket identity and linked objects|Include ticket in graph|Ticket graph edges|Broken reference|Graph query|objects,object_links,v_graph_edges|deterministic
4.7|4|Ticket to log|23,26|Ticket identity and telemetry|Record traceable event|Ticket log|Missing identity|Audit|events,attempts|deterministic
4.8|4|Log to update|23,26|Event and proposed change|Associate state update with event|Update record|Missing event|State update|events,state_updates|deterministic
4.9|4|Update to knowledge|20,23,26|Evidence and existing facts|Record revised knowledge with provenance|Fact revision|Insufficient evidence|Knowledge query|facts,state_updates|hybrid
4.10|4|Update to resources|20,23,26|Execution results and resource state|Update availability or attributes|Resource update|Unconfirmed state|Resource query|resources,state_updates|deterministic
4.11|4|Update to graph|20,23,26|Accepted relational changes|Update canonical edges|Recomputed graph|Invalid relation|Graph query|object_links,v_graph_edges,state_updates|deterministic
4.12|4|Update to state|20,23,26|Accepted change and previous state|Apply controlled transition|Current state and history|Invalid transition|Dependency reevaluation|state_transitions,state_updates,tickets,runs|deterministic
4.13|4|State to dependencies|20,23,26|Current states and dependency edges|Evaluate prerequisite satisfaction|Eligibility conditions|Unmet dependency|Next work|ticket_dependencies,v_eligible_tickets|deterministic
4.14|4|Dependencies to next work|20,23,26|Satisfied prerequisites|Expose eligible tickets|Ready candidates|Unmet condition|Routing|v_eligible_tickets,tickets|deterministic
4.15|4|Failure to new ticket to intake|21,23,26|Failure and affected ticket|Open structured recovery lifecycle|Troubleshooting run and ticket|Unrecoverable failure|Intake|failures,resolutions,runs|hybrid
4.16|4|Execution lifecycle to JSON payload|22,23,26|All run records and event boundary|Serialize lifecycle|Receipt artifact|Missing record|Audit record|exports,artifacts|deterministic
4.17|4|JSON payload to audit record|22,23,26|Receipt hash and source records|Preserve verifiable snapshot reference|Audit export|Integrity mismatch|Audit query|exports,artifacts,events|deterministic
4.18|4|JSON payload to final output|22,23,26|Verified result and receipt|Deliver portable result|Final output|Unresolved failure or delivery error|End|exports,artifacts|deterministic
DB|ROOT|Canonical database|23,27,28,29|Architecture and operational state|Persist identities, relationships, rules and history|Canonical records|Integrity failure|All components|schema_migrations,system_versions,objects|deterministic
'''
SECTIONS=['What PES is','Core formula','Architectural areas','Intake and validation','Knowledge and knowledge graph','Resources and affordances','Resource graph','Knowledge-resource relationship','Dependency discovery','Structural evolution','Broader graph','BPMN','Ticket generation','Ticket','Ticket routing','Ticket lifecycle','Middle Box','Proof','Logs','State update','Failure and troubleshooting','JSON payload','System-wide connections','Prompt architecture','Prompt index','Coverage map','Fundamental separation','State machine','Purpose of transformation','Context reset artifact']
RULES=[('R01','1.2','No manufactured information','Missing required information stays explicit; no fabricated defaults.','mixed','established'),('R02','1.7','Intake gate','Do not approve work before intent validation.','mixed','established'),('R03','2.2','Knowledge is not access','Availability and authorization must be distinguished.','mixed','established'),('R04','3.11','Separate execution','Use deterministic handlers wherever possible.','runtime','established'),('R05','3.13','Proof before completion','Successful execution alone does not constitute completion.','mixed','established'),('R06','3.14','Feedback','Accepted changes feed state and dependency reevaluation.','mixed','established'),('R07','3.15','Structured recovery','Failures enter troubleshooting without erasing original history.','mixed','established'),('R08','3.16','Terminal JSON','Export the lifecycle with evidence and final status.','runtime','established'),('R09','DB','Canonical database','Database holds authoritative state; JSON exchanges and snapshots are derived.','mixed','established'),('R10','3.9','Idempotency and uncertain outcomes','Use stable keys, reconcile unknown external outcomes before retrying.','runtime','proposed'),('R11','3.3','Acyclic dependencies','Reject cycles in prerequisite graphs; process recovery loops are distinct.','mixed','proposed'),('R12','3.12','Append-only audit','Capture transitions and events transactionally; restrict mutation and protect backups.','mixed','proposed'),('R13','3.15','Bounded recovery','Retry limits and escalation policies must be defined per operation.','runtime','proposed'),('R14','2.2','Secrets','Store credential references only; enforce permissions outside model context.','runtime','proposed'),('R15','3.6','Process scope','BPMN-inspired subset is not a full BPMN engine; define routing semantics before execution.','runtime','proposed')]
FLOW=['1.1','1.2','1.3','1.4','1.5','1.6','1.7','2.1','2.2','2.3','2.4','2.5','2.6','2.7','3.1','3.2','3.3','3.4','3.5','3.6','3.7','3.8','3.9','3.10','3.11','3.12','3.13','3.14','3.16']
EXTRA=[('1.7','1.1','clarify_if_blocked'),('3.11','3.15','on_failure'),('3.13','3.15','on_rejected_proof'),('3.15','1.1','reenter_intake'),('3.14','3.9','unlock_next_work'),('3.12','3.14','feeds_update'),('3.13','3.14','accepted_proof'),('2.7','3.3','informs_dependencies'),('0','ROOT','cross_system_control'),('DB','ROOT','canonical_storage'),('4','ROOT','cross_system_connections')]
TICKET='created ready sent received executing executed proof_submitted proof_checked completed'.split()
RUN='intake parsed validated planned structured ticketed ready executing result proof_check completed'.split()
def cid(code):return VERSION+':'+code
def create(path):
    c=sqlite3.connect(path); c.execute('PRAGMA foreign_keys=ON'); c.executescript((ROOT/'schema.sql').read_text());return c
def seed(c):
    c.execute('INSERT INTO schema_migrations(version,description) VALUES(1,?)',('Initial schema draft 0.1',))
    c.execute('INSERT INTO system_versions(version_id,architecture_version,specification_version,status) VALUES(?,?,?,?)',(VERSION,'2','0.1','draft'))
    for i,title in enumerate(SECTIONS,1): c.execute('INSERT INTO source_sections VALUES(?,?,?)',(str(i),title,'Source: original PES V2 user definition, section '+str(i)))
    c.execute('INSERT INTO source_sections VALUES(?,?,?)',('D1','Database-native design','Subsequent user decision: canonical database, JSON for transfer and receipts.'))
    for line in DATA.strip().splitlines():
        code,parent,name,secs,know,do,out,stop,nxt,storage,mechanism=line.split('|')
        origin='agreed_direction' if code=='DB' else 'original'
        c.execute('INSERT INTO components VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',(cid(code),VERSION,code,cid(parent) if parent else None,name,do,know,do,out,stop,nxt,origin))
        for sec in secs.split(',')+(['D1'] if code=='DB' else []): c.execute('INSERT INTO component_sources VALUES(?,?)',(cid(code),sec))
        for table in storage.split(','): c.execute('INSERT INTO storage_map VALUES(?,?,?)',(cid(code),table,'logical storage or projection'))
        c.execute('INSERT INTO prompt_index(slot_id,component_id,role,mechanism,required_inputs,expected_outputs,stop_conditions,next_step) VALUES(?,?,?,?,?,?,?,?)',('SLOT:'+code,cid(code),'initial component coverage',mechanism,know,out,stop,nxt))
    for a,b in zip(FLOW,FLOW[1:]):c.execute('INSERT INTO component_links(from_id,to_id,relation) VALUES(?,?,?)',(cid(a),cid(b),'nominal_pipeline'))
    for a,b,r in EXTRA:c.execute('INSERT INTO component_links(from_id,to_id,relation) VALUES(?,?,?)',(cid(a),cid(b),r))
    for r,comp,name,req,enf,status in RULES:c.execute('INSERT INTO rules VALUES(?,?,?,?,?,?,?)',(r,VERSION,cid(comp),name,req,enf,status))
    for machine,states,extra in [('ticket',TICKET,[('created','blocked'),('blocked','ready'),('ready','blocked'),('failed','ready'),('proof_checked','failed'),('proof_submitted','failed'),('executing','failed'),('sent','failed'),('received','failed'),('executed','failed')]),('run',RUN,[('executing','troubleshooting'),('proof_check','troubleshooting'),('troubleshooting','ready'),('troubleshooting','failed')])]:
        pairs=set(zip(states,states[1:]))|set(extra)
        pairs|={(s,'cancelled') for s in states[:-1] if s!='completed'}
        if machine=='run':pairs|={(s,'failed') for s in states[:-1]}
        for a,b in sorted(pairs):c.execute('INSERT INTO transition_rules VALUES(?,?,?,?)',(machine,a,b,'Apply runtime policy and database gates; proof required for completion.'))
    c.commit()
if __name__=='__main__':
    import sys
    out=Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'pes.db'
    if out.exists():raise SystemExit('Refusing to overwrite '+str(out))
    c=create(out);seed(c);print('Seeded',c.execute('SELECT count(*) FROM components').fetchone()[0],'component records');c.close()
