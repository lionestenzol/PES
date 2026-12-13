"""`pes user` — the register the separation-of-duties gate reads.

High-stakes work has to name who certified it, and the gate checks that name
against ``pes_users``. Until now the only command that could write that table was
`pes path-c user`, so a single operator on Path A met a gate with no command to
satisfy it. These three commands are that command, in core.
"""
from pes.engine.constraint_engine import PES_ROLES, VERIFY_ROLES
from pes.users import deactivate_user, list_users, register_user


def handle(args):
    action = args.user_action
    if action == "add":
        register_user(args.user_id, args.role)
        certifies = " (certifies work)" if args.role in VERIFY_ROLES else ""
        print(f"{args.user_id} registered as {args.role}{certifies}.")
    elif action == "list":
        rows = list_users()
        if not rows:
            print("No registered users. "
                  f"Add one with 'pes user add <id> --role <{'|'.join(sorted(PES_ROLES))}>'.")
            return
        for row in rows:
            mark = "" if row["active"] else "  [inactive]"
            certifies = "  certifies" if row["role"] in VERIFY_ROLES else ""
            print(f"{row['user_id']}: {row['role']}{certifies}{mark}")
    elif action == "deactivate":
        deactivate_user(args.user_id)
        print(f"{args.user_id} deactivated and can no longer certify work.")
