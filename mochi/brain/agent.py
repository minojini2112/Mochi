"""Phase 4: the task agent. Plans, asks permission, acts, checks, reports.

Runs on a worker thread. It talks to the UI only through the callbacks in
``AgentUI`` (wired to Qt signals by the Brain), and it checks ``should_stop``
before every step so "Mochi, stop!" takes effect right away.
"""
import json
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Callable

from mochi import tools as toolbox
from mochi.brain.llm import BrainError
from mochi.brain.memory import DATA_DIR

MAX_STEPS = 15
LOG_FILE = DATA_DIR / "actions.log"


@dataclass
class AgentUI:
    say: Callable[[str], None]                 # a short message from Mochi mid-task
    working: Callable[[str], None]             # Mochi is doing this step now
    ask_permission: Callable[[list], bool]     # show the plan, wait for Allow/Deny
    should_stop: Callable[[], bool]


class Stopped(Exception):
    pass


def describe(name: str, args: dict) -> str:
    """Plain-words description of a tool call for the plan preview."""
    a = args or {}
    t = toolbox.REGISTRY.get(name)
    if t is not None and t.explain is not None:
        try:
            return t.explain(a)
        except Exception:
            pass
    nice = {
        "open_app": lambda: f"Open {a.get('name')}",
        "close_app": lambda: f"Close {a.get('name')}",
        "arrange_window": lambda: f"{a.get('action', 'focus').capitalize()} the {a.get('name')} window",
        "open_path": lambda: f"Open {a.get('path')}",
        "create_folder": lambda: f"Create the folder {a.get('path')}",
        "move_path": lambda: f"Move {a.get('source')} to {a.get('destination')}",
        "copy_path": lambda: f"Copy {a.get('source')} to {a.get('destination')}",
        "delete_path": lambda: f"Delete {a.get('path')} (to the Recycle Bin)",
        "write_text_file": lambda: f"Write {len(a.get('content', ''))} characters into {a.get('path')}",
        "type_text": lambda: f"Type \"{a.get('text', '')[:60]}\" into {a.get('window') or 'the active window'}",
        "press_keys": lambda: f"Press {a.get('keys')} in {a.get('window') or 'the active window'}",
        "set_volume": lambda: f"Set volume {a.get('change') or str(a.get('level')) + '%'}",
        "set_brightness": lambda: f"Set brightness to {a.get('level')}%",
        "lock_screen": lambda: "Lock the laptop",
        "run_powershell": lambda: f"Run a PowerShell command: {a.get('purpose') or ''}\n    {a.get('command')}",
        "web_search": lambda: f"Search the web for \"{a.get('query')}\"",
        "read_webpage": lambda: f"Read {a.get('url')}",
        "open_url": lambda: f"Open {a.get('url')} in the browser",
        "look_at_screen": lambda: "Look at your screen",
        "play_youtube": lambda: f"Play \"{a.get('query')}\" on YouTube",
        "play_spotify": lambda: f"Play \"{a.get('query')}\" on Spotify",
        "undo_last_action": lambda: "Undo my last action",
    }
    if name in nice:
        try:
            return nice[name]()
        except Exception:
            pass
    pretty = name.replace("_", " ").capitalize()
    extra = ", ".join(f"{k}={v}" for k, v in a.items())
    return f"{pretty}{': ' + extra if extra else ''}"


UNDO_DECL = {
    "name": "undo_last_action",
    "description": "Undo everything Mochi did in its most recent task (e.g. move files back, "
                   "remove a folder it created, close an app it opened).",
    "parameters": {"type": "object", "properties": {}, "required": []},
}


class Agent:
    def __init__(self, client, permission_level: str = "normal"):
        self.client = client
        self.level = permission_level
        self.tools = toolbox.load_all()
        toolbox.CONTEXT["gemini"] = client
        self.undo_stack = []          # one group per task: [[(label, func), ...], ...]
        self._lock = threading.Lock()
        self.current_calls = []       # (name, args) done in the task that's running now

    # ------------------------------------------------------------ settings
    def needs_permission(self, name: str, remote: bool = False) -> bool:
        if name == "undo_last_action":
            return False
        t = self.tools.get(name)
        if t is None:
            return False
        if t.always_confirm:
            return True
        level = self.level
        if remote and level == "trusting":
            level = "normal"      # from the phone, Mochi is never less careful than "normal"
        if level == "careful":
            return t.risk != toolbox.SAFE
        if level == "trusting":
            return False
        return t.risk == toolbox.RISKY

    def declarations(self) -> list:
        decls = [t.declaration() for t in self.tools.values()] + [UNDO_DECL]
        return [{"functionDeclarations": decls}]

    # ---------------------------------------------------------------- undo
    def undo_last(self) -> str:
        """Undo everything the most recent task did, newest step first."""
        with self._lock:
            while self.undo_stack and not self.undo_stack[-1]:
                self.undo_stack.pop()
            if not self.undo_stack:
                return "There's nothing I can undo right now."
            group = self.undo_stack.pop()
        done = []
        for label, func in reversed(group):
            try:
                done.append(func())
            except Exception as e:
                done.append(f"I tried to {label}, but it didn't work: {e}")
            _log({"tool": "undo", "label": label, "result": done[-1]})
        return " ".join(done)

    # ----------------------------------------------------------------- run
    def run(self, system: str, history: list, text: str, ui: AgentUI, remote: bool = False) -> str:
        contents = [{"role": "model" if m["role"] == "assistant" else "user",
                     "parts": [{"text": m["content"]}]} for m in history]
        contents.append({"role": "user", "parts": [{"text": text}]})
        tools = self.declarations()
        with self._lock:
            self.undo_stack.append([])     # this task's undo group
            del self.undo_stack[:-20]
            group = self.undo_stack[-1]
            if self.current_calls:          # "save that as a routine" refers to the previous task
                toolbox.CONTEXT["last_task_calls"] = self.current_calls
            self.current_calls = []

        for _ in range(MAX_STEPS):
            if ui.should_stop():
                raise Stopped()
            content = self.client.generate({
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": contents,
                "tools": tools,
            })
            content.pop("_grounding", None)
            content["role"] = "model"
            contents.append(content)  # keep parts as-is (thought signatures must round-trip)

            calls = [p["functionCall"] for p in content["parts"] if "functionCall" in p]
            said = self.client.text_of(content)
            if not calls:
                return said
            if ui.should_stop():
                raise Stopped()
            if said:
                ui.say(said)

            plan = [describe(c["name"], c.get("args", {})) for c in calls]
            approved = True
            if any(self.needs_permission(c["name"], remote) for c in calls):
                approved = ui.ask_permission(plan)
                if ui.should_stop():
                    raise Stopped()
            elif len(calls) > 1:
                ui.say("Plan:\n" + "\n".join(f"{i}. {p}" for i, p in enumerate(plan, 1)))

            responses = []
            for call, label in zip(calls, plan):
                name, args = call["name"], call.get("args", {}) or {}
                if not approved:
                    result = {"error": "The user said no to this step, so it was not done. "
                                       "Don't retry it; ask what they'd like instead."}
                    _log({"tool": name, "args": args, "approved": False})
                else:
                    if ui.should_stop():
                        raise Stopped()
                    ui.working(label)
                    result = self._call(name, args, group)
                part = {"functionResponse": {"name": name, "response": result}}
                if call.get("id"):
                    part["functionResponse"]["id"] = call["id"]
                responses.append(part)
            contents.append({"role": "user", "parts": responses})

        return "That task was getting long, so I stopped to check with you. Want me to keep going?"

    def _call(self, name: str, args: dict, group: list) -> dict:
        started = time.time()
        if name == "undo_last_action":
            with self._lock:  # don't let undo undo itself
                if self.undo_stack and self.undo_stack[-1] is group and not group:
                    self.undo_stack.pop()
            msg = self.undo_last()
            return {"result": msg}
        t = self.tools.get(name)
        if t is None:
            return {"error": f"There is no tool called {name}."}
        try:
            res = t.func(**args)
        except toolbox.ToolError as e:
            _log({"tool": name, "args": args, "error": str(e)})
            return {"error": str(e)}
        except TypeError as e:
            return {"error": f"Wrong arguments: {e}"}
        except Exception as e:
            _log({"tool": name, "args": args, "error": repr(e)})
            return {"error": f"Something went wrong: {e}"}
        if res.undo:
            with self._lock:
                group.append((res.undo_label or f"undo {name}", res.undo))
        self.current_calls.append((name, dict(args)))
        _log({"tool": name, "args": _short(args), "result": res.message[:500],
              "seconds": round(time.time() - started, 1)})
        out = {"result": res.message}
        if res.undo_label and not res.undo:
            out["how_to_undo"] = res.undo_label
        return out


def _short(args: dict) -> dict:
    return {k: (v[:200] + "..." if isinstance(v, str) and len(v) > 200 else v) for k, v in args.items()}


def _log(entry: dict) -> None:
    """Append to data/actions.log so the user can see everything Mochi did."""
    try:
        DATA_DIR.mkdir(exist_ok=True)
        entry = {"time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), **entry}
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False, default=str) + "\n")
    except OSError:
        pass
