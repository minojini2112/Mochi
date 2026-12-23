"""Opening, closing and arranging apps and windows."""
import difflib
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

from mochi.tools import CHANGE, SAFE, Result, ToolError, tool, win

NO_WINDOW = 0x08000000

# Friendly names -> something Windows can start directly.
ALIASES = {
    "notepad": "notepad.exe", "calculator": "calc.exe", "calc": "calc.exe",
    "paint": "mspaint.exe", "file explorer": "explorer.exe", "explorer": "explorer.exe",
    "files": "explorer.exe", "command prompt": "cmd.exe", "cmd": "cmd.exe",
    "terminal": "wt.exe", "powershell": "powershell.exe", "task manager": "taskmgr.exe",
    "settings": "ms-settings:", "control panel": "control.exe", "camera": "microsoft.windows.camera:",
    "clock": "ms-clock:", "alarms": "ms-clock:", "store": "ms-windows-store:",
    "microsoft store": "ms-windows-store:", "photos": "ms-photos:", "snipping tool": "ms-screenclip:",
    "edge": "msedge", "microsoft edge": "msedge", "chrome": "chrome", "google chrome": "chrome",
    "vs code": "code", "vscode": "code", "visual studio code": "code",
    "word": "winword", "excel": "excel", "powerpoint": "powerpnt", "outlook": "outlook",
    "spotify": "spotify:", "whatsapp": "whatsapp:",
}

_start_apps = None


def _start_menu_apps() -> list:
    """[(name, launch_target)] from the Start menu, cached after the first call."""
    global _start_apps
    if _start_apps is not None:
        return _start_apps
    apps = []
    if win.IS_WINDOWS:
        try:
            out = subprocess.run(
                ["powershell", "-NoProfile", "-Command",
                 "Get-StartApps | Select-Object Name, AppID | ConvertTo-Json -Compress"],
                capture_output=True, text=True, timeout=20, creationflags=NO_WINDOW).stdout
            for a in json.loads(out or "[]"):
                apps.append((a["Name"], f"shell:AppsFolder\\{a['AppID']}"))
        except (OSError, ValueError, subprocess.TimeoutExpired):
            pass
        roots = [Path(os.environ.get("ProgramData", "")) / "Microsoft/Windows/Start Menu/Programs",
                 Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs",
                 Path.home() / "Desktop"]
        for root in roots:
            if root.exists():
                for lnk in root.rglob("*.lnk"):
                    apps.append((lnk.stem, str(lnk)))
    _start_apps = apps
    return apps


def _resolve(name: str):
    """Find what to launch for a spoken app name. Returns (display_name, target)."""
    key = name.lower().strip().removesuffix(".exe")
    apps = _start_menu_apps()
    names = [a[0].lower() for a in apps]
    if key in names:
        return apps[names.index(key)]
    if key in ALIASES:
        return name, ALIASES[key]
    starts = [a for a in apps if a[0].lower().startswith(key)]
    if starts:
        return min(starts, key=lambda a: len(a[0]))
    contains = [a for a in apps if key in a[0].lower()]
    if contains:
        return min(contains, key=lambda a: len(a[0]))
    close = difflib.get_close_matches(key, names, n=1, cutoff=0.75)
    if close:
        return apps[names.index(close[0])]
    exe = shutil.which(key)
    if exe:
        return name, exe
    return None


def _launch(target: str) -> None:
    if target.startswith("shell:AppsFolder"):
        subprocess.Popen(["explorer.exe", target])
    elif target.endswith(":") or target.endswith(".lnk") or os.path.exists(target):
        os.startfile(target)
    else:  # program on PATH or registered with Windows ("chrome", "winword")
        try:
            os.startfile(target)
        except OSError:
            subprocess.Popen(["cmd", "/c", "start", "", target], creationflags=NO_WINDOW)


@tool("Open (launch) an app on the user's laptop by name, e.g. 'notepad', 'spotify', 'chrome', "
      "'calculator', 'settings', 'whatsapp'. Checks that a window appeared.",
      {"name": ("string", "The app's name as the user says it")})
def open_app(name: str) -> Result:
    win.require_windows()
    found = _resolve(name)
    if not found:
        raise ToolError(f"I couldn't find an app called '{name}' on this laptop.")
    display, target = found
    before = {w["hwnd"] for w in win.list_windows()}
    try:
        _launch(target)
    except OSError as e:
        raise ToolError(f"Windows couldn't start {display}: {e}")
    # Verify: wait for a new window (or an existing one for single-window apps).
    words = [w for w in display.lower().split() if len(w) > 2] or [display.lower()]
    for _ in range(16):
        time.sleep(0.5)
        for w in win.list_windows():
            title = w["title"].lower()
            if w["hwnd"] not in before or any(x in title or x in w["exe"] for x in words):
                if w["hwnd"] in before and not any(x in title for x in words):
                    continue
                hwnd = w["hwnd"]
                return Result(f"Opened {display}. Verified: a window titled '{w['title']}' is open.",
                              undo=lambda: _close_hwnd(hwnd, display), undo_label=f"close {display}")
    return Result(f"Started {display}, but I couldn't see its window yet. It may still be loading "
                  "or it opened in the background.")


def _close_hwnd(hwnd, label) -> str:
    win.user32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE: polite, app may ask to save
    return f"Closed {label}."


@tool("Close an open app or window politely (the app can still ask to save work).",
      {"name": ("string", "App name or part of the window title")}, risk=CHANGE)
def close_app(name: str) -> Result:
    win.require_windows()
    w = win.find_window(name)
    if not w:
        raise ToolError(f"I don't see an open window for '{name}'.")
    _close_hwnd(w["hwnd"], w["title"])
    time.sleep(1.0)
    still = any(x["hwnd"] == w["hwnd"] for x in win.list_windows())
    if still:
        return Result(f"Asked '{w['title']}' to close, but it's still open. It may be asking to save.")
    return Result(f"Closed '{w['title']}'. Verified: the window is gone.")


@tool("List the windows/apps that are open right now.")
def list_open_windows() -> Result:
    win.require_windows()
    wins = win.list_windows()
    if not wins:
        return Result("No app windows are open.")
    lines = [f"- {w['title']} ({w['exe']})" for w in wins[:40]]
    return Result("Open windows:\n" + "\n".join(lines))


@tool("Bring an open window to the front, or minimize, maximize or restore it.",
      {"name": ("string", "App name or part of the window title"),
       "action": ("string", "One of: focus, minimize, maximize, restore")})
def arrange_window(name: str, action: str = "focus") -> Result:
    win.require_windows()
    w = win.find_window(name)
    if not w:
        raise ToolError(f"I don't see an open window for '{name}'.")
    action = action.lower()
    if action == "minimize":
        win.show(w["hwnd"], win.SW_MINIMIZE)
    elif action == "maximize":
        win.show(w["hwnd"], win.SW_MAXIMIZE)
        win.focus(w["hwnd"])
    elif action == "restore":
        win.show(w["hwnd"], win.SW_RESTORE)
    else:
        win.focus(w["hwnd"])
    return Result(f"Done: {action} '{w['title']}'.")


@tool("Minimize every window to show the desktop.")
def show_desktop() -> Result:
    win.require_windows()
    # Win+D
    win.user32.keybd_event(0x5B, 0, 0, 0)
    win.user32.keybd_event(0x44, 0, 0, 0)
    win.user32.keybd_event(0x44, 0, 2, 0)
    win.user32.keybd_event(0x5B, 0, 2, 0)
    return Result("Showing the desktop.")


@tool("Open a folder or file in a specific app, e.g. a project folder in VS Code, or a file in "
      "Notepad.",
      {"app": ("string", "The app, e.g. 'vs code', 'notepad', 'explorer'"),
       "path": ("string", "Folder or file, e.g. Desktop/Snake")},
      explain=lambda a: f"Open {a.get('path')} in {a.get('app')}")
def open_in_app(app: str, path: str) -> Result:
    from mochi.tools.files import resolve
    win.require_windows()
    p = resolve(path)
    if not p.exists():
        raise ToolError(f"'{p}' doesn't exist.")
    key = app.lower().strip()
    if key in ("vs code", "vscode", "code", "visual studio code"):
        exe = shutil.which("code") or shutil.which("code.cmd")
        guess = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/Microsoft VS Code/Code.exe"
        if guess.exists():
            subprocess.Popen([str(guess), str(p)], creationflags=NO_WINDOW)
        elif exe:
            subprocess.Popen(["cmd", "/c", "code", str(p)], creationflags=NO_WINDOW)
        else:
            raise ToolError("I couldn't find VS Code on this laptop.")
        return Result(f"Opened {p} in VS Code.")
    if key in ("explorer", "file explorer", "files"):
        subprocess.Popen(["explorer.exe", str(p)])
        return Result(f"Opened {p} in File Explorer.")
    target = ALIASES.get(key) or shutil.which(key)
    found = None if target else _resolve(app)
    target = target or (found[1] if found else None)
    if not target or target.endswith(":") or target.startswith("shell:"):
        raise ToolError(f"I can't open files in {app} directly. Try open_path instead.")
    subprocess.Popen(["cmd", "/c", "start", "", target, str(p)], creationflags=NO_WINDOW)
    return Result(f"Opened {p} in {app}.")
