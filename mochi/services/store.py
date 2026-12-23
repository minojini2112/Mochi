"""Tiny JSON file helpers shared by the background services (thread-safe)."""
import json
import threading

from mochi.brain.memory import DATA_DIR

LOCK = threading.RLock()


def load(name: str, default):
    with LOCK:
        try:
            return json.loads((DATA_DIR / name).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return default


def save(name: str, value) -> None:
    with LOCK:
        DATA_DIR.mkdir(exist_ok=True)
        path = DATA_DIR / name
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(path)
