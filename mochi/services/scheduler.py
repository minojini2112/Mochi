"""Fires reminders and routines when their time comes (checks every 20 seconds)."""
from datetime import datetime

from PySide6.QtCore import QObject, QTimer, Signal

from mochi.services import reminders


class Scheduler(QObject):
    due = Signal(dict)     # a reminder/routine item (see services/reminders.py)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.check)
        self.timer.start(20_000)
        QTimer.singleShot(4000, self.check)   # catch anything missed while Mochi was off

    def check(self):
        try:
            items = reminders.pop_due(datetime.now())
        except Exception:
            return
        for item in items:
            self.due.emit(item)
