from pes.engine.state_machine import move_card
import datetime

# These handlers deliberately do not catch the gate's refusal. pes_cli.main has
# a single handler that prints "Error: <the gate's own words>" to stderr and
# returns 1, which is what makes the exit code tell the truth. Catching it here
# printed the same words and then reported success, so a script, a cron job or
# anything reading $? could not tell a refused move from a completed one.


def handle_start(args):
    move_card(args.id, 'Active', actual_start=datetime.datetime.now().isoformat())
    print(f"Started {args.id}")


def handle_stop(args):
    kwargs = {
        'actual_end': datetime.datetime.now().isoformat(),
        'result': args.result,
        'proof_location': args.proof_location,
        'note': args.note,
        'what_happened': args.note or args.result,
    }
    move_card(args.id, 'Completed', **kwargs)
    print(f"Stopped {args.id} -> Completed")


def handle_pause(args):
    kwargs = {
        'actual_end': datetime.datetime.now().isoformat(),
        'note': args.reason,
        'what_happened': args.reason,
        'next_physical_action': args.resume_action or 'resume',
    }
    move_card(args.id, 'Paused', **kwargs)
    print(f"Paused {args.id}")


def handle_block(args):
    kwargs = {
        'actual_end': datetime.datetime.now().isoformat(),
        'block_reason': args.reason,
        'waiting_for': args.waiting,
        'review_date': args.review,
        'fallback_action': args.fallback,
        'note': args.reason,
    }
    move_card(args.id, 'Blocked', **kwargs)
    print(f"Blocked {args.id}")
