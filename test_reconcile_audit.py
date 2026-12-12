import hashlib,json,sqlite3,subprocess,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import zipfile
import pes,pes_next as nxt,control as q,intelligence as i,reconcile_audit as ra,capabilities as cap
import resilience as res,sqlite_discovery as d,repository_bridge as bridge,ingestion_runtime as ir
import capability_mapping as mapping,capability_verification as verify,registered_candidates as reg
class Harness(unittest.TestCase):
 """One empty database per test, plus the queue path every run is driven through."""
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.path=Path(self.tmp.name)/'work.db';pes.initialize(self.path);self.c=pes.connect(self.path);self.addCleanup(self.c.close)
 def run_job(self,name='test',text='Please count the words',source=None,expect='completed'):
  i.create_session(self.c,name,text);i.attach(self.c,name,{'source':source or {'type':'text.raw/v1','value':'one two three'}})
  a=i.assess(self.c,name);i.approve(self.c,a['review_id'],a['plan_sha256']);q.enqueue(self.c,'intake',a['review_id'])
  out=q.work(self.path);self.assertEqual(out['receipt']['run']['status'],expect);return out['receipt']['run']['run_id']
 def rewrite(self,table,key_col,key,col,value):
  """Rewrite a mutable row the way a forger would, then re-stamp any digest beside it."""
  self.c.execute(f'UPDATE {table} SET {col}=? WHERE {key_col}=?',(value,key))
  if table=='artifacts':self.c.execute('UPDATE artifacts SET sha256=? WHERE artifact_id=?',(hashlib.sha256(value.encode()).hexdigest(),key))
  self.c.commit()
 def steps(self,rid):return [r[0].split(':t:')[1] for r in self.c.execute('SELECT ticket_id FROM tickets WHERE run_id=? ORDER BY ticket_id',(rid,))]
 def queued(self,name,text,sources,goal,expect='completed'):
  i.create_session(self.c,name,text);i.attach(self.c,name,sources)
  a=i.assess(self.c,name,lambda m:i.select_sources(m,goal,sorted(sources)),'human-selection/v1')
  i.approve(self.c,a['review_id'],a['plan_sha256']);q.enqueue(self.c,'intake',a['review_id'])
  out=q.work(self.path);self.assertEqual(out['receipt']['run']['status'],expect);return out['receipt']

class ReconcileTests(Harness):
 def test_clean_run_reconciles(self):
  rid=self.run_job();a=ra.audit(self.c)
  self.assertEqual(a['reconcile_status'],'pass');self.assertEqual(a['failed_runs'],[]);self.assertEqual(a['unanchored_runs'],[])
  self.assertEqual([r['run_id'] for r in a['runs']],[rid]);self.assertGreater(a['runs'][0]['checks'],4)
  self.assertEqual(a['runs'][0]['failures'],[]);self.assertEqual(a['runs'][0]['not_rederivable'],[])
 def test_plan_digest_anchors_the_intake_event(self):
  rid=self.run_job();r=ra.audit(self.c)['runs'][0]
  ev=json.loads(self.c.execute("SELECT data_json FROM events WHERE run_id=? AND event_type='intake_received'",(rid,)).fetchone()[0])
  self.assertEqual(r['plan_sha256'],ev['fingerprint'])
  self.assertEqual(r['plan_sha256'],self.c.execute('SELECT plan_sha256 FROM intake_approvals WHERE review_id=?',(r['review_id'],)).fetchone()[0])
 def test_forged_attempt_is_caught(self):
  rid=self.run_job();last=self.steps(rid)[-1]
  self.rewrite('attempts','ticket_id',f'{rid}:t:{last}','result_json','999999')
  a=ra.audit(self.c);self.assertEqual(a['reconcile_status'],'fail');self.assertEqual(a['failed_runs'],[rid])
  self.assertIn('stored attempts does not equal the re-derived value',[f['issue'] for f in a['runs'][0]['failures']])
 def test_forged_evidence_is_caught(self):
  rid=self.run_job();last=self.steps(rid)[-1]
  self.rewrite('evidence','attempt_id',f'{rid}:attempt:{last}','payload_json','999999')
  a=ra.audit(self.c);self.assertEqual(a['reconcile_status'],'fail')
  self.assertIn('stored evidence does not equal the re-derived value',[f['issue'] for f in a['runs'][0]['failures']])
 def test_forged_output_artifact_with_restamped_digest_is_caught(self):
  rid=self.run_job();self.rewrite('artifacts','artifact_id',f'{rid}:output-artifact:result','content_json','999999')
  a=ra.audit(self.c);self.assertEqual(a['reconcile_status'],'fail')
  self.assertIn("output artifact 'result' does not equal the re-derived value",[f['issue'] for f in a['runs'][0]['failures']])
 def test_forged_receipt_with_restamped_digest_is_caught(self):
  rid=self.run_job();row=self.c.execute('SELECT content_json FROM artifacts WHERE artifact_id=?',(f'{rid}:receipt',)).fetchone()
  d=json.loads(row[0]);d['output']={'result':999999}
  self.rewrite('artifacts','artifact_id',f'{rid}:receipt','content_json',pes.json_text(d))
  a=ra.audit(self.c);self.assertEqual(a['reconcile_status'],'fail')
  self.assertIn('receipt output does not equal the re-derived value',[f['issue'] for f in a['runs'][0]['failures']])
 def test_every_mutable_copy_forged_at_once_is_still_caught(self):
  """A forgery is only useful if every stored copy agrees, so rewrite them all."""
  rid=self.run_job();last=self.steps(rid)[-1]
  self.rewrite('attempts','ticket_id',f'{rid}:t:{last}','result_json','999999')
  self.rewrite('evidence','attempt_id',f'{rid}:attempt:{last}','payload_json','999999')
  self.rewrite('artifacts','artifact_id',f'{rid}:output-artifact:result','content_json','999999')
  row=self.c.execute('SELECT content_json FROM artifacts WHERE artifact_id=?',(f'{rid}:receipt',)).fetchone()
  d=json.loads(row[0]);d['output']={'result':999999}
  self.rewrite('artifacts','artifact_id',f'{rid}:receipt','content_json',pes.json_text(d))
  a=ra.audit(self.c);self.assertEqual(a['reconcile_status'],'fail')
  self.assertGreaterEqual(len(a['runs'][0]['failures']),4)
 def test_the_plan_and_the_intake_event_cannot_be_rewritten(self):
  rid=self.run_job();rev=ra.audit(self.c)['runs'][0]['review_id']
  self.assertRaises(sqlite3.IntegrityError,self.c.execute,'UPDATE intake_plan_reviews SET plan_json=? WHERE review_id=?',('{}',rev))
  self.assertRaises(sqlite3.IntegrityError,self.c.execute,'UPDATE events SET data_json=? WHERE run_id=?',('{}',rid))
  self.assertRaises(sqlite3.IntegrityError,self.c.execute,'UPDATE intake_approvals SET plan_sha256=? WHERE review_id=?',('0'*64,rev))
 def test_unanchored_run_is_reported_not_passed(self):
  """A run driven straight through the engine persists no plan, so nothing can be re-derived."""
  import pes_next
  i.create_session(self.c,'direct','Please count the words');i.attach(self.c,'direct',{'source':{'type':'text.raw/v1','value':'one two'}})
  a=i.assess(self.c,'direct');plan=json.loads(i.review(self.c,a['review_id'])['plan_json'])
  pes_next.Engine(self.c,'direct-1').orchestrate(plan)
  a=ra.audit(self.c)
  self.assertIn('direct-1',a['unanchored_runs']);self.assertEqual(a['reconcile_status'],'not_applicable');self.assertEqual(a['runs'],[])
 def test_operation_outside_the_pure_catalog_is_incomplete_not_failed(self):
  rid=self.run_job();op=self.c.execute('SELECT operation_id FROM tickets WHERE run_id=? ORDER BY ticket_id',(rid,)).fetchone()[0]
  with patch.dict(cap.CAPS):
   del cap.CAPS[op]
   a=ra.audit(self.c)
  self.assertEqual(a['reconcile_status'],'incomplete');self.assertEqual(a['failed_runs'],[])
  self.assertTrue(any('not a pure local capability' in s['reason'] for s in a['runs'][0]['not_rederivable']))
 def test_handler_code_that_moved_is_unverifiable_not_a_failure(self):
  """tickets is append-only, so a pinned fingerprint cannot be rewritten: a mismatch
  means the module changed, which costs the ability to check the run, not that it is wrong."""
  self.run_job()
  with patch.object(cap.Capability,'fingerprint',lambda self:'0'*64):
   a=ra.audit(self.c)
  self.assertEqual(a['reconcile_status'],'incomplete');self.assertEqual(a['failed_runs'],[])
  r=a['runs'][0];self.assertEqual(r['failures'],[])
  self.assertEqual([m['step'] for m in r['handler_code_changed']],[self.steps(r['run_id'])[0]])
  self.assertEqual(r['handler_code_changed'][0]['actual'],'0'*64)
 def failing_job(self,name='bad'):
  """A supported goal whose input the handler refuses, so the run is recorded as failed."""
  rid=self.run_job(name=name,text='Calculate net expenditure',
                   source={'type':'expense.csv/v1','value':'category,amount_cents\nFood, 42 \nTools,-2\n'},
                   expect='failed')
  return rid
 def test_a_rejected_proposal_reconciles_as_recorded(self):
  rid=self.failing_job();a=ra.audit(self.c)
  self.assertEqual(a['reconcile_status'],'pass');self.assertEqual(a['failed_runs'],[])
  r=a['runs'][0];self.assertEqual(r['failures'],[]);self.assertEqual(r['not_rederivable'],[])
  self.assertTrue(r['rejected_as_recorded'])
  self.assertEqual(self.c.execute('SELECT COUNT(*) FROM proof_checks').fetchone()[0],0)
 def test_steps_behind_a_rejected_step_are_checked_for_being_cancelled(self):
  rid=self.failing_job();a=ra.audit(self.c);r=a['runs'][0]
  self.assertTrue(r['cancelled_as_recorded'])
  for sid in r['cancelled_as_recorded']:
   self.assertEqual(self.c.execute('SELECT current_state FROM tickets WHERE ticket_id=?',(f'{rid}:t:{sid}',)).fetchone()[0],'cancelled')
 def test_success_recorded_for_work_the_plan_rejects_is_caught(self):
  rid=self.failing_job();sid=ra.audit(self.c)['runs'][0]['rejected_as_recorded'][0]['step']
  self.c.execute("UPDATE attempts SET status='succeeded',result_json='4000' WHERE ticket_id=?",(f'{rid}:t:{sid}',));self.c.commit()
  a=ra.audit(self.c);self.assertEqual(a['reconcile_status'],'fail')
  self.assertTrue(any('for work the plan cannot produce' in f['issue'] for f in a['runs'][0]['failures']))
 def test_rejection_recorded_for_work_that_succeeds_is_caught(self):
  rid=self.run_job();last=self.steps(rid)[-1]
  self.c.execute("UPDATE attempts SET status='failed' WHERE ticket_id=?",(f'{rid}:t:{last}',));self.c.commit()
  a=ra.audit(self.c);self.assertEqual(a['reconcile_status'],'fail')
  self.assertIn('stored attempt records a rejection the plan does not produce',[f['issue'] for f in a['runs'][0]['failures']])
 def test_receipt_carrying_output_for_a_rejected_proposal_is_caught(self):
  rid=self.failing_job()
  row=self.c.execute('SELECT content_json FROM artifacts WHERE artifact_id=?',(f'{rid}:receipt',)).fetchone()
  d=json.loads(row[0]);d['output']={'result':4000}
  self.rewrite('artifacts','artifact_id',f'{rid}:receipt','content_json',pes.json_text(d))
  a=ra.audit(self.c);self.assertEqual(a['reconcile_status'],'fail')
  self.assertIn('receipt carries output for a proposal the plan rejects',[f['issue'] for f in a['runs'][0]['failures']])
 def test_cli_exit_codes(self):
  rid=self.run_job()
  def run():return subprocess.run([sys.executable,'pes_release.py','--db',str(self.path),'reconcile'],capture_output=True,text=True)
  ok=run();self.assertEqual(ok.returncode,0);self.assertEqual(json.loads(ok.stdout)['reconcile_status'],'pass')
  self.rewrite('attempts','ticket_id',f'{rid}:t:{self.steps(rid)[-1]}','result_json','999999')
  bad=run();self.assertEqual(bad.returncode,2);self.assertEqual(json.loads(bad.stdout)['reconcile_status'],'fail')
 def test_health_still_reports_ok_on_a_forged_database(self):
  """health audits structure, not values; that is why reconcile exists beside it."""
  rid=self.run_job();self.rewrite('attempts','ticket_id',f'{rid}:t:{self.steps(rid)[-1]}','result_json','999999')
  self.assertEqual(q.audit(self.c)['integrity'],'ok');self.assertEqual(ra.audit(self.c)['reconcile_status'],'fail')
if __name__=='__main__':unittest.main()

BAD='category,amount_cents\nFood, 42 \nTools,-2\n'
class RecoveryReconcileTests(Harness):
 """A recovery run is anchored by its append-only case, not by an intake review."""
 def recovered(self):
  rid=self.run_job(name='bad',text='Calculate net expenditure',source={'type':'expense.csv/v1','value':BAD},expect='failed')
  p=res.propose(self.c,rid);res.approve(self.c,p['case_id'],p['review_sha256'],'test operator')
  q.enqueue(self.c,'recovery',p['case_id']);out=q.work(self.path)
  self.assertEqual(out['receipt']['output'],{'result':40});return rid,p,out['receipt']['run']['run_id']
 def child(self,rid):return [r for r in ra.audit(self.c)['runs'] if r['run_id']==rid][0]

 def test_recovery_run_is_anchored_and_reconciles(self):
  parent,p,child=self.recovered();a=ra.audit(self.c)
  self.assertEqual(a['unanchored_runs'],[]);self.assertEqual(a['reconcile_status'],'pass')
  r=self.child(child);self.assertEqual(r['anchored_by'],'recovery');self.assertEqual(r['review_id'],p['case_id'])
  self.assertEqual(r['failures'],[]);self.assertEqual(r['not_rederivable'],[]);self.assertGreater(r['checks'],4)
  self.assertEqual(self.child(parent)['anchored_by'],'intake')
 def test_recovery_digest_anchors_its_event_and_approval(self):
  parent,p,child=self.recovered();r=self.child(child)
  self.assertEqual(r['plan_sha256'],p['review_sha256'])
  ev=json.loads(self.c.execute("SELECT data_json FROM events WHERE run_id=? AND event_type='recovery_reentry'",(child,)).fetchone()[0])
  self.assertEqual(r['plan_sha256'],ev['review_sha256'])
  self.assertEqual(r['plan_sha256'],self.c.execute('SELECT review_sha256 FROM recovery_approvals WHERE case_id=?',(p['case_id'],)).fetchone()[0])
 def test_forged_recovery_attempt_is_caught(self):
  parent,p,child=self.recovered();last=self.steps(child)[-1]
  self.rewrite('attempts','ticket_id',f'{child}:t:{last}','result_json','{"result": 999999}')
  a=ra.audit(self.c);self.assertEqual(a['reconcile_status'],'fail');self.assertEqual(a['failed_runs'],[child])
  self.assertIn('stored attempts does not equal the re-derived value',[f['issue'] for f in self.child(child)['failures']])
 def test_unexecuted_recovery_case_is_not_reported_as_a_run(self):
  rid=self.run_job(name='bad',text='Calculate net expenditure',source={'type':'expense.csv/v1','value':BAD},expect='failed')
  p=res.propose(self.c,rid);a=ra.audit(self.c)
  self.assertNotIn(p['diagnosis']['root_run_id']+'-x',[r['run_id'] for r in a['runs']])
  self.assertEqual([r['run_id'] for r in a['runs']],[rid]);self.assertEqual(a['unanchored_runs'],[])

class RegisteredReconcileTests(Harness):
 """A capability registered from a verified candidate re-derives through its registry."""
 def setUp(self):
  super().setUp();d.install(self.c);bridge.install(self.c);ir.install(self.c,repository=True)
  self.src=Path(self.tmp.name)/'repository.zip'
  with zipfile.ZipFile(self.src,'w') as z:z.writestr('maths.py','def double(x: int) -> int: return x*2\n')
 def ingest(self):
  ref=bridge.grant(self.c,'repository',self.src,'test operator')
  return self.queued('ingest','Map repository',{'source':ref},bridge.OUT)['run']['run_id']
 def operation(self):
  rows=mapping.map_run(self.c,self.ingest())
  spec={'inputs':{'x':{'type':'integer'}},'output':{'type':'integer'},'cases':[{'inputs':{'x':2},'expected':4},{'inputs':{'x':-3},'expected':-6}],'approved_by':'test operator','permission':'verification_only'}
  v=verify.verify(self.c,rows[0]['candidate_id'],spec)
  return reg.register(self.c,v['verification_id'],'test operator')

 def test_connector_step_is_incomplete_not_failed(self):
  rid=self.ingest();a=ra.audit(self.c)
  self.assertEqual(a['reconcile_status'],'incomplete');self.assertEqual(a['failed_runs'],[]);self.assertEqual(a['unanchored_runs'],[])
  r=[x for x in a['runs'] if x['run_id']==rid][0];self.assertEqual(r['failures'],[])
  self.assertIn('is not a pure local capability',r['not_rederivable'][0]['reason'])
 def test_registered_operation_rederives(self):
  op=self.operation()
  rid=self.queued('double','Double 21',{'x':{'type':op.ports['x'],'value':21}},op.output)['run']['run_id']
  r=[x for x in ra.audit(self.c)['runs'] if x['run_id']==rid][0]
  self.assertEqual(r['status'],'pass');self.assertEqual(r['not_rederivable'],[]);self.assertGreater(r['checks'],4)
 def test_forged_registered_attempt_is_caught(self):
  op=self.operation()
  rid=self.queued('double','Double 21',{'x':{'type':op.ports['x'],'value':21}},op.output)['run']['run_id']
  last=self.steps(rid)[-1];self.rewrite('attempts','ticket_id',f'{rid}:t:{last}','result_json','999999')
  a=ra.audit(self.c);self.assertEqual(a['reconcile_status'],'fail');self.assertEqual(a['failed_runs'],[rid])
 def test_dropped_registration_is_not_rederivable_not_failed(self):
  op=self.operation()
  rid=self.queued('double','Double 21',{'x':{'type':op.ports['x'],'value':21}},op.output)['run']['run_id']
  # The registry row is what makes the operation resolvable; without it the step is
  # unverifiable rather than wrong, exactly like a handler whose code has moved.
  self.c.execute('DROP TABLE registered_candidates');self.c.commit()
  a=ra.audit(self.c);self.assertEqual(a['failed_runs'],[])
  r=[x for x in a['runs'] if x['run_id']==rid][0];self.assertEqual(r['status'],'incomplete')
  self.assertIn('does not resolve',r['not_rederivable'][0]['reason'])

class LongRefusalTests(Harness):
 """A refusal longer than the ledger keeps must still reconcile as a rejection."""
 def week(self,pairs):
  """A week whose fixed events collide, so the refusal names one conflict per pair."""
  events=[]
  for n in range(pairs):
   # One clashing pair per resource, so the refusal names exactly `pairs` conflicts.
   events.append({'id':'morning-%03d'%n,'event_date':'2026-12-14','start_time':'09:00:00','end_time':'09:20:00','resource':'kevin-%03d'%n})
   events.append({'id':'clash-%03d'%n,'event_date':'2026-12-14','start_time':'09:10:00','end_time':'09:30:00','resource':'kevin-%03d'%n})
  return {'week_of':'2026-12-14','commitments':[],'fixed_events':events,
          'capacity':{'schedule_limit_minutes':60},'links':[],'card_states':{}}
 def rejected(self,pairs):
  req=self.week(pairs)
  r=self.queued('wk','Plan my week',
                {'request':{'type':'schedule.request/v1','value':req},
                 'plan':{'type':'schedule.plan/v1','value':[]}},
                'schedule.report/v1',expect='failed')
  rid=r['run']['run_id']
  stored=self.c.execute('SELECT description FROM failures WHERE run_id=?',(rid,)).fetchone()[0]
  full=len('; '.join(cap.schedule_errors(req,[])))+len('Schedule rejected: ')
  return rid,stored,full

 def test_short_refusal_reconciles(self):
  rid,stored,full=self.rejected(2)
  self.assertLess(full,nxt.MESSAGE_LIMIT)
  a=ra.audit(self.c);self.assertEqual(a['reconcile_status'],'pass');self.assertEqual(a['failed_runs'],[])
  self.assertEqual([x['step'] for x in a['runs'][0]['rejected_as_recorded']],['s1'])
 def test_refusal_longer_than_the_ledger_keeps_still_reconciles(self):
  # Reconcile compared the whole recomputed refusal against the piece of it the
  # ledger stores, so a correct rejection on a real week was reported as a mismatch.
  rid,stored,full=self.rejected(nxt.MESSAGE_LIMIT//50)   # enough pairs to overrun the limit
  self.assertGreater(full,nxt.MESSAGE_LIMIT)
  self.assertEqual(len(stored),nxt.MESSAGE_LIMIT)
  self.assertTrue(stored.endswith(nxt.TRUNCATED),stored[-40:])
  a=ra.audit(self.c)
  self.assertEqual(a['failed_runs'],[]);self.assertEqual(a['reconcile_status'],'pass')
  self.assertEqual([x['step'] for x in a['runs'][0]['rejected_as_recorded']],['s1'])
  self.assertEqual(a['runs'][0]['cancelled_as_recorded'],['s2'])
 def test_a_substituted_rejection_is_still_caught(self):
  rid,stored,full=self.rejected(nxt.MESSAGE_LIMIT//50)
  self.rewrite('failures','run_id',rid,'description','Schedule rejected: something else entirely')
  a=ra.audit(self.c);self.assertEqual(a['failed_runs'],[rid])
  self.assertIn('recorded rejection does not match the one the plan produces',
                [f['issue'] for f in a['runs'][0]['failures']])

class ConflictListTests(unittest.TestCase):
 """Every overlapping pair is named, not only the neighbouring ones."""
 def week(self,events):
  return {'week_of':'2026-12-14','commitments':[],'fixed_events':events,
          'capacity':{'schedule_limit_minutes':60},'links':[],'card_states':{}}
 def ev(self,eid,start,end,resource='kevin'):
  return {'id':eid,'event_date':'2026-12-14','start_time':start,'end_time':end,'resource':resource}
 def errors(self,events):
  return [e for e in cap.schedule_errors(self.week(events),[]) if 'resource overlap' in e]

 def test_a_long_event_colliding_past_its_neighbour_is_named(self):
  # long runs past short and into after; scanning neighbours alone never named
  # 'long and after', because short sits between them once sorted by start.
  errs=self.errors([self.ev('long','09:00:00','10:00:00'),
                    self.ev('short','09:10:00','09:20:00'),
                    self.ev('after','09:30:00','09:40:00')])
  self.assertEqual(errs,['resource overlap for kevin: fixed:long and fixed:after',
                         'resource overlap for kevin: fixed:long and fixed:short'])
 def test_every_pair_of_a_three_way_pileup_is_named(self):
  errs=self.errors([self.ev('a','09:00:00','09:40:00'),
                    self.ev('b','09:10:00','09:50:00'),
                    self.ev('c','09:20:00','10:00:00')])
  self.assertEqual(len(errs),3)
  self.assertEqual(errs,['resource overlap for kevin: fixed:a and fixed:b','resource overlap for kevin: fixed:a and fixed:c',
                         'resource overlap for kevin: fixed:b and fixed:c'])
 def test_touching_events_do_not_collide(self):
  self.assertEqual(self.errors([self.ev('a','09:00:00','09:30:00'),self.ev('b','09:30:00','10:00:00')]),[])
 def test_other_resources_are_not_compared(self):
  self.assertEqual(self.errors([self.ev('a','09:00:00','10:00:00','kevin'),
                                self.ev('b','09:10:00','09:20:00','someone-else')]),[])
 def test_the_scan_agrees_with_an_independent_full_comparison(self):
  """Settles that the sweep's early stop drops nothing: compare it against every pair."""
  import datetime as dt, itertools, random
  rnd=random.Random(20261212)
  for trial in range(200):
   events=[]
   for n in range(rnd.randint(2,9)):
    start=rnd.randrange(9*60,16*60); span=rnd.choice((10,15,30,45,60,90))
    events.append(self.ev('e%d'%n,'%02d:%02d:00'%divmod(start,60),'%02d:%02d:00'%divmod(start+span,60)))
   got=set(self.errors(events))
   want=set()
   for x,y in itertools.combinations(events,2):
    s1,e1=x['start_time'],x['end_time']; s2,e2=y['start_time'],y['end_time']
    if s1<e2 and s2<e1:
     first,second=sorted(((s1,e1,x['id']),(s2,e2,y['id'])))
     want.add('resource overlap for kevin: fixed:%s and fixed:%s'%(first[2],second[2]))
   self.assertEqual(got,want,'trial %d: %s'%(trial,events))


class FreeBusyTests(unittest.TestCase):
 """A fixed event claims its resource only when it blocks time.

 The calendar already distinguishes a booking from a block kept free. PES reads
 that distinction instead of treating every event as a hard claim, which is what
 made a task inside a work block read as a conflict with it.
 """
 def week(self,events,plan_capacity=600):
  return {'week_of':'2026-12-14','commitments':[{'id':'c1','planned_duration':30,'owner':'kevin'}],
          'fixed_events':events,'capacity':{'schedule_limit_minutes':plan_capacity},
          'links':[],'card_states':{}}
 def ev(self,eid,start,end,blocks=None,resource='kevin'):
  e={'id':eid,'event_date':'2026-12-14','start_time':start,'end_time':end,'resource':resource}
  if blocks is not None: e['blocks_time']=blocks
  return e
 def overlaps(self,events,plan=()):
  return [e for e in cap.schedule_errors(self.week(events),list(plan)) if 'resource overlap' in e]
 def block(self,start,end):
  return {'card_id':'c1','date':'2026-12-14','start':start,'end':end,'duration':30,'owner':'kevin'}

 def test_two_blocking_events_on_one_resource_collide(self):
  self.assertEqual(self.overlaps([self.ev('task','09:00:00','09:30:00',True),
                                  self.ev('meeting','09:10:00','09:40:00',True)]),
                   ['resource overlap for kevin: fixed:task and fixed:meeting'])
 def test_a_blocking_task_inside_a_free_block_is_not_a_conflict(self):
  # The real case: a 30-minute task sitting inside a work block the calendar
  # marks free. The block is there to be seen, not to be defended.
  self.assertEqual(self.overlaps([self.ev('work-1','08:25:00','09:55:00',False),
                                  self.ev('competitor-intel','08:25:00','08:55:00',True)]),[])
 def test_two_free_blocks_over_each_other_are_not_a_conflict(self):
  self.assertEqual(self.overlaps([self.ev('prep','19:10:00','19:25:00',False),
                                  self.ev('rest','19:10:00','19:45:00',False)]),[])
 def test_a_free_block_does_not_shield_two_bookings_inside_it(self):
  """Non-blocking is not a licence: the two real bookings still collide."""
  self.assertEqual(self.overlaps([self.ev('evening','19:00:00','21:00:00',False),
                                  self.ev('call','19:10:00','19:40:00',True),
                                  self.ev('pickup','19:30:00','20:00:00',True)]),
                   ['resource overlap for kevin: fixed:call and fixed:pickup'])
 def test_an_event_with_no_field_claims_exactly_as_before(self):
  """The field is optional, so every request written before it means what it did."""
  pair=lambda b:[self.ev('task','09:00:00','09:30:00',b),self.ev('meeting','09:10:00','09:40:00',b)]
  self.assertEqual(self.overlaps(pair(None)),self.overlaps(pair(True)))
  self.assertEqual(len(self.overlaps(pair(None))),1)
 def test_a_free_event_on_another_resource_changes_nothing(self):
  self.assertEqual(self.overlaps([self.ev('mine','09:00:00','09:30:00',True),
                                  self.ev('theirs','09:00:00','09:30:00',False,'sam')]),[])

 def test_a_planned_block_may_sit_across_a_free_event(self):
  """A placed commitment always claims; a free fixed event never does."""
  self.assertEqual(self.overlaps([self.ev('work-1','09:00:00','11:00:00',False)],
                                 [self.block('09:00:00','09:30:00')]),[])
 def test_a_planned_block_may_not_sit_across_a_booking(self):
  self.assertEqual(self.overlaps([self.ev('standup','09:00:00','11:00:00',True)],
                                 [self.block('09:00:00','09:30:00')]),
                   ['resource overlap for kevin: c1 and fixed:standup'])

 def test_the_verifier_reaches_the_same_answer_by_its_own_route(self):
  """check_schedule re-derives the week; it must agree about what claims time."""
  plan=[self.block('09:00:00','09:30:00')]
  free=self.week([self.ev('work-1','09:00:00','11:00:00',False)])
  busy=self.week([self.ev('standup','09:00:00','11:00:00',True)])
  report={'week_of':'2026-12-14','blocks':plan,'card_count':1,'scheduled_minutes':30,
          'schedule_limit_minutes':600}
  self.assertTrue(cap.check_schedule({'plan':plan,'request':free},report))
  self.assertFalse(cap.check_schedule({'plan':plan,'request':busy},report))

 def test_the_request_type_takes_a_boolean_and_refuses_anything_else(self):
  cap.validate(self.week([self.ev('a','09:00:00','09:30:00',False)]),cap.TYPES['schedule.request/v1'][1])
  cap.validate(self.week([self.ev('a','09:00:00','09:30:00')]),cap.TYPES['schedule.request/v1'][1])
  with self.assertRaises(Exception):
   cap.validate(self.week([self.ev('a','09:00:00','09:30:00','free')]),cap.TYPES['schedule.request/v1'][1])
