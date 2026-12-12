"""Re-derive completed runs from their append-only plan and compare every stored copy.

The plan is the anchor. intake_plan_reviews is append-only and carries the plan with
its inputs inline, the append-only intake_received event carries that plan's digest,
and intake_approvals binds the same digest. Every local capability is pure and pinned
by implementation_sha256, so each value downstream of the plan can be recomputed and
checked against what the mutable tables hold. Nothing here writes to the database and
nothing here invokes a connector; a step whose operation is not a pure local capability
is reported as not re-derivable rather than as a failure.
"""
import json
import pes, capabilities as cap

SCOPE = ('Recomputes pure local capabilities from the approved plan and compares stored '
         'attempts, evidence, output artifacts and receipts. Runs with no stored plan '
         'cannot be re-derived and are listed separately, not counted as passing.')


def _steps(plan):
    return {s['id']: s for s in plan.get('steps') or []}


def _ready(bindings, derived, skipped):
    """A step is ready once every upstream step it binds has been settled."""
    upstream = [b['step'] for b in bindings.values() if 'step' in b]
    if any(s in skipped for s in upstream):
        return 'skip'
    return 'go' if all(s in derived for s in upstream) else 'wait'


def _derive(c, run_id, plan, fail):
    """Recompute each step of the plan. Returns (values by step, steps not re-derivable)."""
    inputs = {k: v['value'] for k, v in (plan.get('inputs') or {}).items() if 'value' in v}
    steps = _steps(plan)
    derived, skipped, pending, checks = {}, {}, list(steps), 0
    while pending:
        moved = False
        for sid in list(pending):
            step = steps[sid]
            bindings = step.get('bindings') or {}
            state = _ready(bindings, derived, skipped)
            if state == 'wait':
                continue
            pending.remove(sid)
            moved = True
            operation = cap.CAPS.get(step.get('operation'))
            if state == 'skip':
                skipped[sid] = 'depends on a step that is not re-derivable'
                continue
            if operation is None:
                skipped[sid] = 'operation %s is not a pure local capability' % step.get('operation')
                continue
            missing = [b['input'] for b in bindings.values() if 'input' in b and b['input'] not in inputs]
            if missing:
                skipped[sid] = 'plan does not carry input %s inline' % ','.join(sorted(missing))
                continue
            ticket_id = '%s:t:%s' % (run_id, sid)
            row = c.execute('SELECT requirements_json FROM tickets WHERE ticket_id=?', (ticket_id,)).fetchone()
            if row:
                checks += 1
                pinned = json.loads(row['requirements_json']).get('implementation_sha256')
                if pinned != operation.fingerprint():
                    fail(sid, 'handler code does not match the fingerprint the ticket pinned',
                         {'pinned': pinned, 'actual': operation.fingerprint()})
                    skipped[sid] = 'handler code changed since the ticket was issued'
                    continue
            arguments = {port: (inputs[b['input']] if 'input' in b else derived[b['step']])
                         for port, b in bindings.items()}
            try:
                value = operation.handler(arguments)
            except Exception as exc:
                fail(sid, 'step does not re-derive from the plan', {'error': '%s: %s' % (type(exc).__name__, exc)})
                skipped[sid] = 'handler raised'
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
                skipped[sid] = 'plan graph does not resolve'
            break
    return derived, skipped, checks


def _run(c, review_id, run_id):
    failures = []

    def fail(where, issue, detail=None):
        failures.append(dict({'step': where, 'issue': issue}, **(detail or {})))

    checks = 0
    review = c.execute('SELECT plan_json FROM intake_plan_reviews WHERE review_id=?', (review_id,)).fetchone()
    plan = json.loads(review['plan_json'])
    plan_sha256 = pes.digest(pes.json_text(plan))
    event = c.execute("SELECT data_json FROM events WHERE run_id=? AND event_type='intake_received'",
                      (run_id,)).fetchone()
    checks += 1
    if not event:
        fail(None, 'no intake_received event for this run')
    elif json.loads(event['data_json']).get('fingerprint') != plan_sha256:
        fail(None, 'append-only intake event does not carry this plan',
             {'event': json.loads(event['data_json']).get('fingerprint'), 'plan': plan_sha256})
    approval = c.execute('SELECT plan_sha256 FROM intake_approvals WHERE review_id=?', (review_id,)).fetchone()
    checks += 1
    if not approval:
        fail(None, 'no approval recorded for this review')
    elif approval['plan_sha256'] != plan_sha256:
        fail(None, 'approval binds a different plan',
             {'approved': approval['plan_sha256'], 'plan': plan_sha256})

    derived, skipped, step_checks = _derive(c, run_id, plan, fail)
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
        if not skipped:
            checks += 1
            if json.loads(receipt).get('output') != expected:
                fail(None, 'receipt output does not equal the re-derived value',
                     {'stored': json.loads(receipt).get('output'), 'rederived': expected})
    return {'run_id': run_id, 'review_id': review_id, 'plan_sha256': plan_sha256, 'checks': checks,
            'failures': failures, 'not_rederivable': [{'step': k, 'reason': v} for k, v in sorted(skipped.items())],
            'status': 'fail' if failures else ('incomplete' if skipped else 'pass')}


def audit(c):
    linked = {r['run_id']: r['review_id'] for r in
              c.execute('SELECT review_id,run_id FROM intake_run_links ORDER BY review_id')}
    runs = [_run(c, linked[r], r) for r in sorted(linked)]
    unanchored = [r[0] for r in c.execute('SELECT run_id FROM runs WHERE run_id NOT IN '
                                          '(SELECT run_id FROM intake_run_links) ORDER BY run_id')]
    failed = [r['run_id'] for r in runs if r['status'] == 'fail']
    if failed:
        status = 'fail'
    elif runs:
        status = 'pass' if all(r['status'] == 'pass' for r in runs) else 'incomplete'
    else:
        status = 'not_applicable'
    return {'runs': runs, 'reconcile_status': status, 'failed_runs': failed,
            'unanchored_runs': unanchored, 'scope': SCOPE}
