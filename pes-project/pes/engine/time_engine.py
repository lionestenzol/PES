import math
from decimal import Decimal, ROUND_FLOOR

def compute_capacity(total, fixed, meals, recovery, work_unit=0.25):
    if any(v < 0 for v in (total, fixed, meals, recovery)):
        raise ValueError("All capacity values must be non-negative.")
    if fixed > total or meals > total or recovery > total:
        raise ValueError("Fixed, meals, and recovery cannot exceed total hours.")
    if (fixed + meals + recovery) > total:
        raise ValueError("Sum of fixed, meals, and recovery cannot exceed total hours.")
    if not all(math.isfinite(v) for v in (total, fixed, meals, recovery)):
        raise ValueError("All capacity values must be finite numbers.")

    available = total - fixed - meals - recovery
    if work_unit <= 0 or not math.isfinite(work_unit):
        raise ValueError("work_unit must be a positive finite number.")
    raw_limit = Decimal(str(available)) * Decimal("0.70")
    unit = Decimal(str(work_unit))
    limit = float((raw_limit / unit).to_integral_value(rounding=ROUND_FLOOR) * unit)
    return available, limit


def schedule_limit_minutes(hours):
    """The week's schedule limit in whole minutes. The one definition of it.

    capacity.schedule_limit is stored as REAL hours, but every guard that spends
    against it counts whole minutes. Converting in more than one place let a plan
    through one guard that another refused: round() and floor() disagree by a
    minute whenever the limit is not a whole number of minutes, so 11.33h was 680
    minutes to the CP-SAT solver and 679 to the bridge. The solver could then
    propose a 680-minute week, the bridge would export it with a 679-minute limit,
    and PES V2 would reject a plan PES itself had accepted.

    Flooring is the only safe direction. It can only tighten the limit, never
    loosen it, so every guard refuses at the same minute. compute_capacity snaps
    the limit to a quarter hour, which is always whole minutes, so a limit it
    produced loses nothing here; a limit written straight into the table can.
    """
    if hours is None:
        raise ValueError("capacity.schedule_limit is NULL; set the week's schedule limit")
    value = float(hours)
    if not math.isfinite(value):
        raise ValueError(f"capacity.schedule_limit is not a finite number: {hours}")
    if value < 0:
        raise ValueError(f"capacity.schedule_limit is negative: {hours}")
    return int((Decimal(str(value)) * 60).to_integral_value(rounding=ROUND_FLOOR))
