"""Phase 3: Mochi's voice.

Uses Microsoft Edge's natural neural voices (free, online) through the
``edge-tts`` package, played with Qt. Falls back to the built-in Windows
voice (offline, via ``pyttsx3``) if that isn't available.
"""
import asyncio
import os
import re
import tempfile
import threading

from PySide6.QtCore import QObject, QUrl, Signal, Slot

EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿️‍]+")
URL = re.compile(r"https?://\S+")


def speakable(text: str) -> str:
    text = URL.sub("the link in the chat", text)
    text = EMOJI.sub("", text)
    text = re.sub(r"[*_#`>•]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > 600:  # long answers: read the start, the rest is in the chat
        cut = text[:600].rsplit(". ", 1)[0]
        text = cut + ". The rest is in the chat."
    return text


class Speaker(QObject):
    started = Signal()
    finished = Signal()
    _ready = Signal(str, int)        # mp3 path, job id (worker -> UI thread)
    _fallback_done = Signal(int)

    def __init__(self, voice: str = "en-US-AnaNeural", parent=None):
        super().__init__(parent)
        self.voice = voice
        self._job = 0
        self._player = None
        self._audio = None
        self._file = None
        self._ready.connect(self._play)
        self._fallback_done.connect(self._on_fallback_done)
        self.speaking = False

    def speak(self, text: str) -> None:
        text = speakable(text)
        if not text:
            return
        self.stop()
        self._job += 1
        job = self._job
        self.speaking = True
        self.started.emit()
        threading.Thread(target=self._synthesize, args=(text, job), daemon=True).start()

    def stop(self) -> None:
        self._job += 1
        if self._player is not None:
            self._player.stop()
        if self.speaking:
            self.speaking = False
            self.finished.emit()

    # ------------------------------------------------------------ internal
    def _synthesize(self, text: str, job: int):
        try:
            import edge_tts
            fd, path = tempfile.mkstemp(prefix="mochi_", suffix=".mp3")
            os.close(fd)
            asyncio.run(edge_tts.Communicate(text, self.voice, rate="+5%", pitch="+15Hz").save(path))
            if job == self._job:
                self._ready.emit(path, job)
            return
        except Exception:
            pass
        try:  # offline Windows voice
            import pyttsx3
            engine = pyttsx3.init()
            engine.setProperty("rate", 185)
            for v in engine.getProperty("voices"):
                if "zira" in v.name.lower():  # the friendlier built-in voice
                    engine.setProperty("voice", v.id)
            if job == self._job:
                engine.say(text)
                engine.runAndWait()
        except Exception:
            pass
        self._fallback_done.emit(job)

    @Slot(str, int)
    def _play(self, path: str, job: int):
        if job != self._job:
            return
        from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
        if self._player is None:
            self._player = QMediaPlayer(self)
            self._audio = QAudioOutput(self)
            self._audio.setVolume(1.0)
            self._player.setAudioOutput(self._audio)
            self._player.mediaStatusChanged.connect(self._on_status)
        self._cleanup()
        self._file = path
        self._player.setSource(QUrl.fromLocalFile(path))
        self._player.play()

    def _on_status(self, status):
        from PySide6.QtMultimedia import QMediaPlayer
        if status in (QMediaPlayer.EndOfMedia, QMediaPlayer.InvalidMedia):
            if self.speaking:
                self.speaking = False
                self.finished.emit()

    @Slot(int)
    def _on_fallback_done(self, job: int):
        if job == self._job and self.speaking:
            self.speaking = False
            self.finished.emit()

    def _cleanup(self):
        if self._file:
            try:
                os.remove(self._file)
            except OSError:
                pass
            self._file = None
