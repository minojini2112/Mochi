"""Small things Mochi handles instantly, without asking the language model."""
import random
import re

from mochi import config
from mochi.core.state import MochiState

HELP = (
    "Just talk to me like a friend! Some ideas:\n"
    "• \"open Spotify\", \"move my PDFs to a new folder\", \"what's this error on my screen?\"\n"
    "• \"remind me at 6 to study\", \"give me my morning brief\"\n"
    "• \"any important emails?\", \"add exam on Friday 9am to my calendar\"\n"
    "• \"summarise Downloads/lecture.pdf\", \"turn my notes into slides\"\n"
    "• \"order a pizza on ...\" (I ask before anything final)\n"
    "• \"save that as a routine called start project\"\n"
    "• \"remember that ...\", \"what do you remember about me\", \"demo\"\n"
    "• \"call me ...\" to change what I call you"
)

GREETINGS = [
    "Hi {name}! It's so nice to see you.",
    "Hello {name}! I'm right here.",
    "Hey {name}! What are we doing today?",
]
ASK_NAME = ("Hi! I'm Mochi 🍡, your new desktop companion. What should I call you? "
            "(Just type your name.)")


def greeting() -> str:
    return random.choice(GREETINGS).format(name=config.name())


def local_command(text: str):
    """Return animation steps for built-in commands, or None to ask the brain.

    Steps are (state, reply_text_or_None, duration_ms).
    """
    words = text.lower().strip().strip("!?.")
    names = {s.value: s for s in MochiState}

    if words == "demo":
        steps = []
        for s in (MochiState.LISTENING, MochiState.THINKING, MochiState.SPEAKING,
                  MochiState.WORKING, MochiState.SUCCESS, MochiState.ERROR):
            line = f"This is me {s.value}!" if s != MochiState.ERROR else \
                "And this is me when something goes wrong."
            steps.append((s, line, 2600))
        steps.append((MochiState.IDLE, "Ta-da! That's all my moods.", 0))
        return steps
    if words in names:
        return [(names[words], f"Showing my {words} face.", 0)]
    if words in ("help", "/help"):
        return [(MochiState.SPEAKING, HELP, 0)]
    return None


NOT_NAMES = {"hi", "hello", "hey", "yo", "help", "demo", "open", "close", "play", "what", "whats",
             "what's", "how", "who", "why", "when", "where", "can", "could", "please", "set", "show",
             "tell", "remind", "search", "find", "make", "turn", "move", "delete", "stop", "thanks",
             "thank", "ok", "okay", "yes", "no", "nope", "good", "fine", "i", "my", "the", "go"}
NAME_CMD = re.compile(r"^\s*(?:mochi[,!]?\s*)?(?:please\s+)?(?:call me|my name is|my name's|i'm called)\s+"
                      r"(.+?)[\s.!]*$", re.I)


def clean_name(text: str) -> str:
    """'my name is sam!' -> 'Sam'. Returns '' if it doesn't look like a name."""
    m = NAME_CMD.match(text)
    raw = m.group(1) if m else text
    raw = re.sub(r"^(?:i am|i'm|it's|its|im)\s+", "", raw.strip(), flags=re.I).strip(" .!,\"'")
    if not raw or len(raw) > 30 or len(raw.split()) > 3 or re.search(r"[\d@/\\:?]", raw):
        return ""
    if not m and raw.split()[0].lower() in NOT_NAMES:
        return ""
    return " ".join(w[:1].upper() + w[1:] for w in raw.split())
