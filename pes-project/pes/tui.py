"""The PES command sheet: run the lifecycle without knowing a single flag.

PES is guarded on purpose and every guard is worth keeping. But a guard you
cannot see is indistinguishable from a bug: the CLI says
``Ready gate failed: current_state_desc is empty``, which names a database column
and not the ``--current`` you were meant to type. Learning the flags means
reading the source, and the person this is built for should not have to.

So this screen is not a viewer with a refresh key. It reads the legal moves for
the selected card straight out of ``VALID_TRANSITIONS``, and for the move you
pick it asks for exactly the facts that move's guard demands — no more, and
nothing it can fill in itself. A refusal is shown where you are standing, in the
words the guard used, with the card left where it was. Nothing here reimplements
a rule: every move goes through ``move_card``, so this cannot drift from the CLI,
and a guard added tomorrow shows up here the day it is written.
"""
from __future__ import annotations

import datetime as dt

from textual import on
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import (
    Button, DataTable, Footer, Header, Input, Label, Static)

from pes.commands import review
from pes.config import load_config
from pes.database import get_db
from pes.engine.constraint_engine import is_high_stakes
from pes.engine.state_machine import VALID_TRANSITIONS, move_card
from pes.engine.time_engine import compute_capacity, schedule_limit_minutes

#: Where work is now, then what is coming, then what is finished. Not
#: alphabetical, because this is a working screen.
STATE_ORDER = ["Active", "Blocked", "Paused", "Scheduled", "Ready",
               "Captured", "Completed", "Verified", "Done", "Canceled"]

#: Gates that read the card row rather than the move's arguments. Their facts
#: have to be on the row before ``move_card`` runs, because it writes its
#: arguments only once every gate has passed.
ROW_READ_GATES = {"Ready", "Scheduled"}

#: Columns this screen may write before a move. Exactly the ones a gate reads
#: off the row, so a typo here cannot reach a column no gate asked for.
ROW_COLUMNS = {"current_state_desc", "desired_state_desc", "proof_of_completion",
               "next_physical_action", "fallback_action", "planned_date",
               "planned_start", "planned_end", "planned_duration"}

#: The four pillars the Ready gate checks, named as the question a person would
#: answer rather than as the column the gate reads.
PILLARS = [
    ("current_state_desc", "Where it stands now"),
    ("desired_state_desc", "What done looks like"),
    ("proof_of_completion", "What will prove it"),
    ("next_physical_action", "The next physical action"),
]


def _now() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def _today() -> str:
    return dt.date.today().isoformat()


def _monday(day: dt.date | None = None) -> dt.date:
    day = day or dt.date.today()
    return day - dt.timedelta(days=day.weekday())


# --------------------------------------------------------------- reading state

def fetch_cards() -> list[dict]:
    """Every card, with the two columns the high-stakes test reads made safe.

    ``is_high_stakes`` compares ``priority`` to a number and ``risk_level`` to a
    string. Both columns default to a value, but a row written by hand can hold
    NULL, and that would raise while drawing the table rather than at the gate.
    The gates still read the row itself, so nothing here can soften one.
    """
    conn = get_db()
    try:
        cards = [dict(row) for row in conn.execute(
            "SELECT * FROM commitments ORDER BY planned_date IS NULL, planned_date,"
            " planned_start, priority DESC, id")]
    finally:
        conn.close()
    for card in cards:
        if card["priority"] is None:
            card["priority"] = 0
        if card["risk_level"] is None:
            card["risk_level"] = "Low"
    return cards


def week_line() -> str:
    """This week's capacity, through the one definition of the limit there is."""
    monday = _monday()
    sunday = monday + dt.timedelta(days=6)
    conn = get_db()
    try:
        cap = conn.execute("SELECT * FROM capacity WHERE week_of=?",
                           (monday.isoformat(),)).fetchone()
        # Counted the way guard_schedule counts it: by schedule_status, not by
        # state. A card you have started is still spending the week's minutes,
        # and the gate charges you for it. 'pes view week' filters on
        # state='Scheduled' instead, so once a card is Active it reports more
        # room than the gate will actually give you. The header has to agree
        # with the gate or it is not worth reading.
        planned = conn.execute(
            "SELECT COALESCE(SUM(planned_duration),0) FROM commitments"
            " WHERE schedule_status='scheduled' AND planned_date BETWEEN ? AND ?",
            (monday.isoformat(), sunday.isoformat())).fetchone()[0]
        active = conn.execute(
            "SELECT id FROM commitments WHERE state='Active'").fetchone()
    finally:
        conn.close()
    parts = [f"Week of {monday.isoformat()}"]
    if cap is None:
        parts.append("capacity not set - press C")
    else:
        limit = schedule_limit_minutes(cap["schedule_limit"])
        room = limit - int(planned)
        parts.append(f"planned {int(planned)} of {limit} min"
                     f" ({'+' if room >= 0 else ''}{room} min left)")
    parts.append(f"active: {active[0]}" if active else "active: nothing")
    return "   |   ".join(parts)


def legal_moves(card: dict) -> list[str]:
    return list(VALID_TRANSITIONS.get(card["state"], []))


def facts_needed(card: dict, target: str) -> list[tuple[str, str, str, bool]]:
    """(key, prompt, prefill, required) for one move, taken from that move's guard.

    Only what the guard will actually ask for, and only what this screen cannot
    answer itself: a timestamp is filled in, a missing pillar is asked for, and a
    pillar already on the card is left alone. Keys starting with ``__`` are for
    this screen to act on; the rest go straight to ``move_card``.
    """
    high = is_high_stakes(card)
    if target == "Ready":
        fields = [(col, prompt, "", True) for col, prompt in PILLARS
                  if not str(card.get(col) or "").strip()]
        if high and not str(card.get("fallback_action") or "").strip():
            fields.append(("fallback_action",
                           "Fallback if this fails (high-stakes work needs one)", "", True))
        return fields
    if target == "Scheduled":
        return [
            ("planned_date", "Date (YYYY-MM-DD)", card.get("planned_date") or _today(), True),
            ("planned_start", "Start (HH:MM)", card.get("planned_start") or "09:00", True),
            ("planned_duration", "Minutes (a multiple of 15)",
             str(card.get("planned_duration") or 60), True),
        ]
    if target == "Active":
        return [("actual_start", "Started at", _now(), True)]
    if target == "Completed":
        return [
            ("result", "What actually came of it", "", True),
            ("proof_location", "Where the proof is", card.get("proof_location") or "", False),
            ("actual_end", "Stopped at", _now(), True),
        ]
    if target == "Paused":
        return [
            ("what_happened", "What happened before you stopped", "", True),
            ("next_physical_action", "The action that resumes it",
             card.get("next_physical_action") or "", True),
            ("actual_end", "Paused at", _now(), True),
        ]
    if target == "Blocked":
        fields = [
            ("block_reason", "What is blocking it", "", True),
            ("waiting_for", "Who or what you are waiting on", "", True),
            ("review_date", "Review on (YYYY-MM-DD)",
             (dt.date.today() + dt.timedelta(days=7)).isoformat(), True),
        ]
        if high:
            fields.append(("fallback_action",
                           "Fallback if it stays blocked (high-stakes work needs one)",
                           card.get("fallback_action") or "", True))
        return fields
    if target == "Verified":
        fields = [
            ("__q1", "Was the desired result made? (yes/no)", "yes", True),
            ("__q2", "Does the required proof exist? (yes/no)", "yes", True),
            ("__q3", "Is the proof in the stated location? (yes/no)", "yes", True),
            ("__q4", "Is any required action still outstanding? (yes/no)", "no", True),
        ]
        if high:
            fields.append(("__verified_by",
                           "Who certified it (high-stakes work must name a verifier)",
                           "", True))
            fields.append(("__self_verify_reason",
                           "If that is this card's own owner, why; blank if not", "", False))
        return fields
    return []


def why_it_cannot_move(card: dict, target: str) -> str | None:
    """A plain sentence when a move is pointless to ask about, else None.

    This is courtesy, not enforcement: the guard still runs and still has the last
    word. Saying it here means a person is told before filling in a form, not
    after.
    """
    if target == "Active":
        conn = get_db()
        try:
            other = conn.execute(
                "SELECT id FROM commitments WHERE state='Active' AND id<>?",
                (card["id"],)).fetchone()
        finally:
            conn.close()
        if other:
            return (f"{other[0]} is already Active. PES holds one active card at a"
                    f" time, so stop or pause that one first.")
    if target == "Scheduled" and not str(card.get("proof_of_completion") or "").strip():
        return "This card has no proof of completion yet, so it cannot be scheduled."
    return None


# ------------------------------------------------------------------- the forms

class FactsForm(ModalScreen):
    """Ask for exactly the facts one move needs, and hand them back."""

    BINDINGS = [Binding("escape", "cancel", "Cancel")]

    def __init__(self, title: str, note: str,
                 fields: list[tuple[str, str, str, bool]]) -> None:
        super().__init__()
        self._title = title
        self._note = note
        self._fields = fields

    def compose(self) -> ComposeResult:
        with Vertical(id="dialog"):
            yield Label(self._title, id="dialog-title")
            if self._note:
                yield Static(self._note, id="dialog-note")
            with VerticalScroll(id="dialog-fields"):
                for key, prompt, prefill, required in self._fields:
                    yield Label(prompt + ("" if required else "   (optional)"))
                    yield Input(value=prefill, id=f"f-{key}")
            yield Static("", id="dialog-error")
            with Horizontal(id="dialog-buttons"):
                yield Button("Confirm", variant="primary", id="ok")
                yield Button("Cancel", id="cancel")

    def on_mount(self) -> None:
        inputs = self.query(Input)
        if inputs:
            inputs.first().focus()

    def action_cancel(self) -> None:
        self.dismiss(None)

    @on(Button.Pressed, "#cancel")
    def _cancel(self) -> None:
        self.dismiss(None)

    @on(Input.Submitted)
    def _enter(self) -> None:
        self._confirm()

    @on(Button.Pressed, "#ok")
    def _ok(self) -> None:
        self._confirm()

    def _confirm(self) -> None:
        values: dict[str, str] = {}
        for key, prompt, _prefill, required in self._fields:
            raw = self.query_one(f"#f-{key}", Input).value.strip()
            if required and not raw:
                self.query_one("#dialog-error", Static).update(f"{prompt} is required.")
                return
            values[key] = raw
        self.dismiss(values)


class NewCardForm(ModalScreen):
    """A card is the four pillars plus who owns it. Asked here, once."""

    BINDINGS = [Binding("escape", "cancel", "Cancel")]

    FIELDS = (["id", "name"] + [col for col, _ in PILLARS]
              + ["owner", "priority", "risk_level", "planned_duration"])

    def compose(self) -> ComposeResult:
        with Vertical(id="dialog"):
            yield Label("New card", id="dialog-title")
            yield Static("The four pillars are what the Ready gate checks, so they are"
                         " asked for now rather than refused later.", id="dialog-note")
            with VerticalScroll(id="dialog-fields"):
                yield Label("Card ID (short, yours to choose)")
                yield Input(id="f-id")
                yield Label("Name")
                yield Input(id="f-name")
                for col, prompt in PILLARS:
                    yield Label(prompt)
                    yield Input(id=f"f-{col}")
                yield Label("Owner   (must match the --resource your calendar was"
                            " imported under, or the planner cannot see it)")
                yield Input(value="user", id="f-owner")
                yield Label("Priority 0-100")
                yield Input(value="0", id="f-priority")
                yield Label("Risk: Low, Medium or High")
                yield Input(value="Low", id="f-risk_level")
                yield Label("Minutes it will take   (optional; the planner needs it)")
                yield Input(id="f-planned_duration")
            yield Static("", id="dialog-error")
            with Horizontal(id="dialog-buttons"):
                yield Button("Create", variant="primary", id="ok")
                yield Button("Cancel", id="cancel")

    def on_mount(self) -> None:
        self.query_one("#f-id", Input).focus()

    def action_cancel(self) -> None:
        self.dismiss(None)

    @on(Button.Pressed, "#cancel")
    def _cancel(self) -> None:
        self.dismiss(None)

    @on(Button.Pressed, "#ok")
    def _ok(self) -> None:
        self._confirm()

    @on(Input.Submitted)
    def _enter(self) -> None:
        self._confirm()

    def _fail(self, message: str) -> None:
        self.query_one("#dialog-error", Static).update(message)

    def _confirm(self) -> None:
        values = {key: self.query_one(f"#f-{key}", Input).value.strip()
                  for key in self.FIELDS}
        if not values["id"]:
            return self._fail("Card ID is required.")
        if not values["name"]:
            return self._fail("Name is required.")
        if values["risk_level"] and values["risk_level"] not in ("Low", "Medium", "High"):
            return self._fail("Risk must be Low, Medium or High.")
        for numeric in ("priority", "planned_duration"):
            if values[numeric] and not values[numeric].isdigit():
                return self._fail(f"{numeric.replace('_', ' ')} must be a whole number.")
        if values["planned_duration"] and int(values["planned_duration"]) % 15:
            return self._fail("Minutes must be a multiple of 15; the planner works in"
                              " quarter hours.")
        self.dismiss(values)


class Confirm(ModalScreen):
    BINDINGS = [Binding("escape", "cancel", "Cancel")]

    def __init__(self, question: str) -> None:
        super().__init__()
        self._question = question

    def compose(self) -> ComposeResult:
        with Vertical(id="dialog"):
            yield Label(self._question, id="dialog-title")
            with Horizontal(id="dialog-buttons"):
                yield Button("Yes", variant="primary", id="ok")
                yield Button("No", id="cancel")

    def action_cancel(self) -> None:
        self.dismiss(False)

    @on(Button.Pressed, "#ok")
    def _ok(self) -> None:
        self.dismiss(True)

    @on(Button.Pressed, "#cancel")
    def _cancel(self) -> None:
        self.dismiss(False)


# --------------------------------------------------------------------- the app

class PESApp(App):
    TITLE = "PES"
    SUB_TITLE = "command sheet"
    CSS = """
    #week { padding: 0 1; color: $text-muted; }
    #body { height: 1fr; }
    #cards { width: 3fr; }
    #side { width: 2fr; border-left: solid $panel; padding: 0 1; }
    #moves { color: $accent; padding-top: 1; height: auto; }
    #message { padding: 0 1; min-height: 2; }
    .bad { color: $error; }
    .good { color: $success; }
    #dialog { background: $panel; border: thick $primary; padding: 1 2;
              width: 80; max-height: 90%; height: auto; }
    #dialog-title { text-style: bold; }
    #dialog-note { color: $text-muted; padding-bottom: 1; }
    #dialog-fields { height: auto; max-height: 18; }
    #dialog-error { color: $error; height: auto; }
    #dialog-buttons { height: auto; padding-top: 1; }
    """
    BINDINGS = [
        Binding("q", "quit", "Quit"),
        Binding("r", "refresh", "Refresh"),
        Binding("n", "new_card", "New"),
        Binding("m", "move", "Move"),
        Binding("c", "capacity", "Capacity"),
        Binding("e", "end_day", "End of day"),
        Binding("w", "weekly", "Weekly"),
    ]

    def compose(self) -> ComposeResult:
        yield Header()
        yield Static(id="week")
        with Horizontal(id="body"):
            yield DataTable(id="cards", cursor_type="row", zebra_stripes=True)
            with Vertical(id="side"):
                with VerticalScroll():
                    yield Static(id="detail")
                yield Static(id="moves")
        yield Static(id="message")
        yield Footer()

    def on_mount(self) -> None:
        self._cards: dict[str, dict] = {}
        table = self.query_one("#cards", DataTable)
        table.add_columns("ID", "State", "Name", "When")
        self.action_refresh()

    # -------------------------------------------------------------- refreshing

    def action_refresh(self, message: str = "", bad: bool = False) -> None:
        cards = fetch_cards()
        self._cards = {card["id"]: card for card in cards}
        table = self.query_one("#cards", DataTable)
        keep = self._selected_id()
        table.clear()
        order = {state: n for n, state in enumerate(STATE_ORDER)}
        for card in sorted(cards, key=lambda c: (order.get(c["state"], 99), c["id"])):
            when = " ".join(x for x in (card["planned_date"], card["planned_start"]) if x)
            table.add_row(card["id"], card["state"], card["name"], when or "-",
                          key=card["id"])
        if keep and keep in self._cards:
            try:
                table.move_cursor(row=table.get_row_index(keep))
            except Exception:
                pass
        self.query_one("#week", Static).update(week_line())
        self._show_detail()
        if message:
            self._say(message, bad)

    def _say(self, message: str, bad: bool = False) -> None:
        widget = self.query_one("#message", Static)
        widget.set_classes("bad" if bad else "good")
        widget.update(message)

    def _selected_id(self) -> str | None:
        table = self.query_one("#cards", DataTable)
        if table.row_count == 0 or table.cursor_row is None or table.cursor_row < 0:
            return None
        try:
            key = table.coordinate_to_cell_key((table.cursor_row, 0)).row_key.value
            return str(key) if key is not None else None
        except Exception:
            return None

    def _selected(self) -> dict | None:
        card_id = self._selected_id()
        return self._cards.get(card_id) if card_id else None

    def _show_detail(self) -> None:
        card = self._selected()
        detail = self.query_one("#detail", Static)
        moves = self.query_one("#moves", Static)
        if not card:
            detail.update("No cards yet. Press N to make one.")
            moves.update("")
            return
        lines = [f"{card['id']}   {card['name']}",
                 f"state: {card['state']}    owner: {card['owner']}",
                 f"priority: {card['priority']}    risk: {card['risk_level']}"
                 + ("    HIGH STAKES" if is_high_stakes(card) else "")]
        for col, prompt in PILLARS:
            lines.append(f"\n{prompt}:\n  {card[col] or '-'}")
        if card["planned_date"]:
            lines.append(f"\nplanned: {card['planned_date']}"
                         f" {card['planned_start'] or ''}"
                         f" ({card['planned_duration'] or '?'} min)")
        if card["result"]:
            lines.append(f"\nresult: {card['result']}")
        if card["proof_location"]:
            lines.append(f"proof: {card['proof_location']}")
        if card["block_reason"]:
            lines.append(f"\nblocked: {card['block_reason']}"
                         f"\n  waiting on {card['waiting_for']},"
                         f" review {card['review_date']}")
        detail.update("\n".join(lines))
        nxt = legal_moves(card)
        moves.update(f"Press M to move. From {card['state']} this card may go to: "
                     + (", ".join(nxt) if nxt else "nowhere; it is finished."))

    @on(DataTable.RowHighlighted)
    def _row_changed(self) -> None:
        self._show_detail()

    # ------------------------------------------------------------------ moving

    def action_move(self) -> None:
        card = self._selected()
        if not card:
            return
        targets = legal_moves(card)
        if not targets:
            self._say(f"{card['id']} is {card['state']} and cannot move.", bad=True)
            return
        fields = [("__target", f"Move to which state?  ({', '.join(targets)})",
                   targets[0], True)]

        def chose(values: dict | None) -> None:
            if not values:
                return
            target = values["__target"].strip().capitalize()
            if target not in targets:
                self._say(f"{target} is not a legal move from {card['state']}."
                          f" Legal moves: {', '.join(targets)}.", bad=True)
                return
            self._collect_and_move(card, target)

        self.push_screen(FactsForm(f"Move {card['id']}",
                                   f"It is {card['state']} now.", fields), chose)

    def _collect_and_move(self, card: dict, target: str) -> None:
        blocked = why_it_cannot_move(card, target)
        if blocked:
            self._say(blocked, bad=True)
            return
        fields = facts_needed(card, target)
        if not fields:
            self.push_screen(
                Confirm(f"Move {card['id']} to {target}?"),
                lambda yes: self._apply(card, target, {}) if yes else None)
            return
        note = {
            "Ready": "The Ready gate needs these before it will let the card through.",
            "Verified": "These are the completion gate's own four questions.",
        }.get(target, f"What the {target} gate asks for.")
        self.push_screen(
            FactsForm(f"{card['id']} -> {target}", note, fields),
            lambda values: None if values is None else self._apply(card, target, values))

    def _apply(self, card: dict, target: str, values: dict) -> None:
        """Write the facts, then move, as one transaction.

        Some gates read the card row and some read the move's arguments, and
        ``move_card`` writes its arguments only after the gates have run. So the
        Ready and Scheduled gates can only see a fact that is already on the row,
        which is why the CLI needs ``card update`` before ``card move``.

        Doing both here under one connection means a refused move leaves nothing
        behind: the facts go in, the gate reads them, and if it refuses, the whole
        thing rolls back and the card is exactly as it was. The gate itself is
        untouched - ``move_card`` is still the only thing that moves a card.
        """
        kwargs = {k: v for k, v in values.items() if not k.startswith("__") and v != ""}
        if "planned_duration" in kwargs:
            if not str(kwargs["planned_duration"]).isdigit():
                self._say("Minutes must be a whole number.", bad=True)
                return
            kwargs["planned_duration"] = int(kwargs["planned_duration"])
            start = kwargs.get("planned_start") or card["planned_start"]
            if start and ":" in start:
                try:
                    begin = dt.datetime.strptime(start.strip(), "%H:%M")
                except ValueError:
                    self._say("Start must look like 09:00.", bad=True)
                    return
                kwargs["planned_end"] = (
                    begin + dt.timedelta(minutes=kwargs["planned_duration"])).strftime("%H:%M")
        if target == "Verified":
            if values.get("__verified_by", "").strip():
                kwargs["verified_by"] = values["__verified_by"].strip()
            if values.get("__self_verify_reason", "").strip():
                kwargs["self_verify_reason"] = values["__self_verify_reason"].strip()

        conn = get_db()
        try:
            conn.execute("BEGIN IMMEDIATE")
            if target in ROW_READ_GATES:
                columns = {k: v for k, v in kwargs.items() if k in ROW_COLUMNS}
                if columns:
                    sets = ", ".join(f"{name} = ?" for name in columns)
                    conn.execute(
                        f"UPDATE commitments SET {sets}, updated_at = ? WHERE id = ?",
                        [*columns.values(), _now(), card["id"]])
            if target == "Verified":
                def said_yes(key: str) -> int:
                    return 1 if values.get(key, "").strip().lower() in ("y", "yes") else 0
                conn.execute(
                    "UPDATE commitments SET desired_result_made=?, proof_exists=?,"
                    " proof_stored=?, required_action_remains=?, updated_at=? WHERE id=?",
                    (said_yes("__q1"), said_yes("__q2"), said_yes("__q3"),
                     said_yes("__q4"), _now(), card["id"]))
            move_card(card["id"], target, _conn=conn, **kwargs)
            conn.commit()
        except Exception as exc:
            conn.rollback()
            # The gate's own words. It knows why; this screen does not paraphrase.
            self.action_refresh(str(exc), bad=True)
            return
        finally:
            conn.close()
        self.action_refresh(f"{card['id']} is now {target}.")

    # ------------------------------------------------------------ making cards

    def action_new_card(self) -> None:
        def made(values: dict | None) -> None:
            if not values:
                return
            conn = get_db()
            try:
                if conn.execute("SELECT 1 FROM commitments WHERE id=?",
                                (values["id"],)).fetchone():
                    self._say(f"{values['id']} already exists.", bad=True)
                    return
                now = _now()
                conn.execute(
                    "INSERT INTO commitments (id,name,state,created_at,updated_at,level,"
                    "current_state_desc,desired_state_desc,proof_of_completion,"
                    "next_physical_action,owner,priority,risk_level,planned_duration)"
                    " VALUES (?,?,'Captured',?,?,'Task',?,?,?,?,?,?,?,?)",
                    (values["id"], values["name"], now, now,
                     values["current_state_desc"], values["desired_state_desc"],
                     values["proof_of_completion"], values["next_physical_action"],
                     values["owner"] or "user", int(values["priority"] or 0),
                     values["risk_level"] or "Low",
                     int(values["planned_duration"]) if values["planned_duration"] else None))
                conn.commit()
            finally:
                conn.close()
            self.action_refresh(f"{values['id']} captured.")

        self.push_screen(NewCardForm(), made)

    # --------------------------------------------------------------- the week

    def action_capacity(self) -> None:
        monday = _monday()
        fields = [
            ("total", "Hours available this week", "40", True),
            ("fixed", "Of those, fixed commitments", "0", True),
            ("meals", "Meals, travel and transitions", "0", True),
            ("recovery", "Recovery reserve", "0", True),
        ]

        def set_it(values: dict | None) -> None:
            if not values:
                return
            try:
                numbers = {key: float(values[key]) for key, _p, _d, _r in fields}
            except ValueError:
                self._say("Capacity values must be numbers.", bad=True)
                return
            try:
                available, limit = compute_capacity(
                    numbers["total"], numbers["fixed"], numbers["meals"],
                    numbers["recovery"], load_config()["work_time_unit"])
            except ValueError as exc:
                self._say(str(exc), bad=True)
                return
            conn = get_db()
            try:
                conn.execute(
                    "INSERT INTO capacity (week_of,total_hours,fixed_commitments,"
                    "meals_travel_transitions,recovery_reserve,available_capacity,"
                    "schedule_limit) VALUES (?,?,?,?,?,?,?)"
                    " ON CONFLICT(week_of) DO UPDATE SET"
                    " total_hours=excluded.total_hours,"
                    " fixed_commitments=excluded.fixed_commitments,"
                    " meals_travel_transitions=excluded.meals_travel_transitions,"
                    " recovery_reserve=excluded.recovery_reserve,"
                    " available_capacity=excluded.available_capacity,"
                    " schedule_limit=excluded.schedule_limit",
                    (monday.isoformat(), numbers["total"], numbers["fixed"],
                     numbers["meals"], numbers["recovery"], available, limit))
                conn.commit()
            finally:
                conn.close()
            self.action_refresh(
                f"Week of {monday.isoformat()}: {available:.2f}h available, limit"
                f" {limit:.2f}h = {schedule_limit_minutes(limit)} min.")

        self.push_screen(
            FactsForm(f"Capacity for week of {monday.isoformat()}",
                      "The schedule limit is 70% of what is left, floored to a quarter"
                      " hour.", fields), set_it)

    def action_end_day(self) -> None:
        fields = [("must_happen", "The one thing that must happen tomorrow", "", True)]

        def record(values: dict | None) -> None:
            if not values:
                return
            mode = load_config()["default_mode"]
            try:
                review.end_of_day(mode, values["must_happen"])
            except Exception as exc:
                self._say(str(exc), bad=True)
                return
            self.action_refresh(f"End-of-day review recorded in {mode} mode.")

        self.push_screen(
            FactsForm("End of day",
                      "A review has to change something, so it asks for the change.",
                      fields), record)

    def action_weekly(self) -> None:
        def record(yes: bool) -> None:
            if not yes:
                return
            try:
                review.weekly()
            except Exception as exc:
                self._say(str(exc), bad=True)
                return
            self.action_refresh("Weekly review recorded.")

        self.push_screen(Confirm("Record a weekly review?"), record)


def main():
    PESApp().run()
