"""Phone remote: message Mochi on Telegram and it runs the task on the laptop.

Uses the Telegram Bot API directly (standard library only). Security:
- Only the one Telegram account in "telegram_user_id" can talk to Mochi. Anyone else is
  ignored. Before it's set, Mochi only replies with the sender's id so the user can copy it.
- Messages sent while the laptop was asleep are not run (Mochi asks to resend them).
- Anything that needs permission shows Allow / Not now buttons on the phone, and also
  the usual card on the laptop. Whichever is answered first wins.
"""
import json
import queue
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from PySide6.QtCore import QObject, Signal
from mochi import config

API = "https://api.telegram.org/bot{token}/{method}"
STALE_S = 120


class TelegramBridge(QObject):
    message = Signal(str)             # a request from the user's phone
    permission_answer = Signal(int, bool)   # (question number, allowed)
    stop_requested = Signal()
    problem = Signal(str)

    def __init__(self, token: str, user_id: int, parent=None):
        super().__init__(parent)
        self.token = token.strip()
        self.user_id = int(user_id or 0)
        self.chat_id = self.user_id or None   # private chat id == user id
        self._outbox = queue.Queue()
        self._running = False
        self._started_at = time.time()
        self._perm_msg = None              # (question number, message id) of the open question
        self._perm_n = 0

    # ---------------------------------------------------------------- api
    def _api(self, method: str, params: dict = None, timeout: int = 20):
        data = json.dumps(params or {}).encode()
        req = urllib.request.Request(API.format(token=self.token, method=method), data=data,
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = json.load(r)
        if not body.get("ok"):
            raise RuntimeError(body.get("description", "Telegram error"))
        return body["result"]

    def start(self):
        if not self.token:
            return
        self._running = True
        threading.Thread(target=self._poll, daemon=True, name="mochi-telegram-in").start()
        threading.Thread(target=self._send_loop, daemon=True, name="mochi-telegram-out").start()

    def shutdown(self):
        self._running = False

    # ------------------------------------------------------------- receive
    def _poll(self):
        offset, backoff, warned = None, 2, False
        while self._running:
            try:
                params = {"timeout": 30, "allowed_updates": ["message", "callback_query"]}
                if offset is not None:
                    params["offset"] = offset
                updates = self._api("getUpdates", params, timeout=40)
                backoff, warned = 2, False
            except urllib.error.HTTPError as e:
                if e.code in (401, 404):
                    self.problem.emit("My Telegram bot token doesn't work. Please check "
                                      "\"telegram_bot_token\" in data\\settings.json.")
                    return
                if e.code == 409:   # another copy of Mochi is polling the same bot
                    time.sleep(30)
                    continue
                updates = None
            except Exception:
                updates = None
            if updates is None:
                if not warned and backoff >= 32:
                    warned = True   # keep trying quietly (no internet, laptop asleep, ...)
                time.sleep(backoff)
                backoff = min(backoff * 2, 60)
                continue
            for u in updates:
                offset = u["update_id"] + 1
                try:
                    self._handle(u)
                except Exception:
                    pass

    def _handle(self, u: dict):
        if "callback_query" in u:
            cq = u["callback_query"]
            if cq.get("from", {}).get("id") != self.user_id:
                return
            self._outbox.put(("answerCallbackQuery", {"callback_query_id": cq["id"]}))
            kind, _, rest = (cq.get("data") or "").partition(":")
            n, _, answer = rest.partition(":")
            if kind == "perm" and self._perm_msg and str(self._perm_msg[0]) == n:
                self.permission_answer.emit(int(n), answer == "allow")
            else:
                self.send("That question has already been answered or has expired.")
            return
        msg = u.get("message") or {}
        sender = msg.get("from", {}).get("id")
        text = (msg.get("text") or "").strip()
        if not sender or msg.get("chat", {}).get("type") != "private":
            return
        if not self.user_id:
            self._outbox.put(("sendMessage", {"chat_id": msg["chat"]["id"], "text":
                f"Hi! I'm Mochi 🍡 Your Telegram user id is {sender}. Put it in Mochi's "
                "data\\settings.json as \"telegram_user_id\" and restart Mochi. Until then I "
                "won't run anything."}))
            return
        if sender != self.user_id:
            return      # not the user: ignore silently
        self.chat_id = msg["chat"]["id"]
        if not text:
            self.send("I can only read text messages for now.")
            return
        if time.time() - msg.get("date", time.time()) > STALE_S or msg.get("date", 0) < self._started_at - 5:
            self.send(f"I was asleep when you sent \"{text[:60]}\". Send it again if you still want it.")
            return
        if text.lower() in ("/start", "/help"):
            self.send(f"Hi {config.name()}! 🍡 Message me anything you'd ask me on the laptop, like "
                      "\"what's my battery?\" or \"open Spotify\". Say \"stop\" to stop a task. "
                      "I'll ask here before anything risky.")
            return
        if text.lower().strip("!./ ") in ("stop", "cancel", "mochi stop"):
            self.stop_requested.emit()
            return
        self.message.emit(text)

    # ---------------------------------------------------------------- send
    def _send_loop(self):
        while self._running:
            try:
                method, params = self._outbox.get(timeout=1)
            except queue.Empty:
                continue
            cb = params.pop("_on_sent", None)
            for attempt in range(3):
                try:
                    result = self._api(method, params)
                    if cb:
                        cb(result)
                    break
                except Exception:
                    time.sleep(2 * (attempt + 1))

    def send(self, text: str):
        if not self.chat_id or not text:
            return
        for i in range(0, min(len(text), 12000), 4000):
            self._outbox.put(("sendMessage", {"chat_id": self.chat_id, "text": text[i:i + 4000]}))

    def ask_permission(self, plan: list) -> int:
        """Send Allow / Not now buttons. Returns the question number."""
        self.close_question()
        self._perm_n += 1
        n = self._perm_n
        body = "\n".join(f"{i}. {p}" for i, p in enumerate(plan, 1)) if len(plan) > 1 else plan[0]
        self._perm_msg = (n, None)

        def remember(result):
            if self._perm_msg and self._perm_msg[0] == n:
                self._perm_msg = (n, result.get("message_id"))
        if self.chat_id:
            self._outbox.put(("sendMessage", {
                "chat_id": self.chat_id, "text": "Okay if I do this?\n\n" + body,
                "reply_markup": {"inline_keyboard": [[
                    {"text": "✅ Allow", "callback_data": f"perm:{n}:allow"},
                    {"text": "✋ Not now", "callback_data": f"perm:{n}:deny"}]]},
                "_on_sent": remember}))
        return n

    def close_question(self, note: str = ""):
        """Remove the buttons of the open question (answered here or on the laptop)."""
        if not self._perm_msg:
            return
        n, mid = self._perm_msg
        self._perm_msg = None
        if mid and self.chat_id:
            self._outbox.put(("editMessageReplyMarkup", {
                "chat_id": self.chat_id, "message_id": mid, "reply_markup": {"inline_keyboard": []}}))
        if note:
            self.send(note)
