import datetime

from pes.engine.time_engine import schedule_limit_minutes

#: A card is high-stakes above this priority. The Ready, Blocked and
#: separation-of-duties gates all read the same threshold, so raising or
#: lowering it moves every one of them together.
HIGH_PRIORITY = 80


def is_high_stakes(card):
    """True when a card carries enough weight to demand the stricter gates."""
    return card["priority"] >= HIGH_PRIORITY or card["risk_level"] == "High"


def guard_ready(conn, card):
    required = ['current_state_desc', 'desired_state_desc', 'proof_of_completion', 'next_physical_action']
    for f in required:
        if not card[f] or not str(card[f]).strip():
            raise ValueError(f"Ready gate failed: {f} is empty")
    if is_high_stakes(card):
        if not card["fallback_action"] or not str(card["fallback_action"]).strip():
            raise ValueError("Ready gate failed: fallback_action is required for high-priority or high-risk work")

def guard_schedule(conn, card):
    if not card['proof_of_completion'] or not str(card['proof_of_completion']).strip():
        raise ValueError("proof_of_completion is empty")
    if not card['planned_date']:
        raise ValueError("planned_date not set")

    duration = card['planned_duration']
    if not isinstance(duration, int) or duration <= 0:
        raise ValueError("planned_duration must be a positive integer")

    planned_date = datetime.date.fromisoformat(card['planned_date'])
    week_monday = planned_date - datetime.timedelta(days=planned_date.weekday())
    cap = conn.execute("SELECT * FROM capacity WHERE week_of = ?", (week_monday.isoformat(),)).fetchone()
    if not cap:
        raise ValueError(f"Capacity not set for week {week_monday}. Use 'pes capacity set'")

    week_end = week_monday + datetime.timedelta(days=6)
    rows = conn.execute("""
        SELECT planned_duration FROM commitments
        WHERE schedule_status = 'scheduled'
          AND planned_date BETWEEN ? AND ?
    """, (week_monday.isoformat(), week_end.isoformat())).fetchall()
    total_minutes = sum(r['planned_duration'] for r in rows if r['planned_duration'] is not None)
    # Whole minutes, not float hours: dividing by 60 and comparing reals refused a
    # different minute than the solver and the bridge did.
    wanted = total_minutes + duration
    limit = schedule_limit_minutes(cap['schedule_limit'])
    if wanted > limit:
        raise ValueError(
            f"Weekly limit {cap['schedule_limit']}h ({limit} min) exceeded ({wanted} min)")

    _guard_dependencies(conn, card['id'])

def guard_active(conn, card):
    _guard_dependencies(conn, card['id'])
    active = conn.execute("SELECT id FROM commitments WHERE state = 'Active' AND id != ?", (card['id'],)).fetchone()
    if active:
        raise ValueError(f"Another card ({active['id']}) is already Active")

def guard_completed(kwargs):
    if not kwargs.get("result") or not str(kwargs["result"]).strip():
        raise ValueError("Completed gate failed: result is required")
    if not kwargs.get("actual_end"):
        raise ValueError("Completed gate failed: actual_end is required")

def guard_paused(kwargs):
    if not kwargs.get("actual_end"):
        raise ValueError("Paused gate failed: actual_end is required")
    if not kwargs.get("what_happened"):
        raise ValueError("Paused gate failed: what_happened is required")
    if not kwargs.get("next_physical_action"):
        raise ValueError("Paused gate failed: next_physical_action is required")

def _guard_dependencies(conn, card_id):
    blockers = conn.execute("""
        SELECT l.from_id, c.state FROM links l
        JOIN commitments c ON c.id = l.from_id
        WHERE l.to_id = ? AND l.link_type IN ('blocks', 'requires')
    """, (card_id,)).fetchall()
    unfinished = [b['from_id'] for b in blockers if b['state'] not in ('Verified', 'Done')]
    if unfinished:
        raise ValueError(f"Dependencies not met. Waiting on: {', '.join(unfinished)}")

def guard_no_dependent_regression(conn, card_id, new_state):
    if new_state in ('Verified', 'Done'):
        return
    dependents = conn.execute("""
        SELECT to_id, state FROM links
        JOIN commitments ON commitments.id = links.to_id
        WHERE links.from_id = ? AND links.link_type IN ('blocks', 'requires')
          AND commitments.state IN ('Scheduled', 'Active')
    """, (card_id,)).fetchall()
    if dependents:
        dep_ids = [d['to_id'] for d in dependents]
        raise ValueError(f"Cannot move {card_id} to {new_state}: cards {', '.join(dep_ids)} depend on it and are Scheduled/Active. Reschedule or cancel them first.")

def guard_block(conn, kwargs):
    if not kwargs.get('block_reason'):
        raise ValueError("block_reason required")
    if not kwargs.get('review_date'):
        raise ValueError("review_date required")
    if not kwargs.get('waiting_for'):
        raise ValueError("waiting_for required")
    card = kwargs.get("card")
    if card and is_high_stakes(card):
        if not kwargs.get("fallback_action"):
            raise ValueError("fallback_action required for high-priority or high-risk blocked work")

def guard_completion(conn, card):
    result = card["result"]
    proof_location = card["proof_location"]

    if not result or not str(result).strip():
        raise ValueError("Completion gate failed: result is missing")
    if not proof_location or not str(proof_location).strip():
        raise ValueError("Completion gate failed: proof_location is missing")

    gate_passed = (
        card["desired_result_made"]
        and card["proof_exists"]
        and card["proof_stored"]
        and not card["required_action_remains"]
    )
    if not gate_passed:
        raise ValueError("Completion gate failed: verify facts are not valid")


def guard_separation_of_duties(conn, card, verified_by=None, self_verify_reason=None):
    """The owner of high-stakes work may not quietly certify it themselves.

    Low-stakes work is untouched: the gate engages only for a card that is
    high-priority or high-risk, the same threshold ``guard_ready`` and
    ``guard_block`` already use to demand a fallback action.

    PES is run by one person, so a rule of the form "another human must sign
    off" would simply stop that person verifying their own important work.
    The control that survives contact with a single operator is a recorded
    exception: self-verification is permitted, but it must be deliberate and
    it must say why. The reason is written into ``proof_index`` beside the
    proof, so a week of quietly signing off on your own high-risk work is
    visible afterwards instead of indistinguishable from independent review.
    """
    if not is_high_stakes(card):
        return

    verifier = str(verified_by).strip() if verified_by else ""
    if not verifier:
        raise ValueError(
            f"Separation of duties: {card['id']} is high-priority or high-risk, "
            "so verification must name who certified it (verified_by)")

    owner = str(card["owner"]).strip() if card["owner"] else ""
    if verifier != owner:
        return

    reason = str(self_verify_reason).strip() if self_verify_reason else ""
    if not reason:
        raise ValueError(
            f"Separation of duties: {verifier} owns {card['id']} and cannot self-verify "
            "high-priority or high-risk work without a recorded reason "
            "(self_verify_reason), which is kept with the proof")
