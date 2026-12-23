"""Finding, opening and organising files and folders."""
import ctypes
import fnmatch
import os
import shutil
import time
from pathlib import Path

from mochi.tools import CHANGE, RISKY, SAFE, Result, ToolError, tool, win

HOME = Path.home()
KNOWN = {
    "desktop": HOME / "Desktop", "documents": HOME / "Documents", "downloads": HOME / "Downloads",
    "pictures": HOME / "Pictures", "music": HOME / "Music", "videos": HOME / "Videos",
    "home": HOME,
}
SKIP_DIRS = {"node_modules", ".git", "__pycache__", ".venv", "AppData", "$Recycle.Bin"}


def resolve(path: str) -> Path:
    """Understand 'Downloads', '~/x', 'desktop/notes.txt' and absolute paths."""
    p = (path or "").strip().strip('"')
    if not p:
        raise ToolError("No path given.")
    first, _, rest = p.replace("\\", "/").partition("/")
    if first.lower() in KNOWN:
        base = KNOWN[first.lower()]
        # OneDrive often moves Desktop/Documents
        alt = HOME / "OneDrive" / base.name
        if not base.exists() and alt.exists():
            base = alt
        return (base / rest) if rest else base
    return Path(os.path.expandvars(os.path.expanduser(p)))


def _size(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


@tool("Open a file or folder with its default app (e.g. 'Downloads', 'Documents/report.pdf').",
      {"path": ("string", "Folder name like Downloads/Desktop/Documents, or a full path")})
def open_path(path: str) -> Result:
    p = resolve(path)
    if not p.exists():
        raise ToolError(f"'{p}' doesn't exist.")
    win.require_windows()
    os.startfile(str(p))
    return Result(f"Opened {p}.")


@tool("List what's inside a folder (newest first).",
      {"folder": ("string", "Folder, e.g. Downloads or a full path"),
       "pattern": ("string", "Optional filter like *.pdf", False)})
def list_folder(folder: str, pattern: str = "*") -> Result:
    p = resolve(folder)
    if not p.is_dir():
        raise ToolError(f"'{p}' isn't a folder.")
    items = [x for x in p.iterdir() if fnmatch.fnmatch(x.name.lower(), (pattern or "*").lower())]
    items.sort(key=lambda x: x.stat().st_mtime, reverse=True)
    lines = []
    for x in items[:60]:
        st = x.stat()
        kind = "folder" if x.is_dir() else _size(st.st_size)
        lines.append(f"- {x.name} ({kind}, {time.strftime('%Y-%m-%d', time.localtime(st.st_mtime))})")
    more = f"\n...and {len(items) - 60} more" if len(items) > 60 else ""
    return Result(f"{p} has {len(items)} item(s):\n" + "\n".join(lines) + more)


@tool("Search for files or folders by name under a folder (default: the user's home folder).",
      {"name": ("string", "Part of the name, or a pattern like *.docx"),
       "folder": ("string", "Where to search, default home", False)})
def find_files(name: str, folder: str = "home") -> Result:
    root = resolve(folder or "home")
    pat = name.lower() if any(c in name for c in "*?") else f"*{name.lower()}*"
    hits, deadline = [], time.time() + 12
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
        for n in dirnames + filenames:
            if fnmatch.fnmatch(n.lower(), pat):
                hits.append(os.path.join(dirpath, n))
        if len(hits) >= 40 or time.time() > deadline:
            break
    if not hits:
        return Result(f"Found nothing matching '{name}' in {root}.")
    return Result(f"Found {len(hits)} match(es):\n" + "\n".join(f"- {h}" for h in hits))


@tool("Create a new folder.", {"path": ("string", "Folder to create, e.g. Desktop/Projects")},
      risk=CHANGE)
def create_folder(path: str) -> Result:
    p = resolve(path)
    if p.exists():
        return Result(f"{p} already exists.")
    p.mkdir(parents=True)

    def undo():
        if p.exists() and not any(p.iterdir()):
            p.rmdir()
            return f"Removed the folder {p}."
        return f"Left {p} in place because it's no longer empty."
    return Result(f"Created folder {p}. Verified: it exists.", undo, f"remove folder {p.name}")


@tool("Move or rename a file or folder.",
      {"source": ("string", "What to move"), "destination": ("string", "New path or target folder")},
      risk=CHANGE)
def move_path(source: str, destination: str) -> Result:
    src, dst = resolve(source), resolve(destination)
    if not src.exists():
        raise ToolError(f"'{src}' doesn't exist.")
    if dst.is_dir():
        dst = dst / src.name
    if dst.exists():
        raise ToolError(f"'{dst}' already exists, so I won't overwrite it.")
    dst.parent.mkdir(parents=True, exist_ok=True)
    final = Path(shutil.move(str(src), str(dst)))

    def undo():
        if src.exists():
            return f"Couldn't move back because {src} exists again."
        shutil.move(str(final), str(src))
        return f"Moved {final.name} back to {src.parent}."
    return Result(f"Moved to {final}. Verified: {'yes' if final.exists() else 'NOT found'}.",
                  undo, f"move {final.name} back")


@tool("Copy a file or folder.",
      {"source": ("string", "What to copy"), "destination": ("string", "New path or target folder")},
      risk=CHANGE)
def copy_path(source: str, destination: str) -> Result:
    src, dst = resolve(source), resolve(destination)
    if not src.exists():
        raise ToolError(f"'{src}' doesn't exist.")
    if dst.is_dir():
        dst = dst / src.name
    if dst.exists():
        raise ToolError(f"'{dst}' already exists, so I won't overwrite it.")
    if src.is_dir():
        shutil.copytree(src, dst)
    else:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)

    def undo():
        if dst.is_dir():
            shutil.rmtree(dst)
        elif dst.exists():
            dst.unlink()
        return f"Removed the copy {dst}."
    return Result(f"Copied to {dst}.", undo, f"remove copy {dst.name}")


def _recycle(path: Path) -> None:
    """Send to the Recycle Bin (so the user can restore it) instead of deleting forever."""
    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [("hwnd", ctypes.c_void_p), ("wFunc", ctypes.c_uint),
                    ("pFrom", ctypes.c_wchar_p), ("pTo", ctypes.c_wchar_p),
                    ("fFlags", ctypes.c_ushort), ("fAnyOperationsAborted", ctypes.c_int),
                    ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", ctypes.c_wchar_p)]
    FO_DELETE, FOF_ALLOWUNDO, FOF_NOCONFIRMATION, FOF_SILENT = 3, 0x40, 0x10, 0x4
    op = SHFILEOPSTRUCTW(None, FO_DELETE, str(path) + "\0", None,
                         FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT, 0, None, None)
    if ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op)) != 0:
        raise ToolError(f"Windows couldn't move {path} to the Recycle Bin.")


@tool("Delete a file or folder by moving it to the Recycle Bin (the user can restore it from there).",
      {"path": ("string", "File or folder to delete")}, risk=RISKY, always_confirm=True)
def delete_path(path: str) -> Result:
    win.require_windows()
    p = resolve(path)
    if not p.exists():
        raise ToolError(f"'{p}' doesn't exist.")
    if p in KNOWN.values() or len(p.parts) <= 2:
        raise ToolError(f"I won't delete {p}; it's an important system or home folder.")
    _recycle(p)
    return Result(f"Moved {p} to the Recycle Bin. Verified: {'gone' if not p.exists() else 'still there!'}.",
                  undo_label="restore it from the Recycle Bin (open the Recycle Bin, right-click, Restore)")


@tool("Read a text file (first part only for big files).",
      {"path": ("string", "Text file to read")})
def read_text_file(path: str) -> Result:
    p = resolve(path)
    if not p.is_file():
        raise ToolError(f"'{p}' isn't a file.")
    text = p.read_text(encoding="utf-8", errors="replace")
    cut = "\n[...file continues...]" if len(text) > 12000 else ""
    return Result(text[:12000] + cut)


@tool("Write text into a file (creates it, or replaces its contents; the old version can be undone).",
      {"path": ("string", "File to write, e.g. Desktop/notes.txt"),
       "content": ("string", "The full text to write")}, risk=CHANGE)
def write_text_file(path: str, content: str) -> Result:
    p = resolve(path)
    old = p.read_bytes() if p.is_file() else None
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")

    def undo():
        if old is None:
            p.unlink(missing_ok=True)
            return f"Deleted the new file {p.name}."
        p.write_bytes(old)
        return f"Put back the previous version of {p.name}."
    verb = "Replaced" if old is not None else "Created"
    return Result(f"{verb} {p} ({len(content)} characters).", undo,
                  f"undo writing {p.name}")
