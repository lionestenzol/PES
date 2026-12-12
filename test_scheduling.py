"""Scoped tests for schedule.check/v1 and schedule.render/v1."""
import json, subprocess, sys, tempfile, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import capabilities as cap

REQUEST = {
    'week_of': '2026-12-14',
    'commitments': [{'id': 'a', 'planned_duration': 120, 'owner': 'me'},
                    {'id': 'b', 'planned_duration': 60, 'owner': 'me'},
                    {'id': 'c', 'planned_duration': 60, 'owner': 'me', 'deadline': '2026-12-15T17:00'}],
    'fixed_events': [{'id': 'standup', 'event_date': '2026-12-15', 'start_time': '12:00',
                      'end_time': '12:30', 'resource': 'me'}],
    'capacity': {'schedule_limit_minutes': 300},
    'links': [{'from_id': 'a', 'to_id': 'b', 'link_type': 'requires'},
              {'from_id': 'a', 'to_id': 'c', 'link_type': 'excludes'}],
    'card_states': {}}

def blk(cid, date, start, end, duration, owner='me'):
    return {'card_id': cid, 'date': date, 'start': start, 'end': end, 'duration': duration, 'owner': owner}

GOOD = [blk('a', '2026-12-15', '09:00', '11:00', 120), blk('b', '2026-12-15', '13:00', '14:00', 60)]


class Feasibility(unittest.TestCase):
    def reject(self, plan, fragment):
        errors = cap.schedule_errors(REQUEST, plan)
        self.assertTrue(errors, 'expected rejection')
        self.assertTrue(any(fragment in e for e in errors), f'{fragment!r} not in {errors}')
        with self.assertRaises(cap.ContractError):
            cap.schedule_check({'request': REQUEST, 'plan': plan})

    def test_valid_plan_is_accepted_and_verified(self):
        a = {'request': REQUEST, 'plan': GOOD}
        self.assertEqual(cap.schedule_errors(REQUEST, GOOD), [])
        out = cap.schedule_check(a)
        cap.validate(out, cap.TYPES['schedule.validated/v1'][1])
        self.assertEqual(out['scheduled_minutes'], 180)
        self.assertEqual(out['card_count'], 2)
        self.assertIs(cap.check_schedule(a, out), True)

    def test_overlapping_blocks(self):
        self.reject([blk('a', '2026-12-15', '09:00', '11:00', 120), blk('b', '2026-12-15', '10:30', '11:30', 60)],
                    'resource overlap')

    def test_collision_with_fixed_event(self):
        self.reject([blk('a', '2026-12-15', '11:00', '13:00', 120)], 'fixed:standup')

    def test_capacity_limit(self):
        """A plan valid in every other respect still fails on the weekly limit."""
        tight = dict(REQUEST, capacity={'schedule_limit_minutes': 150})
        self.assertEqual(cap.schedule_errors(REQUEST, GOOD), [])
        errors = cap.schedule_errors(tight, GOOD)
        self.assertEqual(errors, ['proposal exceeds PES schedule limit'])
        with self.assertRaises(cap.ContractError):
            cap.schedule_check({'request': tight, 'plan': GOOD})

    def test_dependency_order(self):
        self.reject([blk('b', '2026-12-15', '09:00', '10:00', 60), blk('a', '2026-12-15', '10:00', '12:00', 120)],
                    'dependency order violated')

    def test_unmet_dependency(self):
        self.reject([blk('b', '2026-12-15', '09:00', '10:00', 60)], 'unmet dependency')

    def test_satisfied_dependency_outside_the_week_is_allowed(self):
        request = dict(REQUEST, card_states={'a': 'Done'})
        self.assertEqual(cap.schedule_errors(request, [blk('b', '2026-12-15', '09:00', '10:00', 60)]), [])

    def test_excluded_pair(self):
        self.reject([blk('a', '2026-12-15', '09:00', '11:00', 120), blk('c', '2026-12-15', '13:00', '14:00', 60)],
                    'excluded cards both scheduled')

    def test_outside_working_hours(self):
        self.reject([blk('a', '2026-12-15', '07:00', '09:00', 120)], 'outside working hours')

    def test_outside_working_week(self):
        self.reject([blk('a', '2026-12-19', '09:00', '11:00', 120)], 'outside working week')

    def test_duration_disagrees_with_card(self):
        self.reject([blk('a', '2026-12-15', '09:00', '09:30', 30)], 'duration is invalid')

    def test_duration_disagrees_with_its_own_span(self):
        self.reject([blk('a', '2026-12-15', '09:00', '11:00', 60)], 'duration is invalid')

    def test_unknown_card(self):
        self.reject([blk('ghost', '2026-12-15', '09:00', '10:00', 60)], 'unknown proposed card')

    def test_duplicate_card(self):
        self.reject([blk('a', '2026-12-15', '09:00', '11:00', 120), blk('a', '2026-12-16', '09:00', '11:00', 120)],
                    'duplicate proposed card')

    def test_hard_deadline(self):
        self.reject([blk('c', '2026-12-16', '13:00', '14:00', 60)], 'ends after hard limit')


class VerifierIndependence(unittest.TestCase):
    """The verifier must reject a forged output even when the plan itself is valid."""
    def setUp(self):
        self.a = {'request': REQUEST, 'plan': GOOD}
        self.out = cap.schedule_check(self.a)

    def test_untouched_output_passes(self):
        self.assertIs(cap.check_schedule(self.a, self.out), True)

    def test_forged_minutes(self):
        self.assertFalse(cap.check_schedule(self.a, dict(self.out, scheduled_minutes=999)))

    def test_forged_limit(self):
        self.assertFalse(cap.check_schedule(self.a, dict(self.out, schedule_limit_minutes=10)))

    def test_dropped_block(self):
        self.assertFalse(cap.check_schedule(self.a, dict(self.out, blocks=GOOD[:1])))

    def test_forged_week(self):
        self.assertFalse(cap.check_schedule(self.a, dict(self.out, week_of='2026-01-05')))


class Rendering(unittest.TestCase):
    def test_render_and_verify(self):
        out = cap.schedule_check({'request': REQUEST, 'plan': GOOD})
        a = {'validated': out}
        text = cap.schedule_render(a)
        cap.validate(text, cap.TYPES['schedule.report/v1'][1])
        self.assertIn('Week of 2026-12-14', text)
        self.assertIn('Scheduled: 180 of 300 minutes', text)
        self.assertIs(cap.check_schedule_report(a, text), True)

    def test_verifier_rejects_altered_text(self):
        out = cap.schedule_check({'request': REQUEST, 'plan': GOOD})
        a = {'validated': out}
        self.assertFalse(cap.check_schedule_report(a, cap.schedule_render(a).replace('180', '20')))


class Registration(unittest.TestCase):
    def test_capabilities_are_registered_and_resolve(self):
        with tempfile.TemporaryDirectory() as d:
            db = Path(d) / 'pes.db'
            cp = subprocess.run([sys.executable, str(HERE / 'pes_release.py'), '--db', str(db), 'init'],
                                cwd=HERE, capture_output=True, text=True)
            self.assertEqual(cp.returncode, 0, cp.stderr)
            import sqlite3
            c = sqlite3.connect(f'file:{db}?mode=ro', uri=True)
            c.row_factory = sqlite3.Row
            try:
                for op in ('schedule.check/v1', 'schedule.render/v1'):
                    row = c.execute('SELECT deterministic FROM operations WHERE operation_id=?', (op,)).fetchone()
                    self.assertIsNotNone(row, op + ' not registered')
                    self.assertEqual(row['deterministic'], 1)
                    contract = c.execute('SELECT verification_status FROM capability_contracts WHERE operation_id=?',
                                         (op,)).fetchone()
                    self.assertEqual(contract['verification_status'], 'verified')
                    cap.resolve(c, op)
            finally:
                c.close()


if __name__ == '__main__':
    unittest.main()
