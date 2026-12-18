"""Re-derive completed runs from their append-only plan and compare every stored copy.

The plan is the anchor. intake_plan_reviews is append-only and carries the plan with
its inputs inline, the append-only intake_received event carries that plan's digest,
and intake_approvals binds the same digest. Every local capability is pure and pinned
by implementation_sha256, so each value downstream of the plan can be recomputed and
checked against what the mutable tables hold. Nothing here writes to the database and
nothing here invokes a connector; a step whose operation is not a pure local capability
is reported as not re-derivable rather than as a failure, and so is a step whose handler
code has changed since its ticket pinned it.

A recovery run is anchored the same way: recovery_cases is append-only and carries the
corrected plan with the digest of the whole reviewed case, the append-only recovery_reentry
event carries that digest, and recovery_approvals binds it. An operation registered from a
verified candidate is re-derivable too, through the registry that pinned it.

A rejected proposal is a recorded outcome, not a disagreement. When a handler refuses
the plan, the recorded rejection is checked against the one re-derivation produces, and
the steps the run cancelled behind it are checked for being cancelled. A stored attempt
that records success for work the plan cannot produce is therefore a failure, and so is
a stored attempt that records a rejection the plan does not produce.
"""
import json
from . import pes; from . import pes_next as nxt; from . import capabilities as cap; from . import intelligence as intel; from . import registered_candidates as reg

SCOPE = ('Recomputes pure local capabilities from the approved plan and compares stored '
         'attempts, evidence, output artifacts, receipts and recorded rejections. Runs with '
         'no stored plan cannot be re-derived and are listed separately, not counted as passing.')


def _operation(c, op_id):
    """The pure local capability behind a step, built in or registered from a candidate."""
    if op_id in cap.CAPS:
        return cap.CAPS[op_id], None
    if not isinstance(op_id, str) or not op_id.startswith(reg.PREFIX):
        return None, 'operation %s is not a pure local capability' % op_id
    try:
        return reg.resolve(c, op_id), None
    except Exception as exc:
        # A registered operation re-derives only while the registry still resolves it
        # and the pinned source it was verified against is still readable.
        return None, 'registered operation %s does not resolve: %s' % (op_id, exc)


def _recorded(c, ticket_id):
    """What the run recorded for this ticket: (attempt status, the message it kept)."""
    attempt = c.execute('SELECT status,stderr FROM attempts WHERE ticket_id=?', (ticket_id,)).fetchone()
    failure = c.execute('SELECT description FROM failures WHERE affected_ticket_id=?', (ticket_id,)).fetchone()
    if attempt is None:
        return None, None
    return attempt['status'], (failure['description'] if failure else attempt['stderr'])


def _ready(bindings, derived, unknown, stopped):
    """Settle a step once every upstream step it binds has been settled."""
    upstream = [b['step'] for b in bindings.values() if 'step' in b]
    if any(s in unknown for s in upstream):
        return 'unknown'
    if any(s in stopped for s in upstream):
        return 'stopped'
    return 'go' if all(s in derived for s in upstream) else 'wait'


def _derive(c, run_id, plan, fail):
    """Recompute each step of the plan. Returns values, unknowns, rejections,
    cancellations and steps whose handler code has moved since the ticket was issued."""
    inputs = {k: v['value'] for k, v in (plan.get('inputs') or {}).items() if 'value' in v}
    steps = {s['id']: s for s in plan.get('steps') or []}
    derived, unknown, rejected, cancelled, code_moved = {}, {}, {}, {}, {}
    pending, checks = list(steps), 0
    while pending:
        moved = False
        for sid in list(pending):
            step = steps[sid]
            bindings = step.get('bindings') or {}
            state = _ready(bindings, derived, unknown, rejected | cancelled)
            if state == 'wait':
                continue
            pending.remove(sid)
            moved = True
            ticket_id = '%s:t:%s' % (run_id, sid)
            if state == 'unknown':
                unknown[sid] = 'depends on a step that is not re-derivable'
                continue
            if state == 'stopped':
                # The run should have cancelled this step behind the one that was rejected.
                recorded_state = c.execute('SELECT current_state FROM tickets WHERE ticket_id=?',
                                           (ticket_id,)).fetchone()
                if recorded_state is not None:
                    checks += 1
                    if recorded_state['current_state'] != 'cancelled':
                        fail(sid, 'step records state %r behind a rejected step, not cancelled'
                             % recorded_state['current_state'])
                cancelled[sid] = 'cancelled behind a rejected step, as recorded'
                continue
            operation, why = _operation(c, step.get('operation'))
            if operation is None:
                unknown[sid] = why
                continue
            missing = [b['input'] for b in bindings.values() if 'input' in b and b['input'] not in inputs]
            if missing:
                unknown[sid] = 'plan does not carry input %s inline' % ','.join(sorted(missing))
                continue
            row = c.execute('SELECT requirements_json FROM tickets WHERE ticket_id=?', (ticket_id,)).fetchone()
            if row:
                checks += 1
                pinned = json.loads(row['requirements_json']).get('implementation_sha256')
                if pinned != operation.fingerprint():
                    # tickets is append-only, so a pinned fingerprint cannot be rewritten: a
                    # mismatch means the module changed, which makes the step unverifiable
                    # rather than wrong. Kept out of failures so that fail keeps meaning
                    # 'the stored record disagrees with what the plan produces'.
                    code_moved[sid] = {'pinned': pinned, 'actual': operation.fingerprint()}
                    unknown[sid] = 'handler code changed since the ticket was issued'
                    continue
            arguments = {port: (inputs[b['input']] if 'input' in b else derived[b['step']])
                         for port, b in bindings.items()}
            status, message = _recorded(c, ticket_id)
            try:
                value = operation.handler(arguments)
            except Exception as exc:
                checks += 1
                refusal = str(exc)
                if status is None:
                    fail(sid, 'step does not re-derive from the plan and the run recorded no attempt',
                         {'rederived_refusal': refusal})
                    unknown[sid] = 'handler refused the plan'
                elif status != 'failed':
                    fail(sid, 'stored attempt records status %r for work the plan cannot produce' % status,
                         {'rederived_refusal': refusal, 'recorded': message})
                    unknown[sid] = 'handler refused the plan'
                # The ledger stores a long refusal cut and marked, so the recomputed one
                # goes through the same cut before comparing. Comparing the whole of a long
                # refusal against the stored piece of it reported a correct rejection as a
                # mismatch; the stored text must still be the recomputed one as far as it goes.
                elif not message or nxt.cut(refusal) not in message:
                    fail(sid, 'recorded rejection does not match the one the plan produces',
                         {'recorded': message, 'rederived_refusal': refusal})
                    unknown[sid] = 'handler refused the plan'
                else:
                    rejected[sid] = refusal
                continue
            if status == 'failed':
                checks += 1
                fail(sid, 'stored attempt records a rejection the plan does not produce',
                     {'recorded': message})
                unknown[sid] = 'recorded rejection does not re-derive'
                continue
            checks += 1
            if not operation.verifier(arguments, value):
                fail(sid, 're-derived output does not pass its own verifier', {'proof': operation.proof})
            for table, column, key in (('attempts', 'result_json', ticket_id),
                                       ('evidence', 'payload_json', '%s:attempt:%s' % (run_id, sid))):
                where = 'ticket_id' if table == 'attempts' else 'attempt_id'
                stored = c.execute('SELECT %s FROM %s WHERE %s=?' % (column, table, where), (key,)).fetchone()
                if stored is None or stored[0] is None:
                    continue
                checks += 1
                if json.loads(stored[0]) != value:
                    fail(sid, 'stored %s does not equal the re-derived value' % table,
                         {'stored': json.loads(stored[0]), 'rederived': value})
            derived[sid] = value
        if not moved:
            for sid in pending:
                fail(sid, 'plan graph does not resolve', {'unsettled': sorted(pending)})
                unknown[sid] = 'plan graph does not resolve'
            break
    return derived, unknown, rejected, cancelled, code_moved, checks


def _intake_anchor(c, review_id):
    plan = json.loads(c.execute('SELECT plan_json FROM intake_plan_reviews WHERE review_id=?',
                                (review_id,)).fetchone()['plan_json'])
    approval = c.execute('SELECT plan_sha256 FROM intake_approvals WHERE review_id=?',
                         (review_id,)).fetchone()
    return {'kind': 'intake', 'review_id': review_id, 'plan': plan,
            'sha256': pes.digest(pes.json_text(plan)), 'event': 'intake_received',
            'field': 'fingerprint', 'approval': approval and approval['plan_sha256'],
            'restated': None}


def _recovery_anchor(c, case_id):
    row = dict(c.execute('SELECT * FROM recovery_cases WHERE case_id=?', (case_id,)).fetchone())
    row.pop('created_at')
    sha = row.pop('review_sha256')
    for k in ('diagnosis', 'plan', 'revisions'):
        row[k] = json.loads(row.pop(k + '_json'))
    approval = c.execute('SELECT review_sha256 FROM recovery_approvals WHERE case_id=?',
                         (case_id,)).fetchone()
    # The recovery digest covers the whole reviewed case, not the plan alone, so it is
    # recomputed here the same way the engine does before it will re-enter a failed run.
    return {'kind': 'recovery', 'review_id': case_id, 'plan': row['plan'], 'sha256': sha,
            'event': 'recovery_reentry', 'field': 'review_sha256',
            'approval': approval and approval['review_sha256'],
            'restated': intel.fingerprint(row)}


def _run(c, anchor, run_id):
    failures = []

    def fail(where, issue, detail=None):
        failures.append(dict({'step': where, 'issue': issue}, **(detail or {})))

    checks = 0
    plan, plan_sha256 = anchor['plan'], anchor['sha256']
    if anchor['restated'] is not None:
        checks += 1
        if anchor['restated'] != plan_sha256:
            fail(None, 'reviewed case does not restate its own digest',
                 {'recomputed': anchor['restated'], 'stored': plan_sha256})
    event = c.execute('SELECT data_json FROM events WHERE run_id=? AND event_type=?',
                      (run_id, anchor['event'])).fetchone()
    checks += 1
    if not event:
        fail(None, 'no %s event for this run' % anchor['event'])
    elif json.loads(event['data_json']).get(anchor['field']) != plan_sha256:
        fail(None, 'append-only %s event does not carry this plan' % anchor['event'],
             {'event': json.loads(event['data_json']).get(anchor['field']), 'plan': plan_sha256})
    checks += 1
    if not anchor['approval']:
        fail(None, 'no approval recorded for this review')
    elif anchor['approval'] != plan_sha256:
        fail(None, 'approval binds a different plan',
             {'approved': anchor['approval'], 'plan': plan_sha256})

    derived, unknown, rejected, cancelled, code_moved, step_checks = _derive(c, run_id, plan, fail)
    checks += step_checks
    artifacts = {r['artifact_id']: r['content_json'] for r in
                 c.execute('SELECT artifact_id,content_json FROM artifacts WHERE artifact_id LIKE ?',
                           (run_id + ':%',))}
    expected = {}
    for name, out in (plan.get('outputs') or {}).items():
        if out.get('step') not in derived:
            continue
        expected[name] = derived[out['step']]
        stored = artifacts.get('%s:output-artifact:%s' % (run_id, name))
        if stored is None:
            continue
        checks += 1
        if json.loads(stored) != expected[name]:
            fail(out['step'], "output artifact '%s' does not equal the re-derived value" % name,
                 {'stored': json.loads(stored), 'rederived': expected[name]})
    receipt = artifacts.get(run_id + ':receipt')
    if receipt is not None:
        checks += 1
        if pes.digest(receipt) != c.execute('SELECT sha256 FROM artifacts WHERE artifact_id=?',
                                            (run_id + ':receipt',)).fetchone()[0]:
            fail(None, 'receipt does not match its own stored digest')
        output = json.loads(receipt).get('output')
        if rejected and not unknown:
            # A rejected proposal produces nothing, so the receipt must carry no output.
            checks += 1
            if output not in (None, {}):
                fail(None, 'receipt carries output for a proposal the plan rejects', {'stored': output})
        elif not unknown:
            checks += 1
            if output != expected:
                fail(None, 'receipt output does not equal the re-derived value',
                     {'stored': output, 'rederived': expected})
    status = 'fail' if failures else ('incomplete' if unknown else 'pass')
    return {'run_id': run_id, 'anchored_by': anchor['kind'], 'review_id': anchor['review_id'],
            'plan_sha256': plan_sha256, 'checks': checks,
            'failures': failures,
            'not_rederivable': [{'step': k, 'reason': v} for k, v in sorted(unknown.items())],
            'rejected_as_recorded': [{'step': k, 'refusal': v} for k, v in sorted(rejected.items())],
            'cancelled_as_recorded': sorted(cancelled),
            'handler_code_changed': [dict({'step': k}, **v) for k, v in sorted(code_moved.items())],
            'status': status}


def _anchors(c):
    """Every started run that carries an append-only plan, keyed by run id.

    A recovery case names its child run before that run exists, so a case that was
    proposed and never executed anchors nothing and is not reported as a run.
    """
    started = {r[0] for r in c.execute('SELECT run_id FROM runs')}
    found = {}
    for r in c.execute('SELECT review_id,run_id FROM intake_run_links ORDER BY review_id'):
        if r['run_id'] in started:
            found[r['run_id']] = _intake_anchor(c, r['review_id'])
    if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='recovery_cases'").fetchone():
        for r in c.execute('SELECT case_id,child_run_id FROM recovery_cases ORDER BY case_id'):
            if r['child_run_id'] in started:
                found[r['child_run_id']] = _recovery_anchor(c, r['case_id'])
    return found


def audit(c):
    anchored = _anchors(c)
    runs = [_run(c, anchored[r], r) for r in sorted(anchored)]
    unanchored = [r[0] for r in c.execute('SELECT run_id FROM runs ORDER BY run_id')
                  if r[0] not in anchored]
    failed = [r['run_id'] for r in runs if r['status'] == 'fail']
    if failed:
        status = 'fail'
    elif runs:
        status = 'pass' if all(r['status'] == 'pass' for r in runs) else 'incomplete'
    else:
        status = 'not_applicable'
    return {'runs': runs, 'reconcile_status': status, 'failed_runs': failed,
            'unanchored_runs': unanchored, 'scope': SCOPE}
