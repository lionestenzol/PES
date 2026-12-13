from pes.commands import Refused
from pes.database import get_db
from pes.engine.state_machine import move_card
import datetime

def handle(args):
    conn = get_db()
    card = conn.execute("SELECT * FROM commitments WHERE id = ?", (args.id,)).fetchone()
    if not card:
        conn.close()
        raise ValueError(f"Card {args.id} not found")

    if card['state'] != 'Completed':
        state = card['state']
        conn.close()
        raise ValueError(
            f"Card {args.id} must be in Completed state to verify; it is {state}")

    def ask(number, question):
        """One question, one line, so a prompt never runs into the next question."""
        print(f"{number}. {question}")
        return input("   yes/no> ")

    print(f"Completion gate for {args.id}. Four questions, answer yes or no.")
    ans1 = ask(1, "Was the desired result made?")
    ans2 = ask(2, "Does the required proof exist?")
    ans3 = ask(3, "Was the proof stored in the stated location?")
    ans4 = ask(4, "Is any required action still outstanding?"
                  " (answer yes if work remains, which will NOT pass the gate)")

    desired_made = 1 if ans1.strip().lower() == 'yes' else 0
    proof_exist = 1 if ans2.strip().lower() == 'yes' else 0
    proof_stored = 1 if ans3.strip().lower() == 'yes' else 0
    action_remains = 1 if ans4.strip().lower() == 'yes' else 0

    conn.execute("""
        UPDATE commitments SET
            desired_result_made = ?,
            proof_exists = ?,
            proof_stored = ?,
            required_action_remains = ?,
            updated_at = ?
        WHERE id = ?
    """, (desired_made, proof_exist, proof_stored, action_remains,
          datetime.datetime.now().isoformat(), args.id))
    conn.commit()
    conn.close()

    if desired_made and proof_exist and proof_stored and not action_remains:
        # A refused verification is reported by pes_cli.main, which returns 1.
        # The four answers above are already saved either way: what was answered
        # is a fact about the card, and the gate's verdict does not unsay it.
        move_card(args.id, 'Verified',
                  verified_by=getattr(args, "verified_by", None),
                  self_verify_reason=getattr(args, "self_verify_reason", None))
        print(f"Card {args.id} Verified.")
    else:
        blocked = []
        if not desired_made: blocked.append("1 (the desired result was not made)")
        if not proof_exist: blocked.append("2 (the required proof does not exist)")
        if not proof_stored: blocked.append("3 (the proof is not in the stated location)")
        if action_remains: blocked.append("4 (required action is still outstanding)")
        print(f"Verification failed on question {', '.join(blocked)}.")
        print(f"Card {args.id} stays Completed. Fix what the answer names, then run"
              f" 'pes verify {args.id}' again.")
        raise Refused(args.id)

def handle_done(args):
    move_card(args.id, 'Done')
    print(f"Card {args.id} Done.")
