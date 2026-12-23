"""Phase 3: Mochi's ears.

One background thread owns the microphone and switches between:
  * wake mode   listens (offline, with Vosk) for "Hey Mochi" or "Mochi, stop"
  * record mode records what the user says until they pause, then transcribes it

Nothing leaves the laptop in wake mode. Only the recorded request is sent to
Gemini for transcription (or transcribed offline with Vosk in offline mode).
"""
import io
import json
import queue
import re
import threading
import time
import wave
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from mochi.brain.memory import DATA_DIR

RATE = 16000
BLOCK = 1600                      # 0.1 s
MODEL_DIR = DATA_DIR / "vosk-model"

WAKE = re.compile(r"\b(?:hey|hi|hay|okay|ok|a)\s+(?:mochi|mochee|mochie|moch\w*|mo\s?chi|mo\s?chee|"
                  r"mo\s?she|mush\w*|much\w*|mot\w*|matchy|mocha)\b|\bmochi\b")
STOP = re.compile(r"\b(?:stop|cancel|wait)\b")


def _wav(frames: list) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(b"".join(frames))
    return buf.getvalue()


def _rms(block: bytes) -> float:
    import numpy as np
    a = np.frombuffer(block, dtype=np.int16).astype(np.float32)
    return float(np.sqrt(np.mean(a * a))) if a.size else 0.0


class VoiceEngine(QObject):
    wake_heard = Signal()
    stop_heard = Signal()
    recording = Signal(bool)          # True when the user's request is being recorded
    level = Signal(float)             # 0..1 loudness while recording (for animation)
    transcript = Signal(str)          # what the user said ("" if nothing understood)
    problem = Signal(str)             # friendly message for the chat
    wake_available = Signal(bool)

    def __init__(self, transcriber, wake_enabled: bool = True, parent=None):
        super().__init__(parent)
        self.transcriber = transcriber      # callable(wav_bytes) -> str, or None for Vosk only
        self.wake_enabled = wake_enabled
        self.busy = False                   # set by the app while Mochi is working/speaking
        self._mode = "wake"
        self._finish = threading.Event()
        self._cmd = queue.Queue()
        self._model = None
        self._running = False

    # -------------------------------------------------------------- public
    def start(self) -> None:
        self._running = True
        threading.Thread(target=self._loop, daemon=True, name="mochi-mic").start()

    def shutdown(self) -> None:
        self._running = False
        self._cmd.put("quit")

    def listen_now(self) -> None:
        """Push-to-talk / mic button: start recording a request (or finish one early)."""
        if self._mode == "record":
            self._finish.set()
        else:
            self._cmd.put("record")

    def cancel_listening(self) -> None:
        if self._mode == "record":
            self._finish.set()
            self._cmd.put("discard")

    def set_wake_enabled(self, on: bool) -> None:
        self.wake_enabled = on
        self._cmd.put("refresh")

    # ------------------------------------------------------------ internal
    def _load_vosk(self):
        if self._model is not None:
            return self._model
        try:
            import vosk
            vosk.SetLogLevel(-1)
        except ImportError:
            return None
        if not (MODEL_DIR / "am").exists() and not (MODEL_DIR / "conf").exists():
            return None
        try:
            self._model = vosk.Model(str(MODEL_DIR))
        except Exception:
            self._model = None
        return self._model

    def _loop(self):
        try:
            import sounddevice as sd
        except (ImportError, OSError):
            self.problem.emit("My ears need the 'sounddevice' package. Please run setup.bat again.")
            return
        model = self._load_vosk()
        self.wake_available.emit(model is not None)
        while self._running:
            want_stream = self.wake_enabled and model is not None
            if not want_stream:
                cmd = self._cmd.get()          # mic closed until push-to-talk
                if cmd == "quit":
                    return
                if cmd == "record":
                    self._record_with_new_stream(sd)
                continue
            try:
                with sd.RawInputStream(samplerate=RATE, blocksize=BLOCK, channels=1, dtype="int16") as st:
                    self._wake_loop(st, model)
            except Exception as e:
                # Don't nag: fall back to push-to-talk until the user turns the wake word on again.
                self.problem.emit(f"I can't listen for \"Hey Mochi\" because the microphone isn't "
                                  f"available ({e}). The mic button and hotkey will still try.")
                self.wake_enabled = False

    def _wake_loop(self, stream, model):
        import vosk
        rec = vosk.KaldiRecognizer(model, RATE)
        last_partial = ""
        while self._running:
            try:
                cmd = self._cmd.get_nowait()
            except queue.Empty:
                cmd = None
            if cmd == "quit":
                self._running = False
                return
            if cmd == "refresh" and not self.wake_enabled:
                return
            if cmd == "record":
                self._record(stream)
                rec = vosk.KaldiRecognizer(model, RATE)
                continue
            data, _ = stream.read(BLOCK)
            data = bytes(data)
            if rec.AcceptWaveform(data):
                text = json.loads(rec.Result()).get("text", "")
                last_partial = ""
            else:
                text = json.loads(rec.PartialResult()).get("partial", "")
                if text == last_partial:
                    continue
                last_partial = text
            if not text:
                continue
            if self.busy and STOP.search(text):
                self.stop_heard.emit()
                rec = vosk.KaldiRecognizer(model, RATE)
            elif WAKE.search(text):
                if self.busy and STOP.search(text):
                    self.stop_heard.emit()
                else:
                    self.wake_heard.emit()
                    self._record(stream)
                rec = vosk.KaldiRecognizer(model, RATE)
                last_partial = ""

    def _record_with_new_stream(self, sd):
        try:
            with sd.RawInputStream(samplerate=RATE, blocksize=BLOCK, channels=1, dtype="int16") as st:
                self._record(st)
        except Exception as e:
            self.recording.emit(False)
            self.problem.emit(f"I can't use the microphone right now ({e}). Is one plugged in and allowed?")

    def _record(self, stream, max_s: float = 20, wait_s: float = 6, pause_s: float = 1.3):
        """Record until the user stops talking. Adapts to the room's background noise."""
        self._mode = "record"
        self._finish.clear()
        while not self._cmd.empty():  # drop stale presses
            if self._cmd.get_nowait() == "quit":
                self._running = False
        self.recording.emit(True)
        frames, noise, spoke, quiet_for, started = [], [], False, 0.0, time.time()
        loud_blocks = 0
        discard = False
        try:
            while self._running and not self._finish.is_set():
                data, _ = stream.read(BLOCK)
                data = bytes(data)
                frames.append(data)
                lvl = _rms(data)
                if len(noise) < 4:           # first 0.4 s: measure background noise
                    noise.append(lvl)
                    continue
                floor = max(sum(noise) / len(noise), 120.0)
                self.level.emit(min(1.0, lvl / (floor * 8)))
                if lvl > floor * 2.6:
                    loud_blocks += 1
                    spoke, quiet_for = loud_blocks >= 3, 0.0   # at least 0.3 s of voice
                else:
                    quiet_for += BLOCK / RATE
                elapsed = time.time() - started
                if spoke and quiet_for >= pause_s:
                    break
                if not spoke and elapsed > wait_s:
                    break
                if elapsed > max_s:
                    break
            try:
                while True:
                    if self._cmd.get_nowait() == "discard":
                        discard = True
            except queue.Empty:
                pass
        finally:
            self._mode = "wake"
            self.recording.emit(False)
        if discard:
            return
        if not spoke:
            self.transcript.emit("")
            return
        threading.Thread(target=self._transcribe, args=(_wav(frames), frames), daemon=True).start()

    def _transcribe(self, wav: bytes, frames: list):
        text = ""
        try:
            if self.transcriber is not None:
                text = self.transcriber(wav)
            elif self._model is not None:
                import vosk
                rec = vosk.KaldiRecognizer(self._model, RATE)
                for f in frames:
                    rec.AcceptWaveform(f)
                text = json.loads(rec.FinalResult()).get("text", "")
        except Exception as e:
            self.problem.emit(_explain(e))
            return
        self.transcript.emit((text or "").strip())


def _explain(e: Exception) -> str:
    code = str(e)
    return {
        "quota": "I couldn't understand that because my Gemini quota is used up for now.",
        "offline": "I couldn't understand that because I can't reach the internet.",
        "busy": "Gemini was too busy to understand that. Could you say it again?",
    }.get(code, f"I couldn't understand that ({code}).")
