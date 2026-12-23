"""Long-term habit memory: which apps the user uses and when, and what the user often asks for.

Stored in data/habits.json on the laptop only (app names and minutes, never window
contents). Turn it off with "learn_habits": false in settings, or say "forget my habits".
"""
import re
from datetime import datetime, timedelta

from mochi.services import store

FILE = "habits.json"
ENABLED = True
IGNORE = {"", "explorer.exe", "pythonw.exe", "python.exe", "searchhost.exe", "lockapp.exe",
          "shellexperiencehost.exe", "startmenuexperiencehost.exe", "textinputhost.exe",
          "applicationframehost.exe", "systemsettings.exe", "taskmgr.exe", "dwm.exe"}
FRIENDLY = {"code.exe": "VS Code", "chrome.exe": "Chrome", "msedge.exe": "Edge",
            "firefox.exe": "Firefox", "spotify.exe": "Spotify", "winword.exe": "Word",
            "excel.exe": "Excel", "powerpnt.exe": "PowerPoint", "notepad.exe": "Notepad",
            "windowsterminal.exe": "Terminal", "discord.exe": "Discord", "whatsapp.exe": "WhatsApp",
            "teams.exe": "Teams", "ms-teams.exe": "Teams", "zoom.exe": "Zoom", "obsidian.exe": "Obsidian",
            "notion.exe": "Notion", "slack.exe": "Slack", "pycharm64.exe": "PyCharm"}
PARTS = ((5, "mornings"), (12, "afternoons"), (17, "evenings"), (22, "late nights"))


def _empty():
    return {"apps": {}, "days": {}, "requests": {}, "suggested": []}


def load() -> dict:
    data = store.load(FILE, None) or _empty()
    for k, v in _empty().items():
        data.setdefault(k, v)
    return data


def _friendly(exe: str, title: str) -> str:
    if exe in FRIENDLY:
        return FRIENDLY[exe]
    tail = title.rsplit(" - ", 1)[-1].strip() if " - " in title else ""
    return tail if 2 < len(tail) < 30 else exe.removesuffix(".exe").capitalize()


def _part(hour: int) -> str:
    name = "late nights"
    for start, label in PARTS:
        if hour >= start:
            name = label
    return name


def note_app_minute(exe: str, title: str, now: datetime = None) -> None:
    """Called about once a minute with the active app while the user is at the laptop."""
    if not ENABLED or exe in IGNORE:
        return
    now = now or datetime.now()
    day = now.strftime("%Y-%m-%d")
    with store.LOCK:
        data = load()
        app = data["apps"].setdefault(exe, {"name": _friendly(exe, title), "minutes": 0, "parts": {}})
        app["minutes"] += 1
        part = _part(now.hour)
        app["parts"][part] = app["parts"].get(part, 0) + 1
        today = data["days"].setdefault(day, {"start": now.strftime("%H:%M"), "first": {}})
        today["first"].setdefault(exe, now.strftime("%H:%M"))
        for old in sorted(data["days"])[:-30]:       # keep a month
            data["days"].pop(old)
        store.save(FILE, data)


def _norm(text: str) -> str:
    t = re.sub(r"[^\w\s]", " ", text.lower())
    t = re.sub(r"\b(mochi|please|can you|could you|hey|now|for me|the|a|an)\b", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def note_request(text: str, calls: list) -> None:
    """Remember tasks the user asks for (only ones where Mochi actually did something)."""
    if not ENABLED:
        return
    key = _norm(text)
    useful = [c for c in calls if not c[0].startswith(("list_", "read_", "find_"))]
    if not key or len(key) > 120 or not useful:
        return
    with store.LOCK:
        data = load()
        r = data["requests"].setdefault(key, {"text": text.strip(), "count": 0})
        r["count"] += 1
        r["last"] = datetime.now().strftime("%Y-%m-%d %H:%M")
        r["calls"] = [(n, {k: (v[:120] + "...") if isinstance(v, str) and len(v) > 120 else v
                           for k, v in a.items()}) for n, a in useful[:12]]
        if len(data["requests"]) > 300:
            for k, _ in sorted(data["requests"].items(), key=lambda kv: kv[1].get("last", ""))[:50]:
                data["requests"].pop(k)
        store.save(FILE, data)


def favourite_apps(n: int = 5) -> list:
    apps = sorted(load()["apps"].values(), key=lambda a: -a["minutes"])[:n]
    out = []
    for a in apps:
        when = max(a["parts"], key=a["parts"].get) if a["parts"] else ""
        out.append((a["name"], a["minutes"], when))
    return out


def start_of_day_apps(days: int = 7, min_days: int = 3) -> list:
    """Apps the user opens within ~45 minutes of starting the laptop on most days."""
    data = load()
    recent = sorted(data["days"])[-days:]
    counts = {}
    for d in recent:
        info = data["days"][d]
        start = datetime.strptime(info["start"], "%H:%M")
        for exe, first in info["first"].items():
            if datetime.strptime(first, "%H:%M") - start <= timedelta(minutes=45):
                counts[exe] = counts.get(exe, 0) + 1
    names = {exe: a["name"] for exe, a in data["apps"].items()}
    return [names.get(e, e) for e, c in sorted(counts.items(), key=lambda kv: -kv[1]) if c >= min_days][:4]


def summary() -> str:
    """A short line for Mochi's system prompt."""
    if not ENABLED:
        return ""
    fav = favourite_apps(5)
    if not fav:
        return ""
    bits = [f"{name} (about {mins // 60}h, mostly {when})" if mins >= 60 else f"{name} ({when})"
            for name, mins, when in fav]
    line = "The user's most-used apps: " + ", ".join(bits) + "."
    start = start_of_day_apps()
    if start:
        line += " The user usually starts the day with " + ", ".join(start) + "."
    return line


def suggestions() -> list:
    """Shortcut ideas not offered before: [(key, message, request_if_accepted)]."""
    if not ENABLED:
        return []
    from mochi.tools import workflows
    data = load()
    done = set(data["suggested"])
    flows = workflows.names()
    out = []
    start = start_of_day_apps()
    if len(start) >= 2 and "start my day" not in flows and "start-day" not in done:
        apps = " and ".join([", ".join(start[:-1]), start[-1]])
        out.append(("start-day",
                    f"I've noticed you usually open {apps} when you start your day. Want me to save "
                    f"a \"start my day\" routine so one word opens them all?",
                    f"Save a routine called \"start my day\" that opens {apps}."))
    for key, r in data["requests"].items():
        if r["count"] >= 3 and len(r.get("calls", [])) >= 2 and f"req:{key}" not in done:
            out.append((f"req:{key}",
                        f"You've asked me to \"{r['text']}\" {r['count']} times. Want me to save it "
                        "as a routine you can run by name?",
                        "Save this as a routine: " + r["text"] + ". Steps: " +
                        "; ".join(f"{n} {a}" for n, a in r.get("calls", []))))
    return out


def mark_suggested(key: str) -> None:
    with store.LOCK:
        data = load()
        if key not in data["suggested"]:
            data["suggested"].append(key)
            store.save(FILE, data)


def forget() -> None:
    store.save(FILE, _empty())
