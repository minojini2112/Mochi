"""Mochi's brain: turns what the user says into a reply, off the UI thread.

The UI connects to the signals and never waits on the model, so Mochi keeps
animating while it thinks.
"""
import re
import threading

from PySide6.QtCore import QObject, Signal

from mochi import config
from mochi.brain import persona
from mochi.brain.agent import Agent, AgentUI, Stopped
from mochi.brain.llm import BrainError, GeminiClient, OllamaClient
from mochi.brain.memory import Memory
from mochi.services import habits

INSTALL_HELP = (
    "I can't find my brain yet, {user}! 🧠 Please install Ollama from https://ollama.com/download, "
    "then double-click setup_brain.bat in my folder. After that, just talk to me again."
)
NOT_RUNNING_HELP = (
    "My brain (Ollama) isn't answering, {user}. Open the Ollama app from the Start menu, "
    "wait a few seconds, and try again."
)
MODEL_HELP = (
    "I need to download my brain model \"{model}\" first. Double-click setup_brain.bat in my "
    "folder (or run: ollama pull {model}), then try again."
)


class Brain(QObject):
    """Signals are emitted from a worker thread; Qt delivers them on the UI thread."""

    started = Signal(int)            # request id: Mochi begins thinking
    chunk = Signal(int, str)         # request id, piece of reply text
    finished = Signal(int, str)      # request id, full reply
    failed = Signal(int, str)        # request id, friendly error message
    status = Signal(str)             # "ready", "starting", "offline", "no_model", "no_key"
    progress = Signal(int, str)      # request id, something Mochi says mid-task
    working = Signal(int, str)       # request id, the step Mochi is doing now
    permission = Signal(int, list)   # request id, plan lines needing the user's OK
    stopped = Signal(int)            # request id: the user said stop

    def __init__(self, parent=None):
        super().__init__(parent)
        s = config.brain_settings()
        self.provider = s["provider"]
        if self.provider == "gemini":
            self.client = GeminiClient(s["gemini_api_key"], s["gemini_models"], s["temperature"])
        else:
            self.client = OllamaClient(s["ollama_url"], s["model"], s["temperature"])
        self.memory = Memory(max_turns=s["remember_turns"])
        self.agent = Agent(self.client, s["permission_level"]) if self.provider == "gemini" else None
        self._request = 0
        self._lock = threading.Lock()
        self._perm_event = threading.Event()
        self._perm_answer = False

    # ----------------------------------------------------------- startup
    def warm_up(self) -> None:
        """Check (and if needed start) Ollama in the background."""
        threading.Thread(target=self._warm_up, daemon=True).start()

    def _warm_up(self):
        if self.provider == "gemini":
            self.status.emit("ready" if self.client.is_running() else "no_key")
            return
        if not self.client.is_running():
            self.status.emit("starting")
            if not self.client.try_start_server():
                self.status.emit("offline")
                return
        try:
            if not self.client.has_model():
                self.status.emit("no_model")
                return
        except OSError:
            self.status.emit("offline")
            return
        self.status.emit("ready")
        # Load the model into memory now so the first reply is quick.
        try:
            for _ in self.client.chat_stream([{"role": "user", "content": "hi"}]):
                break
        except BrainError:
            pass

    # -------------------------------------------------------------- chat
    def ask(self, text: str, remote: bool = False) -> int:
        """Start answering. ``remote`` = the request came from the user's phone."""
        with self._lock:
            self._request += 1
            rid = self._request
        threading.Thread(target=self._answer, args=(rid, text, remote), daemon=True).start()
        return rid

    def cancel(self) -> None:
        with self._lock:
            self._request += 1
        self._perm_answer = False
        self._perm_event.set()

    def stop(self) -> int:
        """Emergency stop: abandon the current task at the next safe point."""
        rid = self._request
        self.cancel()
        return rid

    def answer_permission(self, allowed: bool) -> None:
        self._perm_answer = allowed
        self._perm_event.set()

    def undo(self) -> str:
        if not self.agent:
            return "There's nothing I can undo right now."
        return self.agent.undo_last()

    def new_conversation(self) -> None:
        self.cancel()
        self.memory.clear_history()

    def _is_stale(self, rid: int) -> bool:
        return rid != self._request

    def _answer(self, rid: int, text: str, remote: bool = False):
        self.started.emit(rid)
        local = self.memory.handle_command(text)
        if local is not None:
            self.chunk.emit(rid, local)
            self.finished.emit(rid, local)
            return

        if re.fullmatch(r"\s*(mochi[, ]*)?(please )?undo( that| it| the last (thing|action))?[.!]*\s*",
                        text, re.I):
            msg = self.undo()
            self.chunk.emit(rid, msg)
            self.finished.emit(rid, msg)
            return

        if self.agent is not None:
            self._run_agent(rid, text, remote)
            return

        messages = [{"role": "system", "content": persona.system_prompt(self.memory.facts)}]
        messages += self.memory.history
        messages.append({"role": "user", "content": text})

        reply = ""
        try:
            if not self.client.is_running() and not self.client.try_start_server():
                if self.provider == "gemini":
                    raise BrainError("no_key")
                raise BrainError("not_installed" if not _ollama_installed() else "not_running")
            for piece in self.client.chat_stream(messages, cancelled=lambda: self._is_stale(rid)):
                if not reply:
                    piece = piece.lstrip()
                reply += piece
                self.chunk.emit(rid, piece)
        except BrainError as e:
            self.failed.emit(rid, self._explain(str(e)))
            return
        except Exception as e:  # never let a worker crash silently
            self.failed.emit(rid, f"Something went wrong in my head: {e}")
            return

        if self._is_stale(rid):
            return
        reply = reply.strip() or "Hmm, I lost my words for a second. Could you say that again?"
        self.memory.add_turn("user", text)
        self.memory.add_turn("assistant", reply)
        self.finished.emit(rid, reply)

    def _run_agent(self, rid: int, text: str, remote: bool = False):
        stale = lambda: self._is_stale(rid)

        def ask_permission(plan: list) -> bool:
            self._perm_event.clear()
            self._perm_answer = False
            self.permission.emit(rid, plan)
            while not self._perm_event.wait(0.2):
                if stale():
                    return False
            return self._perm_answer and not stale()

        ui = AgentUI(
            say=lambda t: None if stale() else self.progress.emit(rid, plain_text(t)),
            working=lambda t: None if stale() else self.working.emit(rid, t),
            ask_permission=ask_permission,
            should_stop=stale,
        )
        system = persona.system_prompt(self.memory.facts, can_act=True, remote=remote)
        try:
            reply = self.agent.run(system, self.memory.history, text, ui, remote=remote)
        except Stopped:
            self.stopped.emit(rid)
            return
        except BrainError as e:
            if not stale():
                self.failed.emit(rid, self._explain(str(e)))
            return
        except Exception as e:  # never let a worker crash silently
            if not stale():
                self.failed.emit(rid, f"Something went wrong in my head: {e}")
            return
        if stale():
            self.stopped.emit(rid)
            return
        reply = plain_text(reply) or "All done!"
        try:
            habits.note_request(text, list(self.agent.current_calls))
        except Exception:
            pass
        self.memory.add_turn("user", text)
        self.memory.add_turn("assistant", reply)
        self.chunk.emit(rid, reply)
        self.finished.emit(rid, reply)

    def _explain(self, code: str) -> str:
        user, model = config.name(), self.client.model
        if code == "not_installed":
            return INSTALL_HELP.format(user=user)
        if code == "not_running":
            return NOT_RUNNING_HELP.format(user=user)
        if code == "no_key":
            return ("I need a Gemini API key to think! Put it in data\\settings.json as "
                    "\"gemini_api_key\", then restart me.")
        if code == "bad_key":
            return "Gemini didn't accept my API key. Could you check the key in data\\settings.json?"
        if code == "quota":
            return f"I've used up my Gemini quota for now, {user}. Let's try again in a little while."
        if code == "busy":
            return f"Gemini is very busy right now, {user}. Give me a moment and ask again?"
        if code == "offline":
            return f"I can't reach the internet right now, {user}. Is the Wi-Fi on?"
        if code.startswith("model_missing"):
            return MODEL_HELP.format(model=model)
        return code


def plain_text(text: str) -> str:
    """Strip markdown the small chat bubble can't show (bold, code ticks, headings)."""
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"(?<!\w)\*(\S.*?\S|\S)\*(?!\w)", r"\1", text)
    text = re.sub(r"`{1,3}([^`]*)`{1,3}", r"\1", text)
    text = re.sub(r"^#{1,6}\s*", "", text, flags=re.M)
    text = re.sub(r"^\s*[-*]\s+", "• ", text, flags=re.M)
    return text.strip()


def _ollama_installed() -> bool:
    import os
    import shutil
    import sys
    if shutil.which("ollama"):
        return True
    return sys.platform == "win32" and os.path.exists(
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\Ollama\ollama.exe"))
