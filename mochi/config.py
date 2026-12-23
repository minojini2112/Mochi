"""Central settings for Mochi. Values the user changes are kept in QSettings."""
from PySide6.QtCore import QSettings

USER_NAME = ""          # the user's name; asked on first launch, saved as "user_name" in settings
ASSISTANT_NAME = "Mochi"

# Character size in pixels (the window adds a margin for effects around it).
CHARACTER_SIZE = 140
WINDOW_MARGIN = 50

# How long one-shot states (success, error) last before Mochi relaxes to idle.
TRANSIENT_STATE_MS = 2200

# Palette
BODY_COLOR = "#FFF4F1"
BODY_SHADE = "#F7D9D4"
OUTLINE_COLOR = "#E8B8B0"
BLUSH_COLOR = "#FF9FB2"
EYE_COLOR = "#3B2F3A"
ACCENT_COLOR = "#FF7AA2"
LISTEN_COLOR = "#59C3FF"
THINK_COLOR = "#B39DFF"
WORK_COLOR = "#FFB547"
SUCCESS_COLOR = "#5AD48A"
ERROR_COLOR = "#FF6B6B"


def settings() -> QSettings:
    return QSettings("Mochi", "MochiCompanion")


# ---------------------------------------------------------------- brain
# Editable by the user in data/settings.json (created on first run).
import json as _json
from pathlib import Path as _Path

SETTINGS_FILE = _Path(__file__).resolve().parents[1] / "data" / "settings.json"
BRAIN_DEFAULTS = {
    "user_name": "",                 # what Mochi calls you (asked on first launch)
    "provider": "gemini",            # "gemini" (online) or "ollama" (offline, on this laptop)
    "gemini_api_key": "",
    "gemini_models": ["gemini-3.5-flash", "gemini-3.1-flash-lite"],
    "ollama_url": "http://localhost:11434",
    "model": "llama3.2",
    "temperature": 0.7,
    "remember_turns": 20,
    # Phase 4: when Mochi asks before acting.
    #   "careful"  = before anything that changes something
    #   "normal"   = before risky things (deleting, running commands)
    #   "trusting" = only for deleting and commands
    "permission_level": "normal",
    # Phase 3: voice
    "wake_word": True,                 # listen for "Hey Mochi" (needs the offline wake model)
    "push_to_talk_hotkey": "ctrl+alt+m",
    "stop_hotkey": "ctrl+alt+s",
    "speak_replies": "voice",          # "voice" (when you talked), "always" or "never"
    "voice": "en-US-AnaNeural",        # any Microsoft Edge voice name
    "transcribe_models": ["gemini-3.5-flash", "gemini-3.1-flash-lite"],
    # Reminders and the morning brief
    "city": "",                        # home city, for weather (e.g. "Colombo")
    "news_country": "US",              # 2-letter country code for news headlines (e.g. "LK", "GB")
    "morning_brief_time": "",          # e.g. "07:30"; empty = off (or ask Mochi to set it)
    # Proactive help
    "proactive": True,                 # master switch for nudges
    "nudge_battery": True,
    "low_battery_percent": 20,
    "nudge_breaks": True,
    "break_after_minutes": 50,
    "nudge_errors": True,              # offer help when an error window appears
    "habit_tips": True,                # suggest shortcuts from habits
    "learn_habits": True,              # remember favourite apps and frequent tasks (on this laptop)
    # Browser control: "msedge" (default), "chrome" or "chromium"
    "browser": "msedge",
    # Phone remote (Telegram). See README.
    "telegram_bot_token": "",
    "telegram_user_id": 0,
    "telegram_reminders": True,        # also send reminders to the phone
}


def brain_settings() -> dict:
    current = {}
    try:
        current = _json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    merged = {**BRAIN_DEFAULTS, **current}
    if merged != current:
        SETTINGS_FILE.parent.mkdir(exist_ok=True)
        SETTINGS_FILE.write_text(_json.dumps(merged, indent=2), encoding="utf-8")
    return merged


def name() -> str:
    """What Mochi calls its user ("friend" until they've told Mochi their name)."""
    return USER_NAME or "friend"


def set_user_name(value: str) -> None:
    global USER_NAME
    USER_NAME = value.strip()
    save_brain_setting("user_name", USER_NAME)


def save_brain_setting(key: str, value) -> None:
    current = brain_settings()
    current[key] = value
    SETTINGS_FILE.parent.mkdir(exist_ok=True)
    SETTINGS_FILE.write_text(_json.dumps(current, indent=2), encoding="utf-8")


USER_NAME = (brain_settings().get("user_name") or "").strip()
