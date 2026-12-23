"""What Mochi remembers: recent conversation and lasting facts about the user.

Stored as plain JSON in the project's ``data`` folder so the user can read,
edit or delete it at any time.
"""
import json
import re
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
HISTORY_FILE = DATA_DIR / "history.json"
FACTS_FILE = DATA_DIR / "memory.json"

REMEMBER = re.compile(r"^\s*(?:mochi[,!]?\s*)?(?:please\s+)?remember\s+(?:that\s+)?(.+)$", re.I)
FORGET_ALL = re.compile(r"^\s*(?:mochi[,!]?\s*)?forget\s+everything\b", re.I)
RECALL = re.compile(r"what do you (?:remember|know) about me", re.I)


def _load(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _save(path: Path, value) -> None:
    DATA_DIR.mkdir(exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


class Memory:
    def __init__(self, max_turns: int = 20):
        self.max_turns = max_turns
        self.history = _load(HISTORY_FILE, [])
        self.facts = _load(FACTS_FILE, [])

    # ------------------------------------------------------- conversation
    def add_turn(self, role: str, content: str) -> None:
        self.history.append({"role": role, "content": content})
        self.history = self.history[-self.max_turns * 2:]
        _save(HISTORY_FILE, self.history)

    def clear_history(self) -> None:
        self.history = []
        _save(HISTORY_FILE, self.history)

    # -------------------------------------------------------------- facts
    def add_fact(self, fact: str) -> None:
        fact = fact.strip().rstrip(".")
        if fact and fact.lower() not in (f.lower() for f in self.facts):
            self.facts.append(fact)
            _save(FACTS_FILE, self.facts)

    def clear_facts(self) -> None:
        self.facts = []
        _save(FACTS_FILE, self.facts)

    # ------------------------------------------------- explicit commands
    def handle_command(self, text: str):
        """Return Mochi's reply for a memory command, or None if it isn't one."""
        if m := REMEMBER.match(text):
            fact = m.group(1).strip()
            # "remember my birthday is ..." reads better stored as "Sam's birthday is ..."
            from mochi import config
            name = config.name()
            fact = re.sub(r"^(?:i am|i'm)\b", f"{name} is", fact, flags=re.I)
            fact = re.sub(r"^my\b", f"{name}'s", fact, flags=re.I)
            fact = re.sub(r"^i\b", name, fact, flags=re.I)
            self.add_fact(fact)
            return "Got it, I'll remember that! 📝"
        if FORGET_ALL.match(text):
            self.clear_facts()
            self.clear_history()
            return "Okay, I've forgotten everything. Fresh start! 🌱"
        if RECALL.search(text):
            if not self.facts:
                return ("I don't have anything saved yet. Tell me \"remember that ...\" "
                        "and I'll keep it in mind.")
            return "Here's what I remember:\n" + "\n".join(f"• {f}" for f in self.facts)
        return None
