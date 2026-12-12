from pes.database import get_db


def handle(args):
    conn = get_db()
    try:
        if args.proof_action == "list":
            rows = conn.execute("SELECT * FROM proof_index ORDER BY verified_at DESC").fetchall()
        else:
            rows = conn.execute("SELECT * FROM proof_index WHERE card_id=?", (args.card_id,)).fetchall()
        if not rows:
            print("No proof found.")
        for row in rows:
            line = (f"{row['card_id']}: {row['result']} | {row['proof_location']} "
                    f"| verified {row['verified_at']}")
            if row["verified_by"]:
                line += f" by {row['verified_by']}"
            # A self-verification is the exception the separation-of-duties gate
            # allowed, so the ledger says so plainly rather than looking like
            # independent review.
            if row["self_verify_reason"]:
                line += f" | SELF-VERIFIED: {row['self_verify_reason']}"
            print(line)
    finally:
        conn.close()
