"""Mochi's mood and activity state, shared by every part of the app.

Other modules (brain, voice, tools) only ever call ``state.set(...)``;
the UI listens to ``changed`` and animates accordingly.
"""
from enum import Enum

from PySide6.QtCore import QObject, QTimer, Signal

from mochi import config


class MochiState(str, Enum):
    IDLE = "idle"
    LISTENING = "listening"
    THINKING = "thinking"
    SPEAKING = "speaking"
    WORKING = "working"
    SUCCESS = "success"
    ERROR = "error"


TRANSIENT = {MochiState.SUCCESS, MochiState.ERROR}

STATUS_TEXT = {
    MochiState.IDLE: "Hanging out",
    MochiState.LISTENING: "Listening...",
    MochiState.THINKING: "Thinking...",
    MochiState.SPEAKING: "Talking",
    MochiState.WORKING: "Working on it",
    MochiState.SUCCESS: "Done!",
    MochiState.ERROR: "Oops",
}


class StateManager(QObject):
    changed = Signal(object)  # MochiState

    def __init__(self, parent=None):
        super().__init__(parent)
        self._state = MochiState.IDLE
        self._revert = QTimer(self, singleShot=True)
        self._revert.timeout.connect(lambda: self.set(MochiState.IDLE))

    @property
    def current(self) -> MochiState:
        return self._state

    def set(self, state: MochiState) -> None:
        state = MochiState(state)
        self._revert.stop()
        if state in TRANSIENT:
            self._revert.start(config.TRANSIENT_STATE_MS)
        if state != self._state:
            self._state = state
            self.changed.emit(state)
