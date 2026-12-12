"""Reading a calendar export into Path D's fixed events.

Marking your calendar honestly only helps if PES can read it, and before this a
week arrived one `fixed-add` at a time. The importer has to agree with the hand
route exactly, or the convenient path quietly plans a different week from the
careful one. The last test here holds it to that: the same week, imported and
hand-entered, produces the same plan.
"""
import datetime as dt

import pytest

from pes import database
from pes.database import get_db, init_db
from pes.path_d.calendar_import import (
    CalendarImportError, derive_capacity, import_calendar, read_calendar)

WEEK = "2026-12-14"          # a Monday
MON, TUE, SUN = "2026-12-14", "2026-12-15", "2026-12-20"


@pytest.fixture(autouse=True)
def isolated_db(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_PATH", str(tmp_path / "cal.db"))
    init_db()


def ics(*events):
    out = ["BEGIN:VCALENDAR", "PRODID:-//PES//test//EN", "VERSION:2.0"]
    for lines in events:
        out += ["BEGIN:VEVENT"] + list(lines) + ["END:VEVENT"]
    return ("\r\n".join(out + ["END:VCALENDAR"]) + "\r\n").encode()


def event(uid, summary, start, end, *, rrule=None, transp=None, extra=(), tzid="America/Chicago"):
    stamp = (lambda v: v if tzid is None else f";TZID={tzid}:" + v)
    lines = [f"UID:{uid}", f"SUMMARY:{summary}"]
    lines.append("DTSTART" + (f";TZID={tzid}:{start}" if tzid else f":{start}"))
    if end is not None:
        lines.append("DTEND" + (f";TZID={tzid}:{end}" if tzid else f":{end}"))
    if rrule:
        lines.append(f"RRULE:{rrule}")
    if transp:
        lines.append(f"TRANSP:{transp}")
    lines += list(extra)
    return lines


def read(*events, resource="kevin", week=WEEK):
    return read_calendar(ics(*events), week, resource=resource)


def rows(report):
    return [(e["event_date"], e["start_time"], e["end_time"], e["name"], e["blocks_time"])
            for e in report["events"]]


def stored():
    conn = get_db()
    try:
        return [(r["event_date"], r["start_time"], r["end_time"], r["name"], r["blocks_time"])
                for r in conn.execute("SELECT * FROM fixed_events ORDER BY event_date,start_time,id")]
    finally:
        conn.close()


# --- free and busy come from the calendar ------------------------------------

@pytest.mark.parametrize("transp,blocks", [("TRANSPARENT", 0), ("OPAQUE", 1), (None, 1)])
def test_transparency_decides_whether_the_event_claims_its_slot(transp, blocks):
    """Absent TRANSP is opaque, which is how an older export means busy."""
    report = read(event("a", "Thing", "20261214T090000", "20261214T100000", transp=transp))
    assert rows(report) == [(MON, "09:00", "10:00", "Thing", blocks)]


def test_lowercase_and_padded_transparency_still_reads_as_free():
    report = read(event("a", "Thing", "20261214T090000", "20261214T100000", transp=" transparent "))
    assert report["events"][0]["blocks_time"] == 0


# --- recurrence becomes the days it falls on ----------------------------------

def test_a_daily_block_becomes_seven_rows():
    report = read(event("a", "Break", "20261123T095500", "20261123T101000", rrule="FREQ=DAILY"))
    assert len(report["events"]) == 7
    assert report["series_expanded"] == 1
    assert {e["event_date"] for e in report["events"]} == {
        (dt.date(2026, 12, 14) + dt.timedelta(days=i)).isoformat() for i in range(7)}
    assert {(e["start_time"], e["end_time"]) for e in report["events"]} == {("09:55", "10:10")}


def test_a_weekly_byday_block_lands_only_on_that_day():
    report = read(event("a", "Intel", "20261123T082500", "20261123T085500",
                        rrule="FREQ=WEEKLY;BYDAY=MO"))
    assert rows(report) == [(MON, "08:25", "08:55", "Intel", 1)]


def test_interval_and_count_are_honoured():
    report = read(event("a", "Every other day", "20261214T090000", "20261214T093000",
                        rrule="FREQ=DAILY;INTERVAL=2;COUNT=3"))
    assert [e["event_date"] for e in report["events"]] == ["2026-12-14", "2026-12-16", "2026-12-18"]


def test_until_stops_the_series_inside_the_week():
    report = read(event("a", "Ends midweek", "20261214T090000", "20261214T093000",
                        rrule="FREQ=DAILY;UNTIL=20261216T235900Z"))
    assert [e["event_date"] for e in report["events"]] == ["2026-12-14", "2026-12-15", "2026-12-16"]


def test_a_naive_until_beside_a_zoned_start_still_expands():
    """A real export contains this, and dateutil refuses to compare the two."""
    report = read(event("a", "Ends midweek", "20261214T090000", "20261214T093000",
                        rrule="FREQ=DAILY;UNTIL=20261216T235900"))
    assert [e["event_date"] for e in report["events"]] == ["2026-12-14", "2026-12-15", "2026-12-16"]
    assert any("without time zones" in n for n in report["notes"])


def test_exdate_removes_the_day_you_deleted():
    report = read(event("a", "Break", "20261214T095500", "20261214T101000", rrule="FREQ=DAILY",
                        extra=["EXDATE;TZID=America/Chicago:20261216T095500"]))
    assert len(report["events"]) == 6
    assert "2026-12-16" not in {e["event_date"] for e in report["events"]}


def test_a_moved_occurrence_replaces_the_one_it_came_from():
    report = read(
        event("a", "Lunch", "20261214T141000", "20261214T144000", rrule="FREQ=DAILY"),
        event("a", "Lunch", "20261216T160000", "20261216T163000",
              extra=["RECURRENCE-ID;TZID=America/Chicago:20261216T141000"]))
    wednesday = [e for e in report["events"] if e["event_date"] == "2026-12-16"]
    assert [(e["start_time"], e["end_time"]) for e in wednesday] == [("16:00", "16:30")]
    assert len(report["events"]) == 7, "the series still covers the week, once per day"
    assert report["overrides_applied"] == 1


def test_a_cancelled_event_is_not_on_the_week():
    report = read(event("a", "Dropped", "20261214T090000", "20261214T100000",
                        extra=["STATUS:CANCELLED"]))
    assert report["events"] == []
    assert any("cancelled" in n for n in report["notes"])


def test_expansion_is_bounded_and_says_so():
    report = read(event("a", "Minutely", "20261214T090000", "20261214T090100", rrule="FREQ=MINUTELY"))
    assert len(report["events"]) <= 500
    assert any("stopped at" in n for n in report["notes"])


# --- shapes a real calendar actually contains ---------------------------------

def test_a_zone_other_than_the_planning_zone_is_converted():
    """15:00 in New York is 14:00 in Chicago, and Path D stores local time."""
    report = read(event("a", "Call", "20261214T150000", "20261214T153000", tzid="America/New_York"))
    assert rows(report) == [(MON, "14:00", "14:30", "Call", 1)]


def test_a_floating_time_is_taken_as_already_local():
    """A time written with no zone is local by definition; converting it moves it."""
    report = read(event("a", "Floating", "20261214T090000", "20261214T093000", tzid=None))
    assert rows(report) == [(MON, "09:00", "09:30", "Floating", 1)]


def test_a_utc_time_is_converted():
    report = read(event("a", "Zulu", "20261214T150000Z", "20261214T153000Z", tzid=None))
    assert rows(report) == [(MON, "09:00", "09:30", "Zulu", 1)]


def test_duration_stands_in_for_a_missing_end():
    report = read(event("a", "Timed", "20261214T090000", None, extra=["DURATION:PT45M"]))
    assert rows(report) == [(MON, "09:00", "09:45", "Timed", 1)]


def test_an_all_day_event_covers_the_day_and_is_reported():
    report = read(["UID:a", "SUMMARY:Holiday", "DTSTART;VALUE=DATE:20261214",
                   "DTEND;VALUE=DATE:20261215", "TRANSP:TRANSPARENT"])
    assert rows(report) == [(MON, "00:00", "23:59", "Holiday", 0)]
    assert any("all day" in n for n in report["notes"])


def test_a_multi_day_all_day_event_covers_every_day_it_spans():
    report = read(["UID:a", "SUMMARY:Trip", "DTSTART;VALUE=DATE:20261214",
                   "DTEND;VALUE=DATE:20261217"])
    assert [e["event_date"] for e in report["events"]] == ["2026-12-14", "2026-12-15", "2026-12-16"]


def test_an_overnight_event_claims_both_days():
    """Losing the tail would offer tomorrow morning twice."""
    report = read(event("a", "Overnight", "20261214T220000", "20261215T100000"))
    assert rows(report) == [(MON, "22:00", "23:59", "Overnight", 1),
                            (TUE, "00:00", "10:00", "Overnight", 1)]


def test_an_event_ending_exactly_at_midnight_does_not_add_an_empty_day():
    report = read(event("a", "Late", "20261214T220000", "20261215T000000"))
    assert rows(report) == [(MON, "22:00", "23:59", "Late", 1)]


def test_a_daily_block_keeps_its_wall_clock_time_across_a_dst_change():
    """US DST starts 2027-03-14. The block is still at 09:55 local on both sides."""
    report = read(event("a", "Break", "20261123T095500", "20261123T101000", rrule="FREQ=DAILY"),
                  week="2027-03-08")
    assert {(e["start_time"], e["end_time"]) for e in report["events"]} == {("09:55", "10:10")}
    assert len(report["events"]) == 7


# --- the week, and only the week ----------------------------------------------

def test_events_outside_the_week_are_left_out():
    report = read(event("a", "Before", "20261213T090000", "20261213T100000"),
                  event("b", "Inside", "20261216T090000", "20261216T100000"),
                  event("c", "After", "20261221T090000", "20261221T100000"))
    assert [e["name"] for e in report["events"]] == ["Inside"]


def test_any_day_of_the_week_may_be_given_and_monday_is_derived():
    friday = read_calendar(ics(event("a", "T", "20261216T090000", "20261216T100000")),
                           "2026-12-18", resource="kevin")
    assert friday["week_of"] == MON and len(friday["events"]) == 1


# --- nothing is dropped in silence --------------------------------------------

@pytest.mark.parametrize("lines,reason", [
    (["UID:a", "SUMMARY:No end", "DTSTART;TZID=America/Chicago:20261214T090000"],
     "no DTEND and no DURATION"),
    (["SUMMARY:No uid", "DTSTART;TZID=America/Chicago:20261214T090000",
      "DTEND;TZID=America/Chicago:20261214T100000"], "no UID, so no stable id"),
    (["UID:a", "SUMMARY:Backwards", "DTSTART;TZID=America/Chicago:20261214T100000",
      "DTEND;TZID=America/Chicago:20261214T090000"], "ends before it starts"),
])
def test_an_event_that_cannot_be_used_is_reported_not_swallowed(lines, reason):
    report = read(lines)
    assert report["events"] == []
    assert [s["reason"] for s in report["skipped"]] == [reason]


def test_one_unusable_event_does_not_cost_the_rest_of_the_week():
    report = read(event("good", "Keeper", "20261214T090000", "20261214T100000"),
                  ["UID:bad", "SUMMARY:No end", "DTSTART;TZID=America/Chicago:20261215T090000"])
    assert [e["name"] for e in report["events"]] == ["Keeper"]
    assert len(report["skipped"]) == 1


def test_a_file_that_is_not_a_calendar_is_refused():
    with pytest.raises(CalendarImportError, match="not a readable iCalendar export"):
        read_calendar(b"just some text", WEEK, resource="kevin")


def test_a_calendar_with_no_events_is_refused():
    with pytest.raises(CalendarImportError, match="holds no events"):
        read_calendar(b"BEGIN:VCALENDAR\r\nVERSION:2.0\r\nEND:VCALENDAR\r\n", WEEK, resource="kevin")


def test_a_missing_file_is_refused_by_name(tmp_path):
    with pytest.raises(CalendarImportError, match="cannot read"):
        import_calendar(tmp_path / "nope.ics", WEEK, resource="kevin")


# --- writing ------------------------------------------------------------------

def written(tmp_path, *events, **kw):
    path = tmp_path / "week.ics"
    path.write_bytes(ics(*events))
    return import_calendar(path, WEEK, resource=kw.pop("resource", "kevin"), **kw)


def test_a_dry_run_writes_nothing(tmp_path):
    report = written(tmp_path, event("a", "Thing", "20261214T090000", "20261214T100000"),
                     dry_run=True)
    assert report["written"] == 0 and len(report["events"]) == 1
    assert stored() == []


def test_an_import_writes_the_week(tmp_path):
    report = written(tmp_path, event("a", "Break", "20261214T095500", "20261214T101000",
                                     rrule="FREQ=DAILY"))
    assert report["written"] == 7
    assert len(stored()) == 7


def test_a_second_import_is_refused_until_you_say_replace(tmp_path):
    written(tmp_path, event("a", "Thing", "20261214T090000", "20261214T100000"))
    with pytest.raises(CalendarImportError, match="pass --replace"):
        written(tmp_path, event("a", "Thing", "20261214T090000", "20261214T100000"))
    assert len(stored()) == 1, "the refused import changed nothing"


def test_replacing_is_idempotent(tmp_path):
    first = written(tmp_path, event("a", "Break", "20261214T095500", "20261214T101000",
                                    rrule="FREQ=DAILY"))
    before = stored()
    second = written(tmp_path, event("a", "Break", "20261214T095500", "20261214T101000",
                                     rrule="FREQ=DAILY"), replace=True)
    assert second["replaced"] == first["written"]
    assert stored() == before


def test_replacing_only_touches_the_week_imported(tmp_path):
    conn = get_db()
    conn.execute("INSERT INTO fixed_events(id,name,event_date,start_time,end_time,resource,blocks_time)"
                 " VALUES ('other','Next week','2026-12-21','09:00','10:00','kevin',1)")
    conn.commit(); conn.close()
    written(tmp_path, event("a", "Thing", "20261214T090000", "20261214T100000"), replace=True)
    assert ("2026-12-21", "09:00", "10:00", "Next week", 1) in stored()


def test_the_resource_is_whatever_you_name(tmp_path):
    report = written(tmp_path, event("a", "Thing", "20261214T090000", "20261214T100000"),
                     resource="workshop")
    assert report["events"][0]["resource"] == "workshop"


# --- capacity from the blocks that say when you work --------------------------

WORK = [event("w1", "Work 1", "20261214T082500", "20261214T095500",
              rrule="FREQ=DAILY", transp="TRANSPARENT"),
        event("w2", "Work 2", "20261214T115500", "20261214T132500",
              rrule="FREQ=DAILY", transp="TRANSPARENT"),
        event("w3", "Work 3", "20261214T155500", "20261214T165500",
              rrule="FREQ=DAILY", transp="TRANSPARENT")]


def test_capacity_counts_weekday_free_blocks_and_applies_pes_own_rule():
    report = read(*WORK)
    cap = derive_capacity(report["events"], WEEK, "Work")
    assert cap["blocks"] == 15, "three blocks a day, Monday to Friday"
    assert cap["minutes"] == 1200 and cap["total_hours"] == 20.0
    assert cap["schedule_limit"] == 14.0 and cap["schedule_limit_minutes"] == 840


def test_capacity_ignores_a_work_block_that_claims_its_slot():
    """A block that blocks time is a booking, not capacity."""
    busy = event("w4", "Work 4", "20261214T200000", "20261214T210000", rrule="FREQ=DAILY")
    assert derive_capacity(read(*WORK, busy)["events"], WEEK, "Work")["minutes"] == 1200


def test_capacity_ignores_the_weekend_because_path_d_plans_weekdays():
    weekend_only = event("w", "Work weekend", "20261219T090000", "20261219T170000",
                         transp="TRANSPARENT")
    with pytest.raises(CalendarImportError, match="no weekday blocks marked free"):
        derive_capacity(read(weekend_only)["events"], WEEK, "Work")


def test_capacity_with_nothing_matching_refuses_rather_than_setting_zero(tmp_path):
    with pytest.raises(CalendarImportError, match="capacity was not changed"):
        written(tmp_path, event("a", "Break", "20261214T090000", "20261214T100000"),
                capacity_from="Work")
    conn = get_db()
    try:
        assert conn.execute("SELECT count(*) n FROM capacity").fetchone()["n"] == 0
        assert conn.execute("SELECT count(*) n FROM fixed_events").fetchone()["n"] == 0
    finally:
        conn.close()


def test_importing_capacity_writes_the_row_the_guards_read(tmp_path):
    report = written(tmp_path, *WORK, capacity_from="Work")
    conn = get_db()
    try:
        row = dict(conn.execute("SELECT * FROM capacity WHERE week_of=?", (MON,)).fetchone())
    finally:
        conn.close()
    assert row["total_hours"] == 20.0 and row["schedule_limit"] == 14.0
    from pes.engine.time_engine import schedule_limit_minutes
    assert schedule_limit_minutes(row["schedule_limit"]) == 840
    assert report["capacity"]["schedule_limit_minutes"] == 840


def test_re_importing_capacity_updates_the_week_rather_than_failing(tmp_path):
    written(tmp_path, *WORK, capacity_from="Work")
    shorter = WORK[:2]
    written(tmp_path, *shorter, capacity_from="Work", replace=True)
    conn = get_db()
    try:
        rows_ = conn.execute("SELECT * FROM capacity WHERE week_of=?", (MON,)).fetchall()
    finally:
        conn.close()
    assert len(rows_) == 1 and rows_[0]["total_hours"] == 15.0


# --- the convenient route and the careful route agree -------------------------

def test_an_imported_week_plans_exactly_like_a_hand_entered_one(tmp_path):
    """The whole point. If these ever differ, the easy path plans a different week."""
    from pes.path_d.service import solve_week

    blocks = [("b1", "Break", "095500", "101000", None), ("c", "Cats", "101000", "105500", None),
              ("b2", "Break", "105500", "111000", None), ("w", "Walk", "111000", "114000", None),
              ("b3", "Break", "132500", "134000", None), ("l", "Lunch", "141000", "144000", None),
              ("b4", "Break", "154000", "155500", None), ("b5", "Break", "165500", "171000", None),
              ("k1", "Work 1", "082500", "095500", "TRANSPARENT"),
              ("k2", "Work 2", "115500", "132500", "TRANSPARENT"),
              ("k3", "Work 3", "155500", "165500", "TRANSPARENT")]
    cards = [("intel-review", 30, 90), ("beat-finish", 90, 70),
             ("pes-writeup", 60, 60), ("car-paperwork", 45, 80)]

    def add_cards():
        conn = get_db()
        for cid, duration, priority in cards:
            conn.execute(
                "INSERT INTO commitments(id,name,state,level,owner,planned_duration,priority,"
                "risk_level,current_state_desc,desired_state_desc,proof_of_completion,"
                "next_physical_action) VALUES (?,?,'Ready','Task','kevin',?,?,'Low','not done',"
                "'done','proof','work')", (cid, cid, duration, priority))
        conn.commit(); conn.close()

    # The convenient route: one import.
    written(tmp_path, *[event(uid, name, f"20261214T{s}", f"20261214T{e}",
                              rrule="FREQ=DAILY", transp=t) for uid, name, s, e, t in blocks],
            capacity_from="Work")
    add_cards()
    imported = solve_week(WEEK, time_limit=30)

    # The careful route: the same week, entered by hand, into a clean database.
    for table in ("fixed_events", "commitments", "capacity", "solver_runs"):
        conn = get_db(); conn.execute(f"DELETE FROM {table}"); conn.commit(); conn.close()
    conn = get_db()
    for day in range(7):
        date = (dt.date(2026, 12, 14) + dt.timedelta(days=day)).isoformat()
        for uid, name, s, e, t in blocks:
            conn.execute(
                "INSERT INTO fixed_events(id,name,event_date,start_time,end_time,resource,blocks_time)"
                " VALUES (?,?,?,?,?,'kevin',?)",
                (f"{uid}-{date}", name, date, f"{s[:2]}:{s[2:4]}", f"{e[:2]}:{e[2:4]}",
                 0 if t == "TRANSPARENT" else 1))
    conn.execute("INSERT INTO capacity(week_of,total_hours,fixed_commitments,"
                 "meals_travel_transitions,recovery_reserve,available_capacity,schedule_limit)"
                 " VALUES (?,20.0,0,0,0,20.0,14.0)", (MON,))
    conn.commit(); conn.close()
    add_cards()
    by_hand = solve_week(WEEK, time_limit=30)

    place = lambda r: sorted((b["date"], b["start"], b["end"], b["card_id"]) for b in r["blocks"])
    assert imported["status"] == by_hand["status"] == "OPTIMAL"
    assert place(imported) == place(by_hand)
    assert len(place(imported)) == 4
