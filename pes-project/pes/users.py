"""Who PES knows, and what each of them is allowed to certify.

The separation-of-duties gate in ``engine/constraint_engine`` reads ``pes_users``
to decide whether the person named as verifier may certify high-stakes work. That
gate is core: Paths A, B, C and E all pass through it. The register it reads,
however, was only writable through ``pes path-c user``, so the single-operator
path could be refused by a gate it had no command to satisfy. The register is
therefore core too, and Path C calls it rather than owning it.

Not knowing someone is deliberately not an error — see ``_verifier_standing`` for
why — so registering a person is what makes a claim about them checkable, and
registering someone as a worker is how you forbid them from certifying.
"""
from __future__ import annotations

from pes.database import get_db, init_db
from pes.engine.constraint_engine import PES_ROLES, WORK_ROLES


def register_user(user_id: str, role: str) -> None:
    """Put someone on the register, or move them to a new role and reactivate."""
    if not user_id.strip():
        raise ValueError("user_id is required")
    if role not in PES_ROLES:
        raise ValueError("invalid PES role")
    init_db()
    conn = get_db()
    try:
        conn.execute(
            "INSERT INTO pes_users(user_id,role,active) VALUES (?,?,1) "
            "ON CONFLICT(user_id) DO UPDATE SET role=excluded.role,active=1",
            (user_id, role),
        )
        conn.commit()
    finally:
        conn.close()


def deactivate_user(user_id: str) -> None:
    """Take someone off the register without forgetting what they were.

    The row stays so history keeps its meaning; only the claim that they may act
    today is withdrawn. A deactivated name cannot certify, which is a refusal the
    gate states rather than a silent pass.
    """
    if not user_id.strip():
        raise ValueError("user_id is required")
    init_db()
    conn = get_db()
    try:
        changed = conn.execute(
            "UPDATE pes_users SET active=0 WHERE user_id=?", (user_id,)).rowcount
        conn.commit()
    finally:
        conn.close()
    if not changed:
        raise ValueError(f"{user_id} is not on the PES register")


def list_users() -> list[dict]:
    init_db()
    conn = get_db()
    try:
        return [{"user_id": row["user_id"], "role": row["role"], "active": bool(row["active"])}
                for row in conn.execute(
                    "SELECT user_id,role,active FROM pes_users ORDER BY user_id")]
    finally:
        conn.close()


def authorize_user(user_id: str | None,
                   allowed_roles: set[str] = WORK_ROLES) -> tuple[bool, str]:
    """Whether a named person may be handed work, and why not when they may not."""
    if not user_id:
        return False, "the task must name who is doing it"
    init_db()
    conn = get_db()
    try:
        user = conn.execute(
            "SELECT role,active FROM pes_users WHERE user_id=?", (user_id,)
        ).fetchone()
    finally:
        conn.close()
    if not user or not user["active"]:
        return False, f"user {user_id} is not an active PES user"
    if user["role"] not in allowed_roles:
        return False, f"role {user['role']} cannot complete PES work tasks"
    return True, "authorized"
