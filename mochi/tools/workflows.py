"""Saved multi-step workflows ("routines") the user can rerun by name.

A workflow is a list of plain-language steps, e.g.
    1. create_folder {"path": "Desktop/{project}"}
    2. open_in_app {"app": "vs code", "path": "Desktop/{project}"}
    3. write_text_file {"path": "Desktop/{project}/main.py", "content": "print('hi')"}
Running one hands the steps back to the agent, which does them with its normal tools,
so every step still goes through the usual permission checks, log and undo.
Words in {braces} are filled in when it runs ("run start project with project=Snake").
"""
import json
import re

from mochi.services import store
from mochi.tools import CHANGE, CONTEXT, Result, ToolError, tool

FILE = "workflows.json"
# Calls that only look things up aren't worth replaying.
SKIP_PREFIXES = ("list_", "read_", "find_", "gmail_list", "gmail_read", "calendar_events",
                 "browser_read", "browser_look")
SKIP = {"undo_last_action", "save_workflow", "run_workflow", "list_workflows", "delete_workflow",
        "look_at_screen", "system_status", "web_search", "my_habits"}


def load() -> dict:
    return store.load(FILE, {})


def names() -> list:
    return sorted(load())


def _key(name: str) -> str:
    return re.sub(r"\s+", " ", (name or "").strip().lower())


def steps_from_calls(calls: list) -> list:
    out = []
    for name, args in calls:
        if name in SKIP or name.startswith(SKIP_PREFIXES):
            continue
        out.append(f"{name} {json.dumps(args, ensure_ascii=False)}")
    return out


@tool("Save a named workflow (routine) the user can rerun later, e.g. 'start project'. Either give "
      "the steps, or set use_last_task=true to save what Mochi just did in the previous task. "
      "Put changeable parts in {braces}, like Desktop/{project}.",
      {"name": ("string", "Short name to run it by"),
       "description": ("string", "One line about what it does"),
       "steps": ("array", "The steps in order, in plain words or as 'tool_name {json args}'", False),
       "use_last_task": ("boolean", "Save the tool steps of Mochi's previous task", False)},
      risk=CHANGE,
      explain=lambda a: f"Save a routine called \"{a.get('name')}\"")
def save_workflow(name: str, description: str = "", steps: list = None,
                  use_last_task: bool = False) -> Result:
    key = _key(name)
    if not key:
        raise ToolError("The workflow needs a name.")
    steps = [s for s in (steps or []) if str(s).strip()]
    if use_last_task and not steps:
        steps = steps_from_calls(CONTEXT.get("last_task_calls", []))
        if not steps:
            raise ToolError("My previous task didn't have any steps worth saving. Tell me the steps.")
    if not steps:
        raise ToolError("Give me the steps, or use_last_task=true.")
    with store.LOCK:
        flows = load()
        old = flows.get(key)
        flows[key] = {"name": name.strip(), "description": description.strip(), "steps": steps}
        store.save(FILE, flows)

    def undo():
        with store.LOCK:
            f = load()
            if old:
                f[key] = old
            else:
                f.pop(key, None)
            store.save(FILE, f)
        return f"Put the \"{name}\" routine back how it was." if old else f"Removed the \"{name}\" routine."
    holes = sorted(set(re.findall(r"\{(\w+)\}", " ".join(steps))))
    extra = f" When running it, the user can fill in: {', '.join(holes)}." if holes else ""
    listing = "\n".join(f"{i}. {s}" for i, s in enumerate(steps, 1))
    return Result(f"Saved the routine \"{name}\" with {len(steps)} steps:\n{listing}\n{extra}",
                  undo=undo, undo_label=f"remove the \"{name}\" routine")


@tool("List the user's saved workflows (routines).")
def list_workflows() -> Result:
    flows = load()
    if not flows:
        return Result("No routines saved yet.")
    return Result("Saved routines:\n" + "\n".join(
        f"- {f['name']}: {f.get('description') or ''} ({len(f['steps'])} steps)" for f in flows.values()))


@tool("Run a saved workflow by name. Returns its steps; then do every step in order with your "
      "tools, checking each result.",
      {"name": ("string", "The routine's name"),
       "inputs": ("string", "Values for the {blanks}, like 'project=Snake, lang=python'", False)})
def run_workflow(name: str, inputs: str = "") -> Result:
    flows = load()
    key = _key(name)
    flow = flows.get(key)
    if flow is None:
        close = [k for k in flows if key in k or k in key]
        if len(close) == 1:
            flow = flows[close[0]]
        else:
            raise ToolError(f"There's no routine called \"{name}\". Saved: {', '.join(flows) or 'none'}.")
    values = {}
    for part in re.split(r"[,;]\s*", inputs or ""):
        if "=" in part:
            k, v = part.split("=", 1)
            values[k.strip()] = v.strip()
    steps = [re.sub(r"\{(\w+)\}", lambda m: values.get(m.group(1), m.group(0)), s) for s in flow["steps"]]
    missing = sorted(set(re.findall(r"\{(\w+)\}", " ".join(steps))))
    if missing:
        return Result(f"The routine \"{flow['name']}\" needs: {', '.join(missing)}. Ask the user for "
                      "them, then call run_workflow again with inputs.")
    listing = "\n".join(f"{i}. {s}" for i, s in enumerate(steps, 1))
    return Result(f"Routine \"{flow['name']}\". Do these steps now, in order, using your tools "
                  f"(adapt if something's already done):\n{listing}")


@tool("Delete a saved workflow (routine).",
      {"name": ("string", "The routine's name")}, risk=CHANGE)
def delete_workflow(name: str) -> Result:
    key = _key(name)
    with store.LOCK:
        flows = load()
        old = flows.pop(key, None)
        if old is None:
            raise ToolError(f"There's no routine called \"{name}\".")
        store.save(FILE, flows)

    def undo():
        with store.LOCK:
            f = load()
            f[key] = old
            store.save(FILE, f)
        return f"Brought back the \"{old['name']}\" routine."
    return Result(f"Deleted the \"{old['name']}\" routine.", undo=undo,
                  undo_label=f"bring back the \"{old['name']}\" routine")
