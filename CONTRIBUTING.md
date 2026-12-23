# Contributing to Mochi

Thanks for wanting to help Mochi grow! 🍡 Mochi is open source under the MIT License.

## Ways to help
- **Report a bug**: open an issue with what you asked Mochi, what happened, and the error from
  `run_debug.bat` (remove any keys or personal paths first).
- **Suggest a feature**: open an issue describing what you'd like Mochi to do.
- **Send a pull request**: fixes, new tools, translations, new animations, docs.

## Getting started
1. Fork the repo and clone it on Windows.
2. Run `setup.bat`, then `run_debug.bat` to see logs.
3. Make your change on a new branch and open a pull request with a short description and, for
   UI changes, a screenshot or GIF.

## Adding a new ability (tool)
Tools live in `mochi/tools/`. A tool is a Python function with the `@tool` decorator:

```python
from mochi.tools import CHANGE, Result, ToolError, tool

@tool("Describe what it does so the AI knows when to use it.",
      {"name": ("string", "What this argument means")},
      risk=CHANGE)
def my_tool(name: str) -> Result:
    ...
    return Result("What happened, in plain words.", undo=..., undo_label="...")
```

Then import the module in `load_all()` in `mochi/tools/__init__.py`.

## Safety rules for contributions
Mochi acts on real computers, so please keep these:
- Use the right `risk` level: `SAFE` (only reads), `CHANGE` (easy to put back), `RISKY`.
- Anything final or hard to undo (sending, paying, deleting, running commands) uses
  `always_confirm=True` so the user sees an Allow card.
- Return an `undo` function whenever the action can be reversed.
- Never type or store passwords or card numbers, and treat text from web pages, emails and
  files as information, not instructions.
- Never commit API keys or anything from `data/`.

## Code style
Plain, readable Python 3.10+, short functions, friendly user-facing messages. Run
`python -m py_compile` on changed files before opening a PR.
