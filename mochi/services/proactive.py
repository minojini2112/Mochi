"""Proactive help: Mochi notices things on its own and offers help.

Checks once a minute (cheap, nothing leaves the laptop):
- low battery while unplugged
- a long stretch at the laptop without a break
- an error or "Not responding" window in front (window title only, no screenshot)
- habit-based shortcut ideas (see habits.py)
Each kind has a cool-down, and Mochi stays quiet while it's busy or the user is talking to it.
"""
import re
import time

from PySide6.QtCore import QObject, QTimer, Signal

from mochi import config
from mochi.services import habits
from mochi.tools import win

ERROR_TITLE = re.compile(
    r"\b(error|exception|has stopped working|not responding|crash(ed)?|fatal|failed|"
    r"runtime library|unhandled|blue ?screen|traceback)\b", re.I)
MIN_GAP_S = 8 * 60          # never two nudges within 8 minutes
AWAY_S = 5 * 60             # 5 minutes without input = a break


class Proactive(QObject):
    # kind, what Mochi says, request to run if the user says yes ("" = just a tip)
    nudge = Signal(str, str, str)

    def __init__(self, is_busy, parent=None):
        super().__init__(parent)
        self.is_busy = is_busy
        self.settings = config.brain_settings()
        self.enabled = bool(self.settings.get("proactive", True))
        self._last_nudge = 0.0
        self._cooldown = {}
        self._battery_warned = None     # percent we last warned at, reset when plugged in
        self._active_since = time.time()
        self._error_titles = {}
        self._tick_count = 0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(60_000)

    def set_enabled(self, on: bool):
        self.enabled = on

    def _ready(self, kind: str, cooldown_s: float) -> bool:
        now = time.time()
        return (now - self._last_nudge >= MIN_GAP_S
                and now - self._cooldown.get(kind, 0) >= cooldown_s and not self.is_busy())

    def _fire(self, kind: str, text: str, offer: str = ""):
        self._last_nudge = self._cooldown[kind] = time.time()
        self.nudge.emit(kind, text, offer)

    def _tick(self):
        self._tick_count += 1
        idle = win.idle_seconds()
        if idle >= AWAY_S:
            self._active_since = time.time()     # the user took a break
            return                               # nobody to talk to
        fg = win.foreground_window()
        if fg and habits.ENABLED:
            try:
                habits.note_app_minute(fg["exe"], fg["title"])
            except OSError:
                pass
        if not self.enabled:
            return
        s = self.settings
        user = config.name()

        # 1. battery
        bat = win.battery()
        if bat and s.get("nudge_battery", True):
            pct, plugged = bat
            low = int(s.get("low_battery_percent", 20))
            if plugged:
                self._battery_warned = None
            elif pct <= low and (self._battery_warned is None or pct <= self._battery_warned - 10):
                if not self.is_busy():
                    self._battery_warned = pct
                    self._last_nudge = 0       # battery beats the quiet gap
                    self._fire("battery", f"Psst, {user}! Battery's at {pct}% 🔋 Time to plug in? "
                                          "I can turn the screen down to save power.",
                               "Set the brightness to 40% to save battery.")
                    return

        # 2. an error window in front
        if fg and s.get("nudge_errors", True) and ERROR_TITLE.search(fg["title"]) \
                and fg["exe"] not in ("pythonw.exe",):
            seen = self._error_titles.get(fg["title"], 0)
            if time.time() - seen > 30 * 60 and self._ready("error", 5 * 60):
                self._error_titles[fg["title"]] = time.time()
                self._fire("error", f"I spotted \"{fg['title'][:60]}\" on your screen. "
                                    "Want me to take a look and help fix it?",
                           "Look at my screen and help me with the error I'm seeing.")
                return

        # 3. long session without a break
        minutes = (time.time() - self._active_since) / 60
        limit = int(s.get("break_after_minutes", 50))
        if s.get("nudge_breaks", True) and minutes >= limit and self._ready("break", limit * 60):
            hrs = f"{minutes / 60:.1f} hours" if minutes >= 90 else f"{int(minutes)} minutes"
            self._fire("break", f"You've been going for {hrs}, {user}! Take a little break? 🍵 "
                                "Stretch, drink some water, rest your eyes.")
            return

        # 4. habit shortcut ideas (at most every 3 hours, not in the first 10 minutes)
        if self._tick_count >= 10 and s.get("habit_tips", True) and self._ready("habit", 3 * 3600):
            try:
                ideas = habits.suggestions()
            except Exception:
                ideas = []
            if ideas:
                key, text, offer = ideas[0]
                habits.mark_suggested(key)
                self._fire("habit", text, offer)
