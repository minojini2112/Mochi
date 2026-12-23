"""Volume, media, brightness, battery and other system controls."""
import ctypes
import os
import shutil
import subprocess
from datetime import datetime

from mochi.tools import CHANGE, RISKY, SAFE, Result, ToolError, tool, win

NO_WINDOW = 0x08000000
VK_VOLUME_MUTE, VK_VOLUME_DOWN, VK_VOLUME_UP = 0xAD, 0xAE, 0xAF
VK_MEDIA_NEXT, VK_MEDIA_PREV, VK_MEDIA_PLAY_PAUSE = 0xB0, 0xB1, 0xB3


def _ps(command: str, timeout: int = 30) -> subprocess.CompletedProcess:
    return subprocess.run(["powershell", "-NoProfile", "-Command", command],
                          capture_output=True, text=True, timeout=timeout,
                          creationflags=NO_WINDOW if win.IS_WINDOWS else 0)


@tool("Set the speaker volume to a level from 0 to 100, or change it up/down.",
      {"level": ("integer", "Target volume 0-100. Use -1 when only changing up/down", False),
       "change": ("string", "Optional: 'up' or 'down' to nudge by about 10", False)})
def set_volume(level: int = -1, change: str = "") -> Result:
    win.require_windows()
    if change in ("up", "down"):
        win.press_key(VK_VOLUME_UP if change == "up" else VK_VOLUME_DOWN, 5)
        return Result(f"Turned the volume {change}.")
    level = max(0, min(100, int(level)))
    win.press_key(VK_VOLUME_DOWN, 50)          # each key press is 2%
    win.press_key(VK_VOLUME_UP, round(level / 2))
    return Result(f"Volume set to about {level}%.")


@tool("Mute or unmute the sound (toggles).")
def toggle_mute() -> Result:
    win.require_windows()
    win.press_key(VK_VOLUME_MUTE)
    return Result("Toggled mute.")


@tool("Control music/video playback: play_pause, next or previous.",
      {"action": ("string", "play_pause, next or previous")})
def media_control(action: str) -> Result:
    win.require_windows()
    key = {"next": VK_MEDIA_NEXT, "previous": VK_MEDIA_PREV}.get(action, VK_MEDIA_PLAY_PAUSE)
    win.press_key(key)
    return Result(f"Pressed {action}.")


@tool("Set screen brightness 0-100 (works on laptop screens).",
      {"level": ("integer", "Brightness 0-100")})
def set_brightness(level: int) -> Result:
    win.require_windows()
    level = max(0, min(100, int(level)))
    r = _ps(f"(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods)"
            f".WmiSetBrightness(1,{level})")
    if r.returncode != 0:
        raise ToolError("This screen doesn't let me change brightness.")
    return Result(f"Brightness set to {level}%.")


class _PowerStatus(ctypes.Structure):
    _fields_ = [("ACLineStatus", ctypes.c_byte), ("BatteryFlag", ctypes.c_byte),
                ("BatteryLifePercent", ctypes.c_byte), ("SystemStatusFlag", ctypes.c_byte),
                ("BatteryLifeTime", ctypes.c_ulong), ("BatteryFullLifeTime", ctypes.c_ulong)]


class _MemStatus(ctypes.Structure):
    _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]


@tool("Get the laptop's status: battery, charging, memory use, free disk space, date and time.")
def system_status() -> Result:
    lines = [f"Time: {datetime.now():%A %d %B %Y, %I:%M %p}"]
    if win.IS_WINDOWS:
        ps = _PowerStatus()
        if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(ps)):
            pct = ps.BatteryLifePercent & 0xFF
            if pct != 255:
                plugged = "charging/plugged in" if ps.ACLineStatus == 1 else "on battery"
                lines.append(f"Battery: {pct}% ({plugged})")
        ms = _MemStatus()
        ms.dwLength = ctypes.sizeof(_MemStatus)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms)):
            lines.append(f"Memory in use: {ms.dwMemoryLoad}% of {ms.ullTotalPhys / 2**30:.1f} GB")
    for drive in (["C:\\", "D:\\"] if win.IS_WINDOWS else ["/"]):
        if os.path.exists(drive):
            u = shutil.disk_usage(drive)
            lines.append(f"Disk {drive} free: {u.free / 2**30:.0f} GB of {u.total / 2**30:.0f} GB")
    return Result("\n".join(lines))


SETTINGS_PAGES = {
    "wifi": "network-wifi", "bluetooth": "bluetooth", "display": "display", "sound": "sound",
    "battery": "batterysaver", "power": "powersleep", "apps": "appsfeatures",
    "updates": "windowsupdate", "wallpaper": "personalization-background",
    "background": "personalization-background", "notifications": "notifications",
    "storage": "storagesense", "privacy": "privacy", "mouse": "mousetouchpad",
    "keyboard": "keyboard", "date": "dateandtime", "night light": "nightlight",
}


@tool("Open a Windows Settings page, e.g. wifi, bluetooth, display, sound, battery, updates, wallpaper.",
      {"page": ("string", "Which settings page")})
def open_settings(page: str) -> Result:
    win.require_windows()
    key = page.lower().replace("-", " ").strip()
    target = SETTINGS_PAGES.get(key, key.replace(" ", ""))
    os.startfile(f"ms-settings:{target}")
    return Result(f"Opened Settings at '{page}'.")


@tool("Lock the laptop (the user will need their password/PIN).", risk=CHANGE)
def lock_screen() -> Result:
    win.require_windows()
    ctypes.windll.user32.LockWorkStation()
    return Result("Locked the screen.")


@tool("Run a PowerShell command on the user's laptop. Use only when no other tool can do the job. "
      "Always explain what the command does in the plan.",
      {"command": ("string", "The PowerShell command"),
       "purpose": ("string", "Plain-words explanation of what it does, shown to the user")},
      risk=RISKY, always_confirm=True)
def run_powershell(command: str, purpose: str = "") -> Result:
    win.require_windows()
    try:
        r = _ps(command, timeout=60)
    except subprocess.TimeoutExpired:
        raise ToolError("The command took longer than a minute, so I stopped waiting.")
    out = (r.stdout or "").strip()[-4000:]
    err = (r.stderr or "").strip()[-1500:]
    status = "succeeded" if r.returncode == 0 else f"failed (exit code {r.returncode})"
    return Result(f"Command {status}.\nOutput:\n{out or '(none)'}" + (f"\nErrors:\n{err}" if err else ""))
