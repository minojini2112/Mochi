"""Reminders and routines, kept in data/reminders.json.

Shared by the reminder tools (agent thread) and the scheduler (UI thread).
Each item:
    {"id": "a1b2c3", "when": "2026-12-13T18:00", "message": "study",
     "repeat": "none|daily|weekdays|weekly|hourly", "kind": "say|task"}
"say" items just remind the user. "task" items are requests Mochi runs itself
(e.g. the morning brief), through the normal permission checks.
"""
import re
import uuid
from datetime import datetime, timedelta

from mochi.services import store

FILE = "reminders.json"
REPEATS = ("none", "daily", "weekdays", "weekly", "hourly")
FMT = "%Y-%m-%dT%H:%M"
# A routine (task) that is more than this late is skipped, not run: a "morning brief"
# at 4 pm because the laptop was off all morning isn't helpful.
TASK_GRACE = timedelta(hours=2)


def load() -> list:
    return store.load(FILE, [])


def save(items: list) -> None:
    items.sort(key=lambda r: r["when"])
    store.save(FILE, items)


def parse_when(text: str, now: datetime = None) -> datetime:
    """Understand '2026-12-13T18:00', '18:00', '6pm', '6:30 pm', 'in 20 minutes', 'tomorrow 7am'."""
    now = now or datetime.now()
    t = (text or "").strip().lower()
    if not t:
        raise ValueError("no time given")
    for fmt in ("%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(t.upper() if "t" in t else t, fmt)
        except ValueError:
            pass
    m = re.fullmatch(r"in\s+(\d+(?:\.\d+)?)\s*(m|min|mins|minutes?|h|hr|hrs|hours?|s|sec|seconds?)", t)
    if m:
        n, unit = float(m.group(1)), m.group(2)
        delta = (timedelta(hours=n) if unit.startswith("h") else
                 timedelta(seconds=n) if unit.startswith("s") else timedelta(minutes=n))
        return (now + delta).replace(microsecond=0)
    day = now.date()
    if t.startswith("tomorrow"):
        day = day + timedelta(days=1)
        t = t[len("tomorrow"):].strip(" ,at")
    elif t.startswith("today"):
        t = t[len("today"):].strip(" ,at")
    t = {"noon": "12:00", "midnight": "00:00", "morning": "08:00", "evening": "18:00",
         "tonight": "20:00"}.get(t, t)
    m = re.fullmatch(r"(?:at\s+)?(\d{1,2})(?:[:.](\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)?", t)
    if not m:
        raise ValueError(f"I don't understand the time '{text}'")
    hour, minute, ampm = int(m.group(1)), int(m.group(2) or 0), (m.group(3) or "").replace(".", "")
    if ampm == "pm" and hour < 12:
        hour += 12
    if ampm == "am" and hour == 12:
        hour = 0
    if hour > 23 or minute > 59:
        raise ValueError(f"'{text}' isn't a real time")
    when = datetime.combine(day, datetime.min.time()).replace(hour=hour, minute=minute)
    if when <= now and day == now.date():
        when += timedelta(days=1)       # "6pm" said at 7pm means tomorrow
    return when


def _advance(when: datetime, repeat: str) -> datetime:
    if repeat == "hourly":
        return when + timedelta(hours=1)
    if repeat == "weekly":
        return when + timedelta(days=7)
    when += timedelta(days=1)
    if repeat == "weekdays":
        while when.weekday() >= 5:
            when += timedelta(days=1)
    return when


def add(when: datetime, message: str, repeat: str = "none", kind: str = "say", rid: str = "") -> dict:
    repeat = repeat if repeat in REPEATS else "none"
    if repeat == "weekdays":
        while when.weekday() >= 5:
            when += timedelta(days=1)
    item = {"id": rid or uuid.uuid4().hex[:6], "when": when.strftime(FMT),
            "message": message.strip(), "repeat": repeat, "kind": "task" if kind == "task" else "say"}
    with store.LOCK:
        items = [r for r in load() if r["id"] != item["id"]]
        items.append(item)
        save(items)
    return item


def remove(rid: str):
    with store.LOCK:
        items = load()
        hit = next((r for r in items if r["id"] == rid), None)
        if hit:
            save([r for r in items if r["id"] != rid])
        return hit


def restore(item: dict) -> None:
    with store.LOCK:
        items = [r for r in load() if r["id"] != item["id"]]
        items.append(item)
        save(items)


def pop_due(now: datetime = None) -> list:
    """Items whose time has come. Repeating ones move to their next time, one-offs are removed.

    Returns copies with ``late_minutes`` added. Stale routines are skipped (moved on silently).
    """
    now = now or datetime.now()
    fired = []
    with store.LOCK:
        items, keep, changed = load(), [], False
        for r in items:
            try:
                when = datetime.strptime(r["when"], FMT)
            except (KeyError, ValueError):
                changed = True
                continue
            if when > now:
                keep.append(r)
                continue
            changed = True
            late = now - when
            if not (r.get("kind") == "task" and late > TASK_GRACE):
                fired.append({**r, "late_minutes": int(late.total_seconds() // 60)})
            if r.get("repeat", "none") != "none":
                nxt = when
                while nxt <= now:
                    nxt = _advance(nxt, r["repeat"])
                keep.append({**r, "when": nxt.strftime(FMT)})
        if changed:
            save(keep)
    return fired


def nice_time(when_text: str, now: datetime = None) -> str:
    now = now or datetime.now()
    when = datetime.strptime(when_text, FMT)
    clock = when.strftime("%I:%M %p").lstrip("0")
    if when.date() == now.date():
        return f"{clock} today"
    if when.date() == (now + timedelta(days=1)).date():
        return f"{clock} tomorrow"
    return f"{clock} on {when:%a %d %b}"


def describe(r: dict) -> str:
    rep = {"none": "", "daily": ", every day", "weekdays": ", every weekday",
           "weekly": ", every week", "hourly": ", every hour"}.get(r.get("repeat", "none"), "")
    what = "Routine" if r.get("kind") == "task" else "Reminder"
    return f"[{r['id']}] {what} at {nice_time(r['when'])}{rep}: {r['message']}"
