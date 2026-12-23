"""Global keyboard shortcuts that work even when Mochi isn't the active window."""
from PySide6.QtCore import QObject, Signal


def _pynput_combo(combo: str) -> str:
    """'ctrl+alt+m' -> '<ctrl>+<alt>+m' (pynput's format)."""
    parts = []
    for k in combo.lower().replace(" ", "").split("+"):
        parts.append(k if len(k) == 1 else f"<{'cmd' if k in ('win', 'windows') else k}>")
    return "+".join(parts)


class Hotkeys(QObject):
    talk = Signal()
    stop = Signal()

    def __init__(self, talk_combo: str, stop_combo: str, parent=None):
        super().__init__(parent)
        self.available = False
        self._listener = None
        try:
            from pynput import keyboard
        except Exception:
            return
        mapping = {}
        if talk_combo:
            mapping[_pynput_combo(talk_combo)] = self.talk.emit
        if stop_combo:
            mapping[_pynput_combo(stop_combo)] = self.stop.emit
        try:
            self._listener = keyboard.GlobalHotKeys(mapping)
            self._listener.daemon = True
            self._listener.start()
            self.available = True
        except Exception:
            self._listener = None

    def shutdown(self):
        if self._listener is not None:
            self._listener.stop()
