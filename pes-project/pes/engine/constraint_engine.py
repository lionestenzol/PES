import datetime
import sqlite3

from pes.engine.time_engine import schedule_limit_minutes

#: A card is high-stakes above this priority. The Ready, Blocked and
#: separation-of-duties gates all read the same threshold, so raising or
#: lowering it moves every one of them together.
HIGH_PRIORITY = 80

#: Every role a PES user may hold. Declared here, beside the gates that read
#: it, so the registry, its CLI and the separation-of-duties check cannot
#: disagree about which roles exist.
PES_ROLES = {"worker", "verifier", "operator", "model-author", "admin"}

#: Roles that may be assigned work. A verifier is deliberately absent: someone
#: whose job is to certify work should not also be handed it.
WORK_ROLES = {"worker", "admin"}

#: Roles that may certify finished work. A worker is deliberately absent, which
#: is the whole rule in one line: the hands do not check the hands. A
#: model-author writes capability models rather than reviewing commitments. An
#: admin is in both sets, so an admin who verifies their own work still owes a
#: recorded reason, exactly like anybody else.
VERIFY_ROLES = {"verifier", "operator", "admin"}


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

#: The states that satisfy a dependency. A blocker in one of these lets the work
#: it blocks proceed; anything else holds it. Declared here, beside the other
#: thresholds, because four paths ask this question and a fifth will.
FINISHED_STATES = ("Verified", "Done")

#: Link types that make one card wait for another. 'helps', 'produces' and
#: 'excludes' are relationships, not prerequisites, and do not hold work back.
BLOCKING_LINKS = ("blocks", "requires")


def unfinished_blockers(conn, card_id):
    """The cards that must finish before ``card_id`` may be scheduled or started.

    Returns their ids, in link order, or an empty list when nothing holds the
    card. It answers the question and does not refuse: each path needs a
    different shape of refusal — Path A raises, Path B raises a non-retryable
    ApplicationError, Path C returns a reason on its job result — and the rule
    is the same in all three. So the rule lives here once and each path shapes
    its own answer from the ids, the way they already share
    ``guard_separation_of_duties``.

    Read positionally rather than by column name so a connection opened without
    ``row_factory`` works too, as the paths do not agree on how they open the
    database.
    """
    marks = ",".join("?" for _ in BLOCKING_LINKS)
    rows = conn.execute(
        "SELECT l.from_id, c.state FROM links l "
        "JOIN commitments c ON c.id = l.from_id "
        f"WHERE l.to_id = ? AND l.link_type IN ({marks})",
        (card_id, *BLOCKING_LINKS),
    ).fetchall()
    return [row[0] for row in rows if row[1] not in FINISHED_STATES]


def _guard_dependencies(conn, card_id):
    unfinished = unfinished_blockers(conn, card_id)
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


def _verifier_standing(conn, user_id):
    """What PES has on file about the person named as verifier.

    Returns ``(role, active)`` when PES knows them and ``None`` when it does
    not. Not knowing them is not an error. Path A has no identity system of its
    own, a database written before the registry existed has no table to read,
    and the gate has to behave the same in both. An unknown name is therefore
    trusted exactly as it was before roles existed, and registering someone is
    what makes the claim checkable — which also means that registering a person
    as a worker is how you forbid them from certifying.

    Read positionally so a connection without ``row_factory`` works too: the
    gate is called from four paths and should not care how they opened the
    database.
    """
    if conn is None:
        return None
    try:
        row = conn.execute(
            "SELECT role, active FROM pes_users WHERE user_id = ?", (user_id,)
        ).fetchone()
    except sqlite3.Error:
        return None
    if row is None:
        return None
    return row[0], bool(row[1])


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

    standing = _verifier_standing(conn, verifier)
    if standing is not None:
        role, active = standing
        if not active:
            raise ValueError(
                f"Separation of duties: {verifier} is not an active PES user and "
                f"cannot certify {card['id']}")
        if role not in VERIFY_ROLES:
            raise ValueError(
                f"Separation of duties: {verifier} is registered as {role}, a role "
                f"that does not certify work, so cannot verify {card['id']}; the "
                f"certifying roles are {', '.join(sorted(VERIFY_ROLES))} "
                f"(pes user add {verifier} --role verifier)")

    owner = str(card["owner"]).strip() if card["owner"] else ""
    if verifier != owner:
        return

    reason = str(self_verify_reason).strip() if self_verify_reason else ""
    if not reason:
        raise ValueError(
            f"Separation of duties: {verifier} owns {card['id']} and cannot self-verify "
            "high-priority or high-risk work without a recorded reason "
            "(self_verify_reason), which is kept with the proof")


#: One verification, one row, never overwritten. ``proof_index`` answers "who
#: certified this card" and is what ``pes proof`` reads; this is the trail
#: behind that answer. A card verified twice keeps both names instead of losing
#: the first, which is what the separation-of-duties gate above is for: a week
#: of quietly signing off on your own high-risk work is only visible afterwards
#: if the earlier signature is still there.
#:
#: No foreign key, deliberately. ``commitments`` cascades its deletes, so a
#: trail that referenced it would disappear with the card it is evidence about.
PROOF_HISTORY_DDL = """
    CREATE TABLE IF NOT EXISTS proof_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        card_id TEXT NOT NULL,
        result TEXT NOT NULL,
        proof_location TEXT NOT NULL,
        verified_at TEXT NOT NULL,
        verified_by TEXT,
        self_verify_reason TEXT,
        recorded_by TEXT NOT NULL
    )
"""


def refresh_verification(conn, card_id, result, proof_location, verified_at,
                         *, verified_by=None, self_verify_reason=None):
    """Bring ``proof_index`` up to date without claiming a new verification.

    This is for a projection or a rebuild catching up with a verification that
    already happened and was already recorded. It writes the current answer and
    nothing else, because the trail counts certifications, not the number of
    times a path replayed one.

    Declared here with ``record_verification`` so that no path writes this
    upsert out for itself — four of them did, and all four overwrote the row.
    """
    conn.execute(
        "INSERT INTO proof_index (card_id, result, proof_location, verified, verified_at, "
        "verified_by, self_verify_reason) VALUES (?, ?, ?, 1, ?, ?, ?) "
        "ON CONFLICT(card_id) DO UPDATE SET result=excluded.result, "
        "proof_location=excluded.proof_location, verified=1, verified_at=excluded.verified_at, "
        "verified_by=excluded.verified_by, self_verify_reason=excluded.self_verify_reason",
        (card_id, result, proof_location, verified_at, verified_by, self_verify_reason),
    )


def record_verification(conn, card_id, result, proof_location, verified_at,
                        *, verified_by=None, self_verify_reason=None, recorded_by):
    """Record one verification: the current answer, and a row in the trail.

    Declared here, beside ``guard_separation_of_duties``, because four places
    across three paths wrote the same upsert and a fifth would have. The gate
    decides whether a verification is allowed; this records the one that was.

    Call this exactly once per certification, on the write that certifies. A
    path that is only catching up with a verification already recorded — a
    projection, a rebuild replaying its event log — calls ``refresh_verification``
    instead, or the trail counts replays as signatures.

    ``verified_at`` is the caller's timestamp rather than this function's, so
    each path keeps the clock it already used. ``recorded_by`` names the path
    that wrote the row, which is the question a trail with several writers invites.

    The table is created on demand so a database written before this existed
    gains its trail at the next verification instead of failing on it.
    """
    conn.execute(PROOF_HISTORY_DDL)
    refresh_verification(conn, card_id, result, proof_location, verified_at,
                         verified_by=verified_by, self_verify_reason=self_verify_reason)
    conn.execute(
        "INSERT INTO proof_history (card_id, result, proof_location, verified_at, "
        "verified_by, self_verify_reason, recorded_by) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (card_id, result, proof_location, verified_at, verified_by,
         self_verify_reason, recorded_by),
    )
