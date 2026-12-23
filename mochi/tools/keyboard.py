"""Typing text and pressing shortcuts in other apps."""
import ctypes
import time

from mochi.tools import CHANGE, Result, ToolError, tool, win

KEYEVENTF_KEYUP, KEYEVENTF_UNICODE = 0x2, 0x4
VK = {
    "ctrl": 0x11, "control": 0x11, "shift": 0x10, "alt": 0x12, "win": 0x5B, "windows": 0x5B,
    "enter": 0x0D, "return": 0x0D, "tab": 0x09, "esc": 0x1B, "escape": 0x1B, "space": 0x20,
    "backspace": 0x08, "delete": 0x2E, "del": 0x2E, "home": 0x24, "end": 0x23,
    "pageup": 0x21, "pagedown": 0x22, "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
    **{f"f{i}": 0x6F + i for i in range(1, 13)},
}


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", ctypes.c_ushort), ("wScan", ctypes.c_ushort), ("dwFlags", ctypes.c_ulong),
                ("time", ctypes.c_ulong), ("dwExtraInfo", ctypes.c_void_p)]


class _INPUT(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = [("ki", _KEYBDINPUT), ("pad", ctypes.c_byte * 32)]
    _anonymous_ = ("u",)
    _fields_ = [("type", ctypes.c_ulong), ("u", _U)]


def _send_unicode(text: str) -> None:
    for ch in text:
        if ch == "\n":
            win.press_key(0x0D)
            continue
        raw = ch.encode("utf-16-le")  # emoji become two UTF-16 units
        units = [int.from_bytes(raw[i:i + 2], "little") for i in range(0, len(raw), 2)]
        for u in units:
            down = _INPUT(type=1)
            down.ki = _KEYBDINPUT(0, u, KEYEVENTF_UNICODE, 0, None)
            up = _INPUT(type=1)
            up.ki = _KEYBDINPUT(0, u, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, 0, None)
            arr = (_INPUT * 2)(down, up)
            ctypes.windll.user32.SendInput(2, arr, ctypes.sizeof(_INPUT))
        time.sleep(0.004)


def _focus_target(window: str):
    if window:
        w = win.find_window(window)
        if not w:
            raise ToolError(f"I don't see an open window for '{window}'.")
        win.focus(w["hwnd"])
        time.sleep(0.4)
        return w["title"]
    return "the active window"


@tool("Type text into an app, like a person typing. Optionally bring a window to the front first.",
      {"text": ("string", "What to type"),
       "window": ("string", "App/window to type into, e.g. 'notepad'. Empty = active window", False)},
      risk=CHANGE)
def type_text(text: str, window: str = "") -> Result:
    win.require_windows()
    where = _focus_target(window)
    _send_unicode(text)
    return Result(f"Typed {len(text)} characters into {where}.")


@tool("Press a keyboard shortcut like 'ctrl+s', 'alt+tab', 'enter' or 'ctrl+shift+n'.",
      {"keys": ("string", "Keys joined by +"),
       "window": ("string", "App/window to send it to. Empty = active window", False)},
      risk=CHANGE)
def press_keys(keys: str, window: str = "") -> Result:
    win.require_windows()
    where = _focus_target(window)
    codes = []
    for k in keys.lower().replace(" ", "").split("+"):
        if k in VK:
            codes.append(VK[k])
        elif len(k) == 1 and k.isalnum():
            codes.append(ord(k.upper()))
        else:
            raise ToolError(f"I don't know the key '{k}'.")
    for c in codes:
        win.user32.keybd_event(c, 0, 0, 0)
    for c in reversed(codes):
        win.user32.keybd_event(c, 0, KEYEVENTF_KEYUP, 0)
    return Result(f"Pressed {keys} in {where}.")
