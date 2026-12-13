"""Read a calendar export into Path D's fixed events.

Marking your calendar honestly only helps if PES can read it. Before this, a week
reached Path D one ``fixed-add`` at a time: about eight commands a weekday for an
ordinary calendar, which is the difference between a habit and a demonstration.

Three things this gets right, because getting them wrong quietly is worse than
failing loudly.

**Free and busy come from the calendar, not from a guess.** ``TRANSP:TRANSPARENT``
is iCalendar for "does not block time", and it loads as ``blocks_time = 0``. Absent
or ``OPAQUE`` means the event claims its slot, which is also what an export written
before anyone thought about the distinction means. That is the same reading
``pes/path_d/service.py`` and PES V2 already apply, so a week imported here and the
same week hand-entered reach the same answer.

**A recurring block becomes the days it actually falls on.** A daily break is one
VEVENT with an ``RRULE``; the week it describes is seven rows. Expansion goes
through ``dateutil``, so ``INTERVAL``, ``COUNT``, ``UNTIL`` and ``BYDAY`` behave as
the standard says rather than as a hand-rolled loop guesses. ``EXDATE`` removes the
occurrences you deleted and a ``RECURRENCE-ID`` override replaces the one you moved,
because a block you already cancelled is not on your week.

**Nothing is dropped in silence.** Every event the reader cannot use is returned in
``skipped`` with the reason, and every judgement call it did make is returned in
``notes``. An importer that swallows what it does not understand would hand the
solver a week with holes in it and no sign that anything was missing.

The reader takes a file, not a URL. PES does not reach the network, and a calendar
export is somebody else's bytes; fetching it is one line in your own shell, where
you can see what arrived.
"""
import datetime as dt
from pathlib import Path
from zoneinfo import ZoneInfo

from dateutil import rrule as _rrule
from icalendar import Calendar

from pes.database import get_db, init_db
from pes.engine.time_engine import compute_capacity
from pes.config import planning_time_zone
from pes.path_d.service import TIME_ZONE, _monday

#: A calendar can describe a pathological recurrence. Expansion is bounded per
#: series so a malformed export cannot spin instead of reporting.
MAX_OCCURRENCES = 500

DAY_END = dt.time(23, 59)


class CalendarImportError(Exception):
    """The export cannot be read, or the import would not be safe to write."""


def _zone(name):
    return ZoneInfo(name)


def _as_local(value, zone):
    """A VEVENT time as an aware datetime in the planning zone.

    A date means an all-day event and becomes midnight. A floating datetime, one
    written with no zone at all, is already local by definition and is simply
    labelled; converting it would move an appointment by hours.
    """
    if isinstance(value, dt.datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=zone), False
        return value.astimezone(zone), False
    return dt.datetime.combine(value, dt.time(0, 0), zone), True


def _segments(start, end):
    """One row per calendar day the event covers.

    ``fixed_events`` holds a single date per row, so an event running past midnight
    has to become one row a day or lose its tail. Losing the tail is the dangerous
    direction: a Friday night that runs to Saturday morning would stop claiming
    Saturday, and the solver would offer the time twice.
    """
    out = []
    day = start.date()
    while day <= end.date():
        piece_start = start if day == start.date() else dt.datetime.combine(day, dt.time(0, 0), start.tzinfo)
        piece_end = end if day == end.date() else dt.datetime.combine(day, DAY_END, end.tzinfo)
        if piece_end > piece_start:
            out.append((day, piece_start.time().replace(second=0, microsecond=0),
                        piece_end.time().replace(second=0, microsecond=0)))
        day += dt.timedelta(days=1)
    return out


def _blocks(component):
    """Whether the event claims its slot. Absent TRANSP means it does."""
    value = component.get("TRANSP")
    return 0 if value is not None and str(value).strip().upper() == "TRANSPARENT" else 1


def _exdates(component, zone):
    out = []
    raw = component.get("EXDATE")
    if raw is None:
        return out
    for entry in (raw if isinstance(raw, list) else [raw]):
        for item in getattr(entry, "dts", []):
            moment, _ = _as_local(item.dt, zone)
            out.append(moment)
    return out


def _occurrences(component, dtstart, window_start, window_end, zone, notes, label):
    """Every start this series produces inside the week.

    ``dateutil`` refuses a naive UNTIL beside an aware DTSTART, which a real export
    does contain. Rather than rewrite somebody's rule, the whole series is expanded
    without zones and the results labelled afterwards; the wall-clock times are the
    same either way, which is what Path D stores.
    """
    rule_text = component.get("RRULE").to_ical().decode()
    exdates = _exdates(component, zone)

    def expand(start, lo, hi, exclusions):
        rset = _rrule.rruleset()
        rset.rrule(_rrule.rrulestr(rule_text, dtstart=start))
        for moment in exclusions:
            rset.exdate(moment)
        found = []
        for moment in rset:
            if moment > hi or len(found) >= MAX_OCCURRENCES:
                break
            if moment >= lo:
                found.append(moment)
        return found

    try:
        return expand(dtstart, window_start, window_end, exdates)
    except (ValueError, TypeError):
        notes.append(f"{label}: expanded without time zones because the rule mixes "
                     "an UNTIL and a DTSTART that dateutil will not compare")
        naive = expand(dtstart.replace(tzinfo=None), window_start.replace(tzinfo=None),
                       window_end.replace(tzinfo=None), [m.replace(tzinfo=None) for m in exdates])
        return [m.replace(tzinfo=zone) for m in naive]


def read_calendar(text, week_of, *, resource, time_zone=None):
    """Parse an iCalendar export into rows for one week, with its own account of itself."""
    time_zone = time_zone or planning_time_zone()
    zone = _zone(time_zone)
    monday = _monday(week_of)
    sunday = monday + dt.timedelta(days=6)
    window_start = dt.datetime.combine(monday, dt.time(0, 0), zone)
    window_end = dt.datetime.combine(sunday, DAY_END, zone)

    try:
        calendar = Calendar.from_ical(text)
    except Exception as exc:
        raise CalendarImportError(f"not a readable iCalendar export: {exc}") from None

    notes, skipped, events = [], [], []
    series = overrides = 0

    components = [c for c in calendar.walk("VEVENT")]
    if not components:
        raise CalendarImportError("the export holds no events")

    # A RECURRENCE-ID event replaces one occurrence of its series. Collect them first
    # so the series that owns them can leave that slot alone.
    replaced = {}
    for component in components:
        rid = component.get("RECURRENCE-ID")
        if rid is None:
            continue
        uid = str(component.get("UID") or "")
        moment, _ = _as_local(rid.dt, zone)
        replaced.setdefault(uid, set()).add(moment)
        overrides += 1

    for component in components:
        uid = str(component.get("UID") or "").strip()
        name = str(component.get("SUMMARY") or "").strip() or "(untitled)"
        label = uid or name
        if not uid:
            skipped.append({"uid": "", "summary": name, "reason": "no UID, so no stable id"})
            continue
        if str(component.get("STATUS") or "").strip().upper() == "CANCELLED":
            notes.append(f"{name}: cancelled, so not on the week")
            continue

        start_raw = component.get("DTSTART")
        if start_raw is None:
            skipped.append({"uid": uid, "summary": name, "reason": "no DTSTART"})
            continue
        start, all_day = _as_local(start_raw.dt, zone)

        end_raw = component.get("DTEND")
        if end_raw is not None:
            end, _ = _as_local(end_raw.dt, zone)
            if all_day:
                # DTEND of an all-day event is exclusive: the day after the last one.
                end = dt.datetime.combine(end.date() - dt.timedelta(days=1), DAY_END, zone)
        elif component.get("DURATION") is not None:
            end = start + component.get("DURATION").dt
        elif all_day:
            end = dt.datetime.combine(start.date(), DAY_END, zone)
        else:
            skipped.append({"uid": uid, "summary": name, "reason": "no DTEND and no DURATION"})
            continue
        if end <= start:
            skipped.append({"uid": uid, "summary": name, "reason": "ends before it starts"})
            continue
        if all_day:
            notes.append(f"{name}: all day, loaded as 00:00-23:59 and "
                         f"{'claiming' if _blocks(component) else 'free'}")

        duration = end - start
        if component.get("RRULE") is not None:
            series += 1
            try:
                starts = _occurrences(component, start, window_start, window_end, zone, notes, label)
            except (ValueError, TypeError) as exc:
                skipped.append({"uid": uid, "summary": name, "reason": f"unreadable RRULE: {exc}"})
                continue
            if len(starts) >= MAX_OCCURRENCES:
                notes.append(f"{name}: stopped at {MAX_OCCURRENCES} occurrences")
            starts = [s for s in starts if s not in replaced.get(uid, ())]
        else:
            starts = [start] if start <= window_end and end >= window_start else []

        blocks = _blocks(component)
        for moment in starts:
            for day, from_time, to_time in _segments(moment, moment + duration):
                if not (monday <= day <= sunday):
                    continue
                events.append({
                    "id": f"{uid}:{moment.strftime('%Y%m%dT%H%M')}"
                          + (f":{day.isoformat()}" if day != moment.date() else ""),
                    "name": name,
                    "event_date": day.isoformat(),
                    "start_time": from_time.isoformat(timespec="minutes"),
                    "end_time": to_time.isoformat(timespec="minutes"),
                    "resource": resource,
                    "blocks_time": blocks,
                })

    seen = {}
    for event in events:
        if event["id"] in seen:
            notes.append(f"{event['name']}: duplicate id {event['id']} kept once")
            continue
        seen[event["id"]] = event
    rows = sorted(seen.values(), key=lambda e: (e["event_date"], e["start_time"], e["id"]))
    return {
        "week_of": monday.isoformat(), "time_zone": time_zone, "resource": resource,
        "events": rows, "claiming": sum(1 for e in rows if e["blocks_time"]),
        "free": sum(1 for e in rows if not e["blocks_time"]),
        "series_expanded": series, "overrides_applied": overrides,
        "notes": notes, "skipped": skipped,
    }


def derive_capacity(rows, week_of, prefix):
    """The week's capacity, taken from the blocks that say when you work.

    A block marked free is time PES may plan into; one that claims its slot is a
    booking, not capacity, so only the free ones count. Path D places work Monday
    to Friday, so only weekdays count. ``compute_capacity`` then applies PES's own
    rule rather than a second one written here.
    """
    monday = _monday(week_of)
    minutes = 0
    matched = []
    for row in rows:
        if not row["name"].lower().startswith(prefix.lower()) or row["blocks_time"]:
            continue
        day = dt.date.fromisoformat(row["event_date"])
        if day.weekday() >= 5:
            continue
        start = dt.time.fromisoformat(row["start_time"])
        end = dt.time.fromisoformat(row["end_time"])
        span = (end.hour * 60 + end.minute) - (start.hour * 60 + start.minute)
        minutes += span
        matched.append(row["name"])
    if not matched:
        raise CalendarImportError(
            f"no weekday blocks marked free whose name starts with {prefix!r}; "
            "capacity was not changed")
    hours = minutes / 60
    available, limit = compute_capacity(hours, 0.0, 0.0, 0.0, 0.25)
    return {"blocks": len(matched), "minutes": minutes, "total_hours": hours,
            "available_capacity": available, "schedule_limit": limit,
            "schedule_limit_minutes": round(limit * 60)}


def import_calendar(source, week_of, *, resource, replace=False, capacity_from=None,
                    time_zone=None, dry_run=False):
    """Read a calendar export and write one week of it into ``fixed_events``."""
    time_zone = time_zone or planning_time_zone()
    path = Path(source)
    try:
        text = path.read_bytes()
    except OSError as exc:
        raise CalendarImportError(f"cannot read {path}: {exc}") from None

    report = read_calendar(text, week_of, resource=resource, time_zone=time_zone)
    monday = dt.date.fromisoformat(report["week_of"])
    sunday = monday + dt.timedelta(days=6)
    report["source"] = str(path)
    report["capacity"] = derive_capacity(report["events"], week_of, capacity_from) if capacity_from else None
    report["dry_run"] = dry_run
    if dry_run:
        report["written"] = 0
        return report

    init_db()
    conn = get_db()
    try:
        existing = conn.execute(
            "SELECT count(*) AS n FROM fixed_events WHERE event_date BETWEEN ? AND ?",
            (monday.isoformat(), sunday.isoformat())).fetchone()["n"]
        if existing and not replace:
            raise CalendarImportError(
                f"{existing} fixed event(s) already cover {monday}..{sunday}; "
                "pass --replace to import over them")
        # One transaction: a half-imported week is a week that lies about itself.
        with conn:
            if existing:
                conn.execute("DELETE FROM fixed_events WHERE event_date BETWEEN ? AND ?",
                             (monday.isoformat(), sunday.isoformat()))
            conn.executemany(
                "INSERT INTO fixed_events(id,name,event_date,start_time,end_time,resource,blocks_time)"
                " VALUES (:id,:name,:event_date,:start_time,:end_time,:resource,:blocks_time)",
                report["events"])
            if report["capacity"]:
                cap = report["capacity"]
                conn.execute(
                    "INSERT INTO capacity(week_of,total_hours,fixed_commitments,"
                    "meals_travel_transitions,recovery_reserve,available_capacity,schedule_limit)"
                    " VALUES (?,?,0,0,0,?,?) ON CONFLICT(week_of) DO UPDATE SET"
                    " total_hours=excluded.total_hours, fixed_commitments=0,"
                    " meals_travel_transitions=0, recovery_reserve=0,"
                    " available_capacity=excluded.available_capacity,"
                    " schedule_limit=excluded.schedule_limit",
                    (monday.isoformat(), cap["total_hours"],
                     cap["available_capacity"], cap["schedule_limit"]))
    finally:
        conn.close()
    report["replaced"] = existing
    report["written"] = len(report["events"])
    return report
