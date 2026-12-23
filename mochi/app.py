"""Wires Mochi together: state, character, chat, tray, brain, voice, hands and helpers."""
import os
import re
import sys

from PySide6.QtCore import QObject, QPoint, Qt, QTimer
from PySide6.QtGui import QAction, QActionGroup, QIcon, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from mochi import config
from mochi.brain import placeholder
from mochi.brain.agent import LOG_FILE
from mochi.brain.brain import Brain
from mochi.core.state import MochiState, StateManager
from mochi.services import habits
from mochi.ui.chat_window import ChatWindow
from mochi.ui.companion import MENU_STYLE, CompanionWindow

TYPE_MS_PER_CHAR = 18
STOP_WORDS = re.compile(r"^\s*(mochi[,!\s]*)?(stop|cancel|abort|halt|wait)[\s!.]*(mochi)?[\s!.]*$", re.I)
LEVELS = {"careful": "Ask before any change", "normal": "Ask before risky things",
          "trusting": "Only ask before deleting or commands"}


class MochiApp(QObject):
    def __init__(self, qt_app: QApplication):
        super().__init__()
        self.qt = qt_app
        self.settings = config.brain_settings()
        self.state = StateManager(self)
        self.companion = CompanionWindow()
        self.chat = ChatWindow()
        self._queue = []
        self._step_timer = QTimer(self, singleShot=True)
        self._step_timer.timeout.connect(self._run_next_step)
        self._greeted = False
        self._asking_name = not config.USER_NAME   # first launch: ask what to call the user
        self._active_rid = None
        self._reply_bubble = None
        self._perm_card = None
        self._from_voice = False
        self._source = "local"         # who asked the current request: local, telegram, routine
        self._pending = []             # routines that came due while Mochi was busy
        self._tg_question = None
        self.telegram = None
        self.brain_status = "starting"
        habits.ENABLED = bool(self.settings.get("learn_habits", True))

        # brain
        self.brain = Brain(self)
        self.brain.started.connect(self._on_brain_started)
        self.brain.chunk.connect(self._on_brain_chunk)
        self.brain.finished.connect(self._on_brain_finished)
        self.brain.failed.connect(self._on_brain_failed)
        self.brain.status.connect(self._on_brain_status)
        self.brain.progress.connect(self._on_brain_progress)
        self.brain.working.connect(self._on_brain_working)
        self.brain.permission.connect(self._on_brain_permission)
        self.brain.stopped.connect(self._on_brain_stopped)

        # state -> visuals
        self.state.changed.connect(self.companion.character.set_state)
        self.state.changed.connect(self.chat.set_state)

        # character interactions
        ch = self.companion.character
        ch.clicked.connect(self.toggle_chat)
        ch.menu_requested.connect(self._show_menu)
        ch.drag_finished.connect(self._follow_with_chat)

        # chat interactions
        self.chat.message_sent.connect(self.handle_text)
        self.chat.mic_toggled.connect(lambda _on: self.talk())
        self.chat.stop_clicked.connect(self.emergency_stop)

        self._setup_voice()
        self._setup_helpers()
        self._build_actions()
        self._build_tray()
        self.companion.show()
        self.brain.warm_up()
        if self._asking_name:
            QTimer.singleShot(1200, self.open_chat)   # say hello and ask for a name

    # --------------------------------------------------------------- voice
    def _setup_voice(self):
        self.voice = self.speaker = self.hotkeys = None
        try:
            from mochi.voice.engine import VoiceEngine
            from mochi.voice.hotkeys import Hotkeys
            from mochi.voice.tts import Speaker
        except Exception:
            return
        client = self.brain.client
        models = self.settings.get("transcribe_models")
        transcriber = (lambda wav: client.transcribe(wav, models)) if self.brain.agent else None
        self.voice = VoiceEngine(transcriber, wake_enabled=self.settings["wake_word"], parent=self)
        self.voice.recording.connect(self._on_recording)
        self.voice.transcript.connect(self._on_transcript)
        self.voice.wake_heard.connect(self._on_wake)
        self.voice.stop_heard.connect(self.emergency_stop)
        self.voice.problem.connect(lambda m: self._say(m, MochiState.ERROR))
        self.voice.wake_available.connect(self._on_wake_available)
        self.voice.start()

        self.speaker = Speaker(self.settings["voice"], self)
        self.speaker.started.connect(lambda: self._set_busy_flags())
        self.speaker.finished.connect(self._on_speech_finished)

        self.hotkeys = Hotkeys(self.settings["push_to_talk_hotkey"], self.settings["stop_hotkey"], self)
        self.hotkeys.talk.connect(self.talk)
        self.hotkeys.stop.connect(self.emergency_stop)

    # -------------------------------------------- reminders, nudges, phone
    def _setup_helpers(self):
        from mochi.services.proactive import Proactive
        from mochi.services.scheduler import Scheduler
        self.scheduler = Scheduler(self)
        self.scheduler.due.connect(self._on_due)
        self.proactive = Proactive(is_busy=self._is_busy, parent=self)
        self.proactive.nudge.connect(self._on_nudge)
        token = (self.settings.get("telegram_bot_token") or "").strip()
        if token:
            from mochi.services.telegram import TelegramBridge
            self.telegram = TelegramBridge(token, self.settings.get("telegram_user_id") or 0, self)
            self.telegram.message.connect(self._on_phone_message)
            self.telegram.permission_answer.connect(self._on_phone_permission)
            self.telegram.stop_requested.connect(self._on_phone_stop)
            self.telegram.problem.connect(lambda m: self._say(m, MochiState.ERROR))
            self.telegram.start()

    def _is_busy(self) -> bool:
        return (self._active_rid is not None or bool(self.speaker and self.speaker.speaking)
                or self.state.current == MochiState.LISTENING)

    def _notify(self, text: str):
        """Show something Mochi noticed: chat (without stealing focus) and a tray balloon."""
        self.open_chat(focus=False)
        if not self.chat.isVisible() or not self.companion.isVisible():
            self.tray.showMessage(config.ASSISTANT_NAME, text, self._icon(), 8000)

    def _on_due(self, item: dict):
        late = item.get("late_minutes", 0)
        if item.get("kind") == "task":
            if self._active_rid is not None:
                self._pending.append(item)
                return
            self._notify(item["message"])
            self.chat.add_message("⏰ " + item["message"], from_user=True)
            self.handle_text(item["message"], source="routine")
            return
        note = f" (this was for {late} minutes ago, sorry, I was asleep!)" if late >= 5 else ""
        text = f"⏰ {config.name()}! Reminder: {item['message']}{note}"
        self._notify(text)
        self._enqueue([(MochiState.SUCCESS, text, 0)])
        if self.settings.get("speak_replies", "voice") != "never" and self.speaker:
            self.speaker.speak(f"{config.name()}, reminder: {item['message']}")
        if self.telegram and self.settings.get("telegram_reminders", True):
            self.telegram.send(text)

    def _run_pending(self):
        if self._pending and self._active_rid is None:
            QTimer.singleShot(1500, lambda: self._pending and self._active_rid is None
                              and self._on_due(self._pending.pop(0)))

    def _on_nudge(self, kind: str, text: str, offer: str):
        if self._is_busy():
            return
        self._notify(text)
        self.state.set(MochiState.SPEAKING)
        QTimer.singleShot(1800, lambda: self.state.current == MochiState.SPEAKING
                          and self._active_rid is None and self.state.set(MochiState.IDLE))
        if self.settings.get("speak_replies") == "always" and self.speaker:
            self.speaker.speak(text)
        if not offer:
            self.chat.add_message(text, from_user=False)
            return
        title = {"battery": "Battery's low", "break": "Break time?", "error": "Need a hand?",
                 "habit": "A little shortcut idea"}.get(kind, "Mochi noticed something")
        card = self.chat.add_permission_card([text], title=title, yes="Yes please", no="No thanks")
        card.answered.connect(lambda yes: yes and self.handle_text(offer, echo=True))

    # phone (Telegram)
    def _on_phone_message(self, text: str):
        if self._active_rid is not None:
            self.telegram.send("I'm busy with something on the laptop right now. Send it again in a "
                               "moment, or say \"stop\" to cancel what I'm doing.")
            return
        self.open_chat(focus=False)
        self.chat.add_message("📱 " + text, from_user=True)
        self.handle_text(text, source="telegram")

    def _on_phone_permission(self, number: int, allowed: bool):
        if self._perm_card is not None and not self._perm_card.done and number == self._tg_question:
            self._perm_card.resolve(allowed)     # same as tapping the button on the laptop

    def _on_phone_stop(self):
        busy = self._active_rid is not None
        self._source = "telegram"
        self.emergency_stop()
        if not busy:
            self.telegram.send("I wasn't doing anything, but okay! 🙂")

    def _to_phone(self, text: str):
        if not self.telegram or not text:
            return
        if self._source == "telegram" or (self._source == "routine"
                                          and self.settings.get("telegram_reminders", True)):
            self.telegram.send(text)

    def talk(self):
        """Push-to-talk hotkey or mic button."""
        if self.voice is None:
            self._say("My ears aren't installed yet. Please run setup.bat again.", MochiState.ERROR)
            self.chat.set_mic_checked(False)
            return
        if self.speaker and self.speaker.speaking:
            self.speaker.stop()
        self.voice.listen_now()

    def _on_wake(self):
        if self.speaker and self.speaker.speaking:
            self.speaker.stop()

    def _on_recording(self, on: bool):
        self.companion.character.set_mic_active(on)
        self.chat.set_mic_checked(on)
        if on:
            self._queue.clear()
            self._step_timer.stop()
            self.state.set(MochiState.LISTENING)
        elif self._active_rid is None:
            self.state.set(MochiState.THINKING)  # understanding what was said

    def _on_transcript(self, text: str):
        if not text:
            self.state.set(MochiState.IDLE)
            return
        self.chat.add_message("🎙 " + text, from_user=True)
        self.handle_text(text, from_voice=True)

    def _on_wake_available(self, ok: bool):
        self.wake_available = ok
        if hasattr(self, "act_wake"):
            self.act_wake.setEnabled(ok)
            if not ok:
                self.act_wake.setText("Listen for \"Hey Mochi\" (run setup.bat to enable)")

    def _speak(self, text: str):
        mode = self.settings.get("speak_replies", "voice")
        spoken_request = self._from_voice or self._source == "routine"
        if self.speaker and (mode == "always" or (mode == "voice" and spoken_request)):
            self.speaker.speak(text)

    def _on_speech_finished(self):
        self._set_busy_flags()
        if self._active_rid is None and self.state.current == MochiState.SPEAKING:
            self.state.set(MochiState.IDLE)

    def _set_busy_flags(self):
        busy = self._active_rid is not None or bool(self.speaker and self.speaker.speaking)
        self.chat.set_busy(busy)
        if self.voice:
            self.voice.busy = busy

    # ------------------------------------------------------------- actions
    def _build_actions(self):
        hk = self.settings
        self.act_chat = QAction("Open chat", self, triggered=self.open_chat)
        self.act_talk = QAction(f"Talk to Mochi ({hk['push_to_talk_hotkey'].title()})", self,
                                triggered=self.talk)
        self.act_stop = QAction(f"Mochi, stop! ({hk['stop_hotkey'].title()})", self,
                                triggered=self.emergency_stop)
        self.act_hide = QAction("Hide Mochi", self, triggered=self.toggle_visible)
        self.act_reset = QAction("Bring Mochi back to the corner", self,
                                 triggered=self._reset_position)
        self.act_top = QAction("Always on top", self, checkable=True,
                               checked=self.companion.is_always_on_top(),
                               toggled=self.companion.set_always_on_top)
        self.act_wake = QAction("Listen for \"Hey Mochi\"", self, checkable=True,
                                checked=bool(hk["wake_word"]), toggled=self._toggle_wake)
        self.act_wake.setEnabled(getattr(self, "wake_available", True))
        self.act_speak = QAction("Speak replies out loud", self, checkable=True,
                                 checked=hk.get("speak_replies") != "never", toggled=self._toggle_speak)
        self.level_menu = QMenu("Ask before acting")
        self.level_menu.setStyleSheet(MENU_STYLE)
        group = QActionGroup(self)
        for key, label in LEVELS.items():
            a = QAction(label, self, checkable=True, checked=hk["permission_level"] == key)
            a.triggered.connect(lambda _=False, k=key: self._set_level(k))
            group.addAction(a)
            self.level_menu.addAction(a)
        self.act_undo = QAction("Undo my last task", self, triggered=lambda: self.handle_text("undo", echo=True))
        self.act_reminders = QAction("My reminders and routines", self, triggered=lambda: self.handle_text(
            "What reminders, routines and saved workflows do I have?", echo=True))
        self.act_proactive = QAction("Proactive tips (battery, breaks, errors)", self, checkable=True,
                                     checked=bool(hk.get("proactive", True)),
                                     toggled=self._toggle_proactive)
        self.act_log = QAction("Show what I've done (action log)", self, triggered=self._open_log)
        self.act_fresh = QAction("Start a fresh chat", self, triggered=self.fresh_chat)
        self.act_demo = QAction("Show all moods", self, triggered=lambda: self.handle_text("demo", echo=True))
        self.act_quit = QAction("Goodbye, Mochi", self, triggered=self.quit)

    def _menu_actions(self):
        self.act_hide.setText("Hide Mochi" if self.companion.isVisible() else "Show Mochi")
        return [self.act_chat, self.act_talk, self.act_stop, None,
                self.act_undo, self.act_log, self.level_menu, self.act_reminders, None,
                self.act_wake, self.act_speak, self.act_proactive, self.act_top, None,
                self.act_hide, self.act_reset, self.act_fresh, self.act_demo, None, self.act_quit]

    def _fill(self, menu):
        for a in self._menu_actions():
            if a is None:
                menu.addSeparator()
            elif isinstance(a, QMenu):
                menu.addMenu(a)
            else:
                menu.addAction(a)

    def _show_menu(self, global_pos: QPoint):
        menu = self.companion.build_menu([])
        self._fill(menu)
        menu.exec(global_pos)

    def _build_tray(self):
        self.tray = QSystemTrayIcon(self._icon(), self)
        self.tray.setToolTip(f"{config.ASSISTANT_NAME}, {config.name()}'s companion")
        self._tray_menu = self.companion.build_menu([])
        self._tray_menu.aboutToShow.connect(self._refresh_tray_menu)
        self.tray.setContextMenu(self._tray_menu)
        self.tray.activated.connect(
            lambda reason: self.toggle_visible() if reason == QSystemTrayIcon.Trigger else None)
        self.tray.show()
        self.qt.setWindowIcon(self.tray.icon())

    def _refresh_tray_menu(self):
        self._tray_menu.clear()
        self._fill(self._tray_menu)

    def _icon(self) -> QIcon:
        ch = self.companion.character
        pm = QPixmap(ch.size())
        pm.fill(Qt.transparent)
        ch.render(pm)
        m = config.WINDOW_MARGIN
        return QIcon(pm.copy(m - 10, m - 10, ch.width() - 2 * m + 20, ch.height() - 2 * m + 20))

    def _save_setting(self, key, value):
        self.settings[key] = value
        config.save_brain_setting(key, value)

    def _toggle_wake(self, on: bool):
        self._save_setting("wake_word", on)
        if self.voice:
            self.voice.set_wake_enabled(on)

    def _toggle_speak(self, on: bool):
        self._save_setting("speak_replies", "voice" if on else "never")
        if not on and self.speaker:
            self.speaker.stop()

    def _toggle_proactive(self, on: bool):
        self._save_setting("proactive", on)
        self.proactive.set_enabled(on)

    def _set_level(self, level: str):
        self._save_setting("permission_level", level)
        if self.brain.agent:
            self.brain.agent.level = level
        self._say(f"Okay! I'll {LEVELS[level].lower()}.", MochiState.SUCCESS)

    def _open_log(self):
        LOG_FILE.parent.mkdir(exist_ok=True)
        if not LOG_FILE.exists():
            LOG_FILE.write_text("", encoding="utf-8")
        if sys.platform == "win32":
            os.startfile(str(LOG_FILE))

    # ---------------------------------------------------------- windowing
    def toggle_visible(self):
        if self.companion.isVisible():
            self.companion.hide()
            self.chat.hide()
        else:
            self.companion.show()
            self.companion.raise_()

    def toggle_chat(self):
        if self.chat.isVisible():
            self.chat.hide()
        else:
            self.open_chat()

    def open_chat(self, focus: bool = True):
        if not self.companion.isVisible():
            if not focus:
                return       # Mochi is hidden: background news goes to the tray instead
            self.companion.show()
        if not self.chat.isVisible():
            self.chat.place_near(self.companion)
            self.chat.setAttribute(Qt.WA_ShowWithoutActivating, not focus)
            self.chat.show()
        self.chat.raise_()
        if focus:
            self.chat.activateWindow()
            self.chat.input.setFocus()
        if not self._greeted:
            self._greeted = True
            if self._asking_name:
                self._enqueue([(MochiState.SUCCESS, placeholder.ASK_NAME, 0)])
                return
            hello = placeholder.greeting()
            note = self._status_note()
            self._enqueue([(MochiState.SUCCESS, hello + (" " + note if note else ""), 0)])

    def _reset_position(self):
        self.companion.reset_position()
        self._follow_with_chat()

    def _follow_with_chat(self):
        if self.chat.isVisible():
            self.chat.place_near(self.companion)

    def quit(self):
        self.companion.save_position()
        self.brain.stop()
        for part in (self.voice, self.hotkeys, self.telegram):
            if part:
                part.shutdown()
        if self.speaker:
            self.speaker.stop()
        self.tray.hide()
        self.qt.quit()

    # ------------------------------------------------------- conversation
    def handle_text(self, text: str, echo: bool = False, from_voice: bool = False,
                    source: str = "local"):
        """source: "local" (typed or spoken here), "telegram" (the user's phone) or "routine"."""
        if echo:
            self.open_chat()
            self.chat.add_message(text, from_user=True)
        if STOP_WORDS.match(text):
            self.emergency_stop()
            return
        if source == "local" and (self._asking_name or placeholder.NAME_CMD.match(text)):
            if self._set_name(text):
                return
        self._from_voice = from_voice
        self._source = source
        if self.speaker:
            self.speaker.stop()
        self._queue.clear()
        self._step_timer.stop()
        steps = placeholder.local_command(text) if source == "local" else None
        if steps:
            self.brain.cancel()
            self._active_rid = None
            self._set_busy_flags()
            self._enqueue(steps)
            return
        if self._active_rid is not None:   # a new request replaces the old one
            self.brain.cancel()
            self._close_perm_card()
        self._reply_bubble = None
        self.state.set(MochiState.THINKING)
        self._active_rid = self.brain.ask(text, remote=source == "telegram")
        self._set_busy_flags()
        if from_voice and not self.chat.isVisible():
            self.open_chat()

    def _set_name(self, text: str) -> bool:
        """First launch or "call me ...": remember the user's name. True if handled."""
        name = placeholder.clean_name(text)
        if not name:
            if self._asking_name and not placeholder.NAME_CMD.match(text):
                self._asking_name = False     # they'd rather just chat; ask again next launch
            return False
        self._asking_name = False
        config.set_user_name(name)
        self.chat.input.setPlaceholderText(f"Ask me anything, {name}...")
        self.tray.setToolTip(f"{config.ASSISTANT_NAME}, {name}'s companion")
        self._enqueue([(MochiState.SUCCESS, f"Nice to meet you, {name}! 💕 I'll remember that. "
                        "Type \"help\" to see what I can do, or just ask me something.", 0)])
        return True

    def emergency_stop(self):
        """"Mochi, stop!": abandon the task, stop talking and listening."""
        was_busy = self._active_rid is not None or bool(self.speaker and self.speaker.speaking)
        self.brain.stop()
        if self.speaker:
            self.speaker.stop()
        if self.voice:
            self.voice.cancel_listening()
        self._close_perm_card()
        self._active_rid = None
        self._pending.clear()
        self._queue.clear()
        self._step_timer.stop()
        self._set_busy_flags()
        if was_busy:
            self._say("Stopped! ✋ I won't do anything else unless you ask.", MochiState.IDLE)
            if self._source == "telegram":
                self._to_phone("Stopped! ✋")
        else:
            self.state.set(MochiState.IDLE)

    def fresh_chat(self):
        self.brain.new_conversation()
        self._active_rid = None
        self._set_busy_flags()
        self.chat.clear_messages()
        self.state.set(MochiState.SUCCESS)
        self.chat.add_message(f"Fresh start! What's on your mind, {config.name()}?", from_user=False)

    def _say(self, text: str, state: MochiState):
        self.chat.add_message(text, from_user=False)
        self.state.set(state)

    # ------------------------------------------------------------ brain
    def _status_note(self) -> str:
        return {
            "offline": "(Heads up: my brain, Ollama, isn't running yet, so I can only do simple things.)",
            "no_model": "(Heads up: my brain model isn't downloaded yet. Double-click setup_brain.bat in my folder.)",
            "no_key": "(Heads up: I still need a Gemini API key in data\\settings.json.)",
        }.get(self.brain_status, "")

    def _on_brain_status(self, status: str):
        self.brain_status = status

    def _on_brain_started(self, rid: int):
        if rid == self._active_rid:
            self.state.set(MochiState.THINKING)

    def _on_brain_progress(self, rid: int, text: str):
        if rid == self._active_rid:
            self.chat.add_message(text, from_user=False)
            if self._source == "telegram":
                self._to_phone(text)

    def _on_brain_working(self, rid: int, step: str):
        if rid != self._active_rid:
            return
        self.state.set(MochiState.WORKING)
        self.chat.add_step(step.split("\n")[0])
        self.chat.set_status_text("Working: " + step.split("\n")[0][:40])

    def _on_brain_permission(self, rid: int, plan: list):
        if rid != self._active_rid:
            return
        self.open_chat()
        self.state.set(MochiState.THINKING)
        self.chat.set_status_text("Waiting for your OK")
        self._perm_card = self.chat.add_permission_card(plan)
        self._perm_card.answered.connect(self.brain.answer_permission)
        if self.telegram and self._source == "telegram":
            self._tg_question = self.telegram.ask_permission(plan)
            self._perm_card.answered.connect(
                lambda ok: self.telegram.close_question("Okay, doing it! 👍" if ok else "Okay, I won't."))
        if self._from_voice and self.speaker:
            self.speaker.speak("Is it okay if I do that? Please check the chat.")

    def _close_perm_card(self):
        if self._perm_card is not None and not self._perm_card.done:
            self._perm_card.resolve(False, by_user=False)
        self._perm_card = None
        if self.telegram:
            self.telegram.close_question()

    def _on_brain_stopped(self, rid: int):
        self._close_perm_card()

    def _on_brain_chunk(self, rid: int, piece: str):
        if rid != self._active_rid:
            return
        if self._reply_bubble is None:
            self.state.set(MochiState.SPEAKING)
            self._reply_bubble = self.chat.add_message("", from_user=False)
        self._reply_bubble.setText(self._reply_bubble.text() + piece)
        self.chat.scroll_to_end()

    def _on_brain_finished(self, rid: int, reply: str):
        if rid != self._active_rid:
            return
        self._active_rid = None
        self._perm_card = None
        if self._reply_bubble is None:
            self._reply_bubble = self.chat.add_message(reply, from_user=False)
        self._reply_bubble = None
        self._set_busy_flags()
        self._to_phone(reply)
        self._speak(reply)
        self._run_pending()
        if self.speaker and self.speaker.speaking:
            self.state.set(MochiState.SPEAKING)   # back to idle when the voice ends
        else:
            self._enqueue([(MochiState.SPEAKING, None, 900), (MochiState.IDLE, None, 0)])

    def _on_brain_failed(self, rid: int, message: str):
        if rid != self._active_rid:
            return
        self._active_rid = None
        self._reply_bubble = None
        self._close_perm_card()
        self._set_busy_flags()
        self.state.set(MochiState.ERROR)
        self.chat.add_message(message, from_user=False)
        self._to_phone(message)
        self._speak(message)
        self._run_pending()

    # ------------------------------------------------- scripted animations
    def _enqueue(self, steps):
        self._queue.extend(steps)
        if not self._step_timer.isActive():
            self._run_next_step()

    def _run_next_step(self):
        if not self._queue:
            return
        state, text, duration = self._queue.pop(0)
        self.state.set(state)
        if text:
            bubble = self.chat.add_message("", from_user=False)
            self._type_out(bubble, text)
            if state == MochiState.SPEAKING and duration == 0:
                duration = len(text) * TYPE_MS_PER_CHAR + 700
                if not self._queue:
                    self._queue.append((MochiState.IDLE, None, 0))
        if self._queue:
            self._step_timer.start(max(duration, 1))

    def _type_out(self, bubble, text: str, i: int = 0):
        """Reveal the reply letter by letter, like Mochi is saying it."""
        i = min(len(text), i + 2)
        bubble.setText(text[:i])
        self.chat.scroll_to_end()
        if i < len(text):
            QTimer.singleShot(TYPE_MS_PER_CHAR * 2, lambda: self._type_out(bubble, text, i))


def run() -> int:
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Mochi.Companion")
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName(config.ASSISTANT_NAME)
    mochi = MochiApp(app)  # noqa: F841 (kept alive for the app's lifetime)
    return app.exec()
