"""Tools to show or clear what Mochi has learned about the user's habits."""
from mochi.services import habits
from mochi.tools import CHANGE, Result, tool


@tool("Show what Mochi has learned about the user's habits: favourite apps, when they're used, and "
      "tasks the user often asks for.")
def my_habits() -> Result:
    fav = habits.favourite_apps(8)
    if not fav:
        return Result("I haven't learned any habits yet (or learning is turned off).")
    lines = [f"- {name}: about {mins} minutes, mostly {when}" for name, mins, when in fav]
    start = habits.start_of_day_apps()
    if start:
        lines.append("Usually opened first thing: " + ", ".join(start))
    often = sorted(habits.load()["requests"].values(), key=lambda r: -r["count"])[:5]
    lines += [f"- Often asked: \"{r['text']}\" ({r['count']}x)" for r in often if r["count"] > 1]
    return Result("What I've learned:\n" + "\n".join(lines))


@tool("Forget everything Mochi has learned about the user's habits (apps and frequent tasks).",
      risk=CHANGE, explain=lambda a: "Forget all the habits I've learned")
def forget_habits() -> Result:
    old = habits.load()
    habits.forget()
    from mochi.services import store

    def undo():
        store.save(habits.FILE, old)
        return "Brought my habit memory back."
    return Result("Done, I've forgotten your habits.", undo=undo, undo_label="bring the habits back")
