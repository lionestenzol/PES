'use strict';
const $=id=>document.getElementById(id), panel=$('panel');let token='',tab='Commitments',session='',busy=false;
function el(tag,text,cls){const x=document.createElement(tag);if(text!==undefined)x.textContent=text;if(cls)x.className=cls;return x;}
function add(parent,...children){parent.append(...children);return parent;}
function button(label,fn,cls='secondary'){const b=el('button',label,cls);b.addEventListener('click',()=>run(fn));return b;}
function field(parent,label,value='',tag='input'){const x=el(tag);x.value=value;const l=el('label',label);l.append(x);parent.append(l);return x;}
function choose(parent,label,values){const x=field(parent,label,'','select');for(const v of values){const opt=el('option',v);opt.value=v;x.append(opt);}return x;}
function actions(parent,...bs){return add(parent,add(el('div',undefined,'actions'),...bs));}
function line(parent,title,sub,btn){const x=el('div',undefined,'entry');add(x,el('strong',title),el('div',sub,'muted'));if(btn)x.append(btn);parent.append(x);}
async function api(action,fields={}){const res=await fetch('/api',{method:'POST',headers:{'Content-Type':'application/json','Authorization':'Bearer '+token},body:JSON.stringify({action,...fields})});const obj=await res.json();if(!res.ok)throw Error(obj.error||'Request failed');return obj.result;}
async function run(fn){if(busy)return;busy=true;$('status').textContent='Working…';$('status').className='muted';try{await fn();$('status').textContent='Ready';}catch(e){$('status').textContent=e.message;$('status').className='error';}finally{busy=false;}}
function details(title,data,approval){$('detail').hidden=false;$('detailtitle').textContent=title;$('details').textContent=JSON.stringify(data,null,2);$('graph').replaceChildren();$('approval').replaceChildren();const p=data.plan||data.review?.plan;if(p){const g=$('graph');g.append(el('h3','Dependency graph'));for(const step of p.steps){const n=el('div',undefined,'node');n.append(el('strong',step.id+' · '+step.operation));for(const [port,b] of Object.entries(step.bindings))n.append(el('div',`${b.step?'Step '+b.step:'Input '+b.input} → ${port}`,'edge'));g.append(n);}for(const [name,b] of Object.entries(p.outputs))g.append(el('div',`${b.step} → Output: ${name}`,'edge'));}if(approval){const p=$('approval');p.append(el('p','Review the exact plan and its input values before approval. Approval does not execute the work.'));const actor=approval.kind==='intake'?null:field(p,'Operator label','local-operator');actions(p,button('Approve exact review',async()=>{if(!confirm('Approve this exact review?'))return;await api('approve',{...approval,actor:actor?.value});p.replaceChildren(el('p','Approved. Queue the reviewed job when ready.'));actions(p,button('Queue approved job',async()=>{const q=await api('enqueue',{kind:approval.kind,target:approval.target});details('Queued job',q);await render('Queue');},''));},''));} $('detail').scrollIntoView({block:'start'});}
function targetDetails(kind,data){const target=kind==='recovery'?data.case_id:data.proposal_id;details(kind+' review',data,{kind,target,sha:data.review_sha256});}
async function render(name=tab){tab=name;panel.replaceChildren(el('h2',name));for(const b of $('nav').children)b.classList.toggle('active',b.textContent===name);const o=await api('overview');
if(name==='Commitments')return commitments(o);
if(name==='Overview'){const grid=el('div',undefined,'grid');for(const [k,v] of Object.entries(o.counts))add(grid,add(el('div',undefined,'card'),el('div',k.replaceAll('_',' '),'muted'),el('div',String(v),'metric')));panel.append(grid);panel.append(el('h3','Recent runs'));for(const r of o.runs.slice(0,8))line(panel,r.run_id,r.status,button('Receipt',async()=>details('Execution receipt',await api('receipt',{run:r.run_id}))));actions(panel,button('Refresh',()=>render()));}
if(name==='Intake'){const newId=field(panel,'New session ID','session-'+Date.now().toString(36));const intent=field(panel,'Human intent','','textarea');actions(panel,button('Create session',async()=>{await api('start',{session:newId.value,text:intent.value});session=newId.value;await render();},''));panel.append(el('h3','Persistent sessions'));if(!o.sessions.length){panel.append(el('p','Create a session to begin.'));return;}const sel=choose(panel,'Open session',o.sessions.map(x=>x.session_id));if(o.sessions.some(x=>x.session_id===session))sel.value=session;else session=sel.value;sel.addEventListener('change',()=>run(async()=>{session=sel.value;await render();}));const h=await api('history',{session});for(const m of h.dialogue)panel.append(add(el('div',undefined,'message'),el('small',m.role,'muted'),el('div',m.content)));const msg=field(panel,'Clarification or additional instruction','','textarea');actions(panel,button('Add message',async()=>{await api('message',{session,text:msg.value});await render();}));panel.append(el('h3','Attach resource'));const n=field(panel,'Source name','source'),t=choose(panel,'Source type',['text.raw/v1','expense.csv/v1','JSON typed source']),v=field(panel,'Text / CSV / typed JSON','','textarea');actions(panel,button('Attach',async()=>{let data=t.value==='JSON typed source'?JSON.parse(v.value):{type:t.value,value:v.value};await api('attach',{session,name:n.value,type:data.type,value:data.value});await render();}));for(const [k,s] of Object.entries(h.sources))line(panel,k,s.type+' · '+s.sha256);const goals=(await api('catalog')).filter(x=>x.available).map(x=>x.output);const goal=choose(panel,'Output goal (optional)',['Automatic interpretation',...goals]);const sources=field(panel,'Source names (comma-separated; optional)');actions(panel,button('Interpret and plan',async()=>{const explicit=goal.value!=='Automatic interpretation';const r=await api('assess',{session,...(explicit?{goal:goal.value,...(sources.value.trim()?{sources:sources.value.split(',').map(x=>x.trim())}:{})}:{})});details('Intake assessment',r,r.requires_approval?{kind:'intake',target:r.review_id,sha:r.plan_sha256}:null);await render();},''));panel.append(el('h3','Stored reviews'));for(const d of h.decisions)line(panel,'Review '+d.decision_id,d.status+(d.approved_at?' · approved':''),d.plan_sha256?button('Inspect plan',async()=>{const r=await api('review',{review:d.decision_id});details('Stored plan',r,{kind:'intake',target:r.review_id,sha:r.plan_sha256});}):null);}
if(name==='Queue'){actions(panel,button('Process next approved job',async()=>{const r=await api('work');details('Worker result',r??{message:'No queued work'});await render();},''),button('Refresh',()=>render()));panel.append(el('p','One worker invocation processes at most one job. Uncertain jobs are not automatically replayed.'));for(const q of o.jobs)line(panel,q.kind+' · '+q.target,q.state+' · '+(q.reason||q.run_id),button('Inspect',async()=>details('Job and checkpoints',await api('job',{job:q.job_id}))));}
if(name==='Capabilities'){panel.append(el('p','Enable ingestion explicitly. Map a completed repository run, verify a candidate, then register it with a separate approval.'));actions(panel,button('Enable ingestion',async()=>{details('Ingestion',await api('enable-ingestion'));await render();}));const runId=field(panel,'Completed repository run ID');actions(panel,button('Map candidates',async()=>{details('Mapped candidates',await api('map-candidates',{run:runId.value}));await render();}));const candidateRows=await api('candidates');for(const candidate of candidateRows)line(panel,candidate.qualified_name,candidate.path+':'+candidate.line,button('Inspect candidate',async()=>details('Candidate',candidate)));if(candidateRows.length){const cid=choose(panel,'Candidate ID',candidateRows.map(c=>c.candidate_id));const spec=field(panel,'Verification contract (JSON)','','textarea');const vid=field(panel,'Passed verification ID');const actor=field(panel,'Execution approval label','local-operator');actions(panel,button('Verify restricted expression',async()=>{const v=await api('verify-candidate',{candidate_id:cid.value,spec:JSON.parse(spec.value)});vid.value=v.verification_id;details('Verification evidence',v);}),button('Approve registration',async()=>{if(!confirm('Authorize this verified expression for future reviewed tickets?'))return;details('Registered capability',await api('register-candidate',{verification_id:vid.value,actor:actor.value}));await render();}));}panel.append(el('h3','Registered operations'));for(const c of await api('catalog'))line(panel,c.operation,Object.entries(c.inputs).map(([k,v])=>k+': '+v).join(' · ')+' → '+c.output+' · '+(c.available?'available':c.reason),button('Contract',async()=>details('Capability contract',c)));}
if(name==='Experience'){actions(panel,button('Refresh historical patterns',async()=>{await api('refresh-experience');await render();}));const s=await api('experience');for(const p of s.patterns)line(panel,p.goal_type,`${p.successes}/${p.runs} successful · ${p.steps} steps · score ${p.smoothed_success_rate.toFixed(3)}`);panel.append(el('h3','Operation observations'));for(const p of s.operations)line(panel,p.operation_id,`${p.accepted}/${p.attempts} accepted · ${p.execution_failed} execution failures · ${p.proof_failed} proof failures`);if(!s.patterns.length)panel.append(el('p','No eligible patterns yet.'));}
if(name==='Recovery'){const r=field(panel,'Failed run ID');const correction=field(panel,'Corrected CSV or integer (optional; blank = CSV formatting-only)','','textarea');actions(panel,button('Diagnose',async()=>details('Failure diagnosis',await api('diagnose',{run:r.value}))),button('Propose recovery',async()=>{targetDetails('recovery',await api('recover',{run:r.value,...(correction.value?{corrected:/^-?\d+$/.test(correction.value.trim())?Number(correction.value):correction.value}:{})}));await render();}));for(const x of o.recovery)line(panel,x.case_id,x.parent_run_id,button('Review',async()=>targetDetails('recovery',await api('review-target',{kind:'recovery',target:x.case_id}))));}
if(name==='Development'){const a=field(panel,'Audit ID'),op=field(panel,'Operation ID','words.count/v1');actions(panel,button('Audit installed PES',async()=>{const r=await api('self-audit');a.value=r.audit_id;details('Self-audit',r);}),button('Propose mapping verification',async()=>{targetDetails('development',await api('develop',{audit:a.value,operation:op.value}));await render();}));for(const x of o.development)line(panel,x.proposal_id,x.audit_id,button('Review',async()=>targetDetails('development',await api('review-target',{kind:'development',target:x.proposal_id}))));}
if(name==='Resources'){panel.append(el('p','Read-only grants give PES permission to read the specified file or HTTP endpoint. Use exact trusted locations.'));const kind=choose(panel,'Grant kind',['file','http','sqlite','repository']),id=field(panel,'Grant ID'),loc=field(panel,'Exact local path or URL'),actor=field(panel,'Operator label','local-operator');actions(panel,button('Grant access',async()=>{if(!confirm('Grant read access to this exact resource?'))return;details('Typed grant — copy into Intake JSON typed source',await api(['sqlite','repository'].includes(kind.value)?'grant-snapshot':'grant',{kind:kind.value,grant_id:id.value,locator:loc.value,actor:actor.value}));await render();}));for(const g of await api('grants'))line(panel,g.grant_id+' · '+g.kind,g.locator+' · '+(g.revoked?'revoked':'active'),g.revoked?null:button('Revoke',async()=>{if(!confirm('Revoke this exact grant revision?'))return;await api('revoke',{grant_id:g.grant_id,revision:g.revision,reason:'Operator revoked via workspace'});await render();}));}
if(name==='Health'){const a=await api('health');line(panel,'SQLite integrity',a.integrity);line(panel,'Foreign-key violations',String(a.foreign_key_violations.length));line(panel,'Missing mapped storage',String(a.unmapped_storage.length));actions(panel,button('Inspect coverage records',async()=>details('Component coverage (mapping, not proof)',a)));}}
for(const name of ['Commitments','Overview','Intake','Queue','Capabilities','Resources','Experience','Recovery','Development','Health'])$('nav').append(button(name,async()=>{$('detail').hidden=true;await render(name);}));
$('unlock').addEventListener('click',()=>run(async()=>{token=$('token').value.trim();try{await api('overview');$('login').hidden=true;$('workspace').hidden=false;$('connection').textContent='Local workspace';$('token').value='';await render();}catch(e){token='';$('connection').textContent=e.message;throw e;}}));$('closeDetail').addEventListener('click',()=>{$('detail').hidden=true;});

async function commitments(overview) {
  const cards = await api('cards');
  const editor = el('div');
  const list = el('div');
  const open = title => {
    editor.replaceChildren(el('h3', title));
    editor.scrollIntoView({block:'nearest'});
  };
  function capture() {
    open('New commitment');
    const name = field(editor,'What will you do?');
    const id = field(editor,'Reference','task-'+Date.now().toString(36));
    const source = choose(editor,'Link an intake session',['', ...overview.sessions.map(s=>s.session_id)]);
    source.value = session;
    actions(editor,button('Save commitment',async()=>{
      await api('capture',{card:{id:id.value.trim(),name:name.value.trim()},session:source.value});
      await render();
    },''),button('Cancel',()=>editor.replaceChildren()));
    name.focus();
  }
  function capacity() {
    open('Set capacity for a new week');
    const day = field(editor,'Any day in the week');
    day.type='date';
    const hours = field(editor,'Hours available after fixed commitments, meals and recovery');
    hours.type='number';
    actions(editor,button('Save capacity',async()=>{
      if(!hours.value)throw Error('Enter available hours');
      const r=await api('budget',{date:day.value,hours:hours.value});
      open('Week of '+r.week+' · '+r.limit+' hours available for scheduling');
    },''));
  }
  actions(panel,button('New commitment',capture,''),button('Weekly capacity',capacity),button('Refresh',()=>render()));
  add(panel,editor,list);
  const labels = {
    current_state_desc:'Where things stand',desired_state_desc:'Desired result',
    proof_of_completion:'What will prove completion?',next_physical_action:'Next action',
    fallback_action:'Fallback for high-stakes work',planned_date:'Planned date',
    planned_duration:'Minutes',result:'Actual result',proof_location:'Where is the proof stored?',
    verified_by:'Verifier',self_verify_reason:'Reason for self-verification, if applicable',
    what_happened:'What happened?',block_reason:'Reason',waiting_for:'Waiting for',review_date:'Review date'
  };
  const inputs = {
    Ready:['current_state_desc','desired_state_desc','proof_of_completion','next_physical_action','fallback_action'],
    Scheduled:['planned_date','planned_duration'], Completed:['result','proof_location'],
    Verified:['verified_by','self_verify_reason'],Paused:['what_happened','next_physical_action'],
    Blocked:['block_reason','waiting_for','review_date','fallback_action']
  };
  function edit(card) {
    open(card.name);
    const target=choose(editor,'Move from '+card.state+' to',card.targets);
    const body=el('div');
    editor.append(body);
    function draw() {
      body.replaceChildren();
      const fields={};
      for(const key of inputs[target.value]||[]) {
        const input=field(body,labels[key],card[key]??'');
        if(key.endsWith('_date'))input.type='date';
        if(key==='planned_duration')input.type='number';
        fields[key]=input;
      }
      const answers=target.value==='Verified' ?
        ['Was the desired result made?','Does the proof exist?','Was it stored there?','Does any required action remain?']
        .map(q=>choose(body,q,['','Yes','No'])) : [];
      actions(body,button('Move to '+target.value,async()=>{
        const data=Object.fromEntries(Object.entries(fields).map(([k,v])=>[k,v.value.trim()]));
        if(answers.some(x=>!x.value))throw Error('Answer all four questions');
        if(answers.length)data.answers=answers.map(x=>x.value==='Yes');
        await api('advance',{id:card.id,target:target.value,fields:data});
        await render();
      },''),button('Close',()=>editor.replaceChildren()));
    }
    target.onchange=draw;
    draw();
    target.focus();
  }
  if(!cards.length)list.append(el('p','Capture a commitment here or start with Intake to record the original request.'));
  for(const card of cards) {
    const row=el('article',undefined,'entry');
    add(row,el('strong',card.name),el('div',[card.state,card.id,card.next_physical_action].filter(Boolean).join(' · '),'muted'));
    if(card.targets.length)row.append(button('Update',()=>edit(card)));
    row.append(button('History and proof',async()=>details(card.name,await api('trace',{id:card.id}))));
    list.append(row);
  }
}
