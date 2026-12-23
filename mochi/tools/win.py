"""Small Windows helpers built on ctypes (no extra packages).

On other systems these return empty results so the rest of Mochi still loads.
"""
import ctypes
import os
import sys

IS_WINDOWS = sys.platform == "win32"

if IS_WINDOWS:
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    EnumWindowsProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

SW_MAXIMIZE, SW_MINIMIZE, SW_RESTORE = 3, 6, 9
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


def require_windows():
    from mochi.tools import ToolError
    if not IS_WINDOWS:
        raise ToolError("This only works on Windows.")


def _process_path(pid: int) -> str:
    h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(1024)
        if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return buf.value
        return ""
    finally:
        kernel32.CloseHandle(h)


def list_windows() -> list:
    """Visible top-level windows: [{hwnd, title, pid, exe}]."""
    if not IS_WINDOWS:
        return []
    out = []

    def cb(hwnd, _):
        if not user32.IsWindowVisible(hwnd):
            return True
        n = user32.GetWindowTextLengthW(hwnd)
        if n == 0:
            return True
        buf = ctypes.create_unicode_buffer(n + 1)
        user32.GetWindowTextW(hwnd, buf, n + 1)
        title = buf.value.strip()
        if not title or title in ("Program Manager", "Mochi"):
            return True
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        out.append({"hwnd": hwnd, "title": title, "pid": pid.value,
                    "exe": os.path.basename(_process_path(pid.value)).lower()})
        return True

    user32.EnumWindows(EnumWindowsProc(cb), 0)
    return out


def find_window(query: str):
    """Best window whose title or program name contains the query."""
    q = query.lower().strip()
    if not q:
        return None
    wins = list_windows()
    for w in wins:  # exact program name first
        if w["exe"].removesuffix(".exe") == q:
            return w
    for w in wins:
        if q in w["title"].lower() or q in w["exe"]:
            return w
    return None


def focus(hwnd) -> None:
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
    # Windows only lets the foreground app change focus; a tiny ALT tap unlocks it.
    user32.keybd_event(0x12, 0, 0, 0)
    user32.keybd_event(0x12, 0, 2, 0)
    user32.SetForegroundWindow(hwnd)


def show(hwnd, cmd: int) -> None:
    user32.ShowWindow(hwnd, cmd)


def foreground_rect():
    """(left, top, right, bottom, title) of the active window, or None."""
    if not IS_WINDOWS:
        return None
    hwnd = user32.GetForegroundWindow()
    rect = wintypes.RECT()
    if not hwnd or not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        return None
    n = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    return rect.left, rect.top, rect.right, rect.bottom, buf.value


def press_key(vk: int, times: int = 1) -> None:
    for _ in range(times):
        user32.keybd_event(vk, 0, 0, 0)
        user32.keybd_event(vk, 0, 2, 0)


def foreground_window():
    """{hwnd, title, pid, exe} of the active window, or None."""
    if not IS_WINDOWS:
        return None
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return None
    n = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return {"hwnd": hwnd, "title": buf.value.strip(), "pid": pid.value,
            "exe": os.path.basename(_process_path(pid.value)).lower()}


class _LastInput(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]


def idle_seconds() -> float:
    """Seconds since the user last touched the keyboard or mouse (0 if unknown)."""
    if not IS_WINDOWS:
        return 0.0
    info = _LastInput(ctypes.sizeof(_LastInput), 0)
    if not user32.GetLastInputInfo(ctypes.byref(info)):
        return 0.0
    return max(0, (kernel32.GetTickCount() - info.dwTime) & 0xFFFFFFFF) / 1000.0


class _PowerStatus(ctypes.Structure):
    _fields_ = [("ACLineStatus", ctypes.c_byte), ("BatteryFlag", ctypes.c_byte),
                ("BatteryLifePercent", ctypes.c_byte), ("SystemStatusFlag", ctypes.c_byte),
                ("BatteryLifeTime", ctypes.c_ulong), ("BatteryFullLifeTime", ctypes.c_ulong)]


def battery():
    """(percent, plugged_in) or None when there's no battery."""
    if not IS_WINDOWS:
        return None
    ps = _PowerStatus()
    if not kernel32.GetSystemPowerStatus(ctypes.byref(ps)):
        return None
    pct = ps.BatteryLifePercent & 0xFF
    if pct == 255 or (ps.BatteryFlag & 0xFF) == 128:   # unknown / no battery
        return None
    return pct, ps.ACLineStatus == 1
