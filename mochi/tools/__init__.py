"""Mochi's hands: every action Mochi can take on the laptop.

Each tool is a plain Python function registered with ``@tool``. The agent
turns the registry into Gemini function declarations, asks the user for
permission based on each tool's risk, runs it, logs it, and keeps undo info.

Risk levels:
    safe    reads or opens things; nothing is changed or lost
    change  changes something, but it is easy to put back
    risky   could lose work or data, or runs arbitrary commands

``always_confirm`` tools (final steps such as sending an email, placing an
order or running a command) always show the Allow card, whatever the level.
"""
from dataclasses import dataclass, field
from typing import Callable, Optional

SAFE, CHANGE, RISKY = "safe", "change", "risky"


class ToolError(Exception):
    """A failure Mochi should report back to the model in plain words."""


@dataclass
class Result:
    """What a tool hands back to the agent."""
    message: str
    undo: Optional[Callable[[], str]] = None   # function that reverses the action
    undo_label: str = ""
    data: dict = field(default_factory=dict)


@dataclass
class Tool:
    name: str
    description: str
    params: dict             # {name: (type, description[, required])}
    func: Callable
    risk: str = SAFE
    always_confirm: bool = False
    explain: Optional[Callable[[dict], str]] = None   # plain-words plan line for the preview

    def declaration(self) -> dict:
        props, required = {}, []
        for pname, spec in self.params.items():
            ptype, pdesc = spec[0], spec[1]
            req = spec[2] if len(spec) > 2 else True
            prop = {"type": ptype, "description": pdesc}
            if ptype == "array":
                prop["items"] = {"type": "string"}
            props[pname] = prop
            if req:
                required.append(pname)
        return {"name": self.name, "description": self.description,
                "parameters": {"type": "object", "properties": props, "required": required}}


REGISTRY: dict = {}

# Shared services the agent fills in at start-up (e.g. CONTEXT["gemini"] = GeminiClient).
CONTEXT: dict = {}


def tool(description: str, params: dict = None, risk: str = SAFE, always_confirm: bool = False,
         explain: Callable[[dict], str] = None):
    def wrap(func):
        REGISTRY[func.__name__] = Tool(func.__name__, description, params or {}, func,
                                       risk, always_confirm, explain)
        return func
    return wrap


def load_all() -> dict:
    """Import every tool module so they register themselves."""
    from mochi.tools import (apps, files, system, web, screen, keyboard, media,  # noqa: F401
                             browser, reminders, google, docs, workflows, habits)
    return REGISTRY
