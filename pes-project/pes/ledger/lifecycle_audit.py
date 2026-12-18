"""Reject incomplete terminal records. Preserve historical receipts after recovery."""
from . import pes
from .ingestion import require

def check(c,run):
    r=c.execute('SELECT status FROM runs WHERE run_id=?',(run,)).fetchone()
    require(r and r[0] in ('completed','failed','cancelled'),'Terminal state required')
    for table in ('intake_messages','intents','events'):
        require(c.execute(f'SELECT 1 FROM {table} WHERE run_id=?',(run,)).fetchone(),'Missing lifecycle record: '+table)
    require(c.execute('SELECT 1 FROM validations JOIN intents USING(intent_id) WHERE run_id=?',(run,)).fetchone(),'Missing validation')
    if r[0]=='completed':
        for table in ('plans','tickets','run_context','prerequisites','run_outputs'):
            require(c.execute(f'SELECT 1 FROM {table} WHERE run_id=?',(run,)).fetchone(),'Missing lifecycle record: '+table)
        for t in c.execute('SELECT * FROM tickets WHERE run_id=?',(run,)):
            tid=t['ticket_id']
            require(t['current_state']=='completed','Incomplete ticket')
            require(c.execute('SELECT 1 FROM work_items w JOIN process_nodes n ON n.work_id=w.work_id WHERE w.work_id=? AND n.node_id=?',(t['work_id'],t['process_node_id'])).fetchone(),'Missing work/process relationship')
            require(c.execute("""SELECT 1 FROM attempts a JOIN assignments x USING(assignment_id)
                JOIN evidence e USING(attempt_id) JOIN proof_checks p ON p.attempt_id=a.attempt_id AND p.evidence_id=e.evidence_id
                WHERE a.ticket_id=? AND x.ticket_id=a.ticket_id AND p.result='pass' AND a.status='succeeded'""",(tid,)).fetchone(),'Missing execution or proof evidence')
            require(c.execute("SELECT 1 FROM state_updates s JOIN events e USING(event_id) WHERE s.target_id=? AND s.field_name='accepted_output' AND e.run_id=?",(tid,run)).fetchone(),'Missing accepted state')
            require(c.execute("SELECT 1 FROM state_transitions WHERE machine='ticket' AND object_ref=? AND to_state='completed'",(tid,)).fetchone(),'Missing completion event')
    elif r[0]=='failed':
        require(c.execute('SELECT 1 FROM failures WHERE run_id=?',(run,)).fetchone() or c.execute("SELECT 1 FROM validations JOIN intents USING(intent_id) WHERE run_id=? AND result='fail'",(run,)).fetchone(),'Missing failure evidence')
    return True
