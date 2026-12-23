"""Talks to a local Ollama server (https://ollama.com). Standard library only."""
import base64
import json
import re
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request

from mochi import config


class BrainError(Exception):
    """A problem Mochi should explain to the user in plain words."""


class OllamaClient:
    def __init__(self, url: str, model: str, temperature: float = 0.7):
        self.url = url.rstrip("/")
        self.model = model
        self.temperature = temperature

    # ------------------------------------------------------------ health
    def is_running(self) -> bool:
        try:
            with urllib.request.urlopen(f"{self.url}/api/version", timeout=2):
                return True
        except (urllib.error.URLError, OSError):
            return False

    def installed_models(self) -> list:
        with urllib.request.urlopen(f"{self.url}/api/tags", timeout=5) as r:
            return [m["name"] for m in json.load(r).get("models", [])]

    def has_model(self) -> bool:
        names = self.installed_models()
        want = self.model if ":" in self.model else self.model + ":latest"
        return want in names or self.model in names

    def try_start_server(self, wait_s: float = 8.0) -> bool:
        """Start `ollama serve` in the background if Ollama is installed but not running."""
        if self.is_running():
            return True
        exe = shutil.which("ollama")
        if not exe and sys.platform == "win32":
            guess = os.path.expandvars(r"%LOCALAPPDATA%\Programs\Ollama\ollama.exe")
            exe = guess if os.path.exists(guess) else None
        if not exe:
            return False
        flags = 0x08000000 if sys.platform == "win32" else 0  # CREATE_NO_WINDOW
        try:
            subprocess.Popen([exe, "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             creationflags=flags)
        except OSError:
            return False
        deadline = time.time() + wait_s
        while time.time() < deadline:
            if self.is_running():
                return True
            time.sleep(0.4)
        return False

    # -------------------------------------------------------------- chat
    def chat_stream(self, messages: list, cancelled=lambda: False):
        """Yield reply text pieces as Ollama generates them."""
        body = json.dumps({
            "model": self.model,
            "messages": messages,
            "stream": True,
            "keep_alive": "30m",
            "options": {"temperature": self.temperature},
        }).encode()
        req = urllib.request.Request(f"{self.url}/api/chat", data=body,
                                     headers={"Content-Type": "application/json"})
        try:
            resp = urllib.request.urlopen(req, timeout=120)
        except urllib.error.HTTPError as e:
            detail = _error_text(e)
            if e.code == 404 or "not found" in detail:
                raise BrainError(f"model_missing:{self.model}") from e
            raise BrainError(f"Ollama said: {detail or e.reason}") from e
        except (urllib.error.URLError, OSError) as e:
            raise BrainError("not_running") from e

        with resp:
            for line in resp:
                if cancelled():
                    return
                line = line.strip()
                if not line:
                    continue
                data = json.loads(line)
                if data.get("error"):
                    raise BrainError(f"Ollama said: {data['error']}")
                piece = data.get("message", {}).get("content", "")
                if piece:
                    yield piece
                if data.get("done"):
                    return


def _error_text(e: urllib.error.HTTPError, nested: bool = False) -> str:
    try:
        err = json.loads(e.read()).get("error", "")
        return err.get("message", "") if nested and isinstance(err, dict) else str(err)
    except Exception:
        return ""


class GeminiClient:
    """Google Gemini over its REST API.

    Tries each model in ``models`` in order, so a busy or retired model
    falls back to the next one instead of failing.
    """

    BASE = "https://generativelanguage.googleapis.com/v1beta/models"

    def __init__(self, api_key: str, models: list, temperature: float = 0.7):
        self.api_key = (api_key or "").strip()
        self.models = [m for m in models if m]
        self.model = self.models[0] if self.models else ""
        self.temperature = temperature

    # Same health interface as OllamaClient, so the Brain treats both alike.
    def is_running(self) -> bool:
        return bool(self.api_key)

    def has_model(self) -> bool:
        return bool(self.models)

    def try_start_server(self, wait_s: float = 0) -> bool:
        return self.is_running()

    # ------------------------------------------------------------ transport
    def _open(self, body: dict, stream: bool, models=None, timeout: int = 60):
        """POST to the first model that answers. Returns (model, response)."""
        if not self.api_key:
            raise BrainError("no_key")
        data = json.dumps(body).encode()
        last_error = BrainError("busy")
        for model in (models or self.models):
            method = "streamGenerateContent?alt=sse" if stream else "generateContent"
            req = urllib.request.Request(
                f"{self.BASE}/{model}:{method}", data=data,
                headers={"Content-Type": "application/json", "x-goog-api-key": self.api_key})
            try:
                return model, urllib.request.urlopen(req, timeout=timeout)
            except urllib.error.HTTPError as e:
                detail = _error_text(e, nested=True)
                if e.code in (401, 403) or (e.code == 400 and "API key" in detail):
                    raise BrainError("bad_key") from e
                if e.code == 429:
                    last_error = BrainError("quota")
                    continue
                if e.code in (404, 500, 503, 504):
                    last_error = BrainError("busy")
                    continue
                raise BrainError(f"Gemini said: {detail or e.reason}") from e
            except (urllib.error.URLError, OSError) as e:
                if "timed out" in str(e):  # model overloaded: try the next one
                    last_error = BrainError("busy")
                    continue
                raise BrainError("offline") from e
        raise last_error

    def _body(self, messages: list) -> dict:
        system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
        contents = [
            {"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]}
            for m in messages if m["role"] != "system"
        ]
        body = {"contents": contents, "generationConfig": {"temperature": self.temperature}}
        if system:
            body["systemInstruction"] = {"parts": [{"text": system}]}
        return body

    # ----------------------------------------------------------------- chat
    def chat_stream(self, messages: list, cancelled=lambda: False):
        model, resp = self._open(self._body(messages), stream=True, timeout=40)
        self.model = model
        with resp:
            for raw in resp:
                if cancelled():
                    return
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                event = json.loads(line[5:])
                for cand in event.get("candidates", []):
                    for part in cand.get("content", {}).get("parts", []):
                        if part.get("text") and not part.get("thought"):
                            yield part["text"]

    def generate(self, body: dict, models=None, timeout: int = 90) -> dict:
        """One non-streaming call. Returns the first candidate's content dict."""
        body.setdefault("generationConfig", {"temperature": self.temperature})
        model, resp = self._open(body, stream=False, models=models, timeout=timeout)
        self.model = model
        with resp:
            data = json.load(resp)
        cands = data.get("candidates") or []
        if not cands:
            reason = data.get("promptFeedback", {}).get("blockReason", "no answer")
            raise BrainError(f"Gemini gave no answer ({reason}).")
        cand = cands[0]
        content = cand.get("content") or {"role": "model", "parts": []}
        content.setdefault("parts", [])
        content["_grounding"] = cand.get("groundingMetadata", {})
        return content

    @staticmethod
    def text_of(content: dict) -> str:
        return "".join(p.get("text", "") for p in content.get("parts", [])
                       if not p.get("thought")).strip()

    # ------------------------------------------------------ special helpers
    def grounded_search(self, query: str):
        """Answer using Google Search. Returns (answer, [(title, url)])."""
        content = self.generate({
            "contents": [{"role": "user", "parts": [{"text":
                f"Search the web and answer accurately and concisely, with key facts and numbers: {query}"}]}],
            "tools": [{"google_search": {}}],
        })
        sources = [(c.get("web", {}).get("title", ""), c.get("web", {}).get("uri", ""))
                   for c in content["_grounding"].get("groundingChunks", [])]
        return self.text_of(content), sources

    def describe_image(self, jpeg: bytes, prompt: str) -> str:
        content = self.generate({"contents": [{"role": "user", "parts": [
            {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(jpeg).decode()}},
            {"text": prompt}]}]})
        return self.text_of(content) or "I couldn't make out anything on the screen."

    def transcribe(self, wav: bytes, models=None) -> str:
        content = self.generate({
            "contents": [{"role": "user", "parts": [
                {"inline_data": {"mime_type": "audio/wav", "data": base64.b64encode(wav).decode()}},
                {"text": "You are a speech-to-text engine. Write down exactly the words spoken in this "
                         "recording, in the language spoken. Output only those words: no timestamps, "
                         "labels, quotes or comments. If you cannot hear clear human speech, output "
                         "exactly: NONE. (The listener's assistant is called Mochi" + (f", and the user is {config.USER_NAME}" if config.USER_NAME else "") + ".)"}]}],
            "generationConfig": {"temperature": 0},
        }, models=models, timeout=40)
        text = self.text_of(content)
        text = re.sub(r"\[?\d{1,2}:\d{2}(?::\d{2})?(?:\.\d+)?\]?\s*(?:-\s*\[?\d{1,2}:\d{2}(?::\d{2})?\]?)?", "", text)
        text = text.strip().strip('"').strip()
        return "" if text.upper().rstrip(".") in ("NONE", "") else text
