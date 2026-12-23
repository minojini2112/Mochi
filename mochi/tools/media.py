"""Actually playing songs and videos (not just opening a search page)."""
import json
import os
import re
import time
import urllib.parse
import webbrowser
from pathlib import Path

from mochi.tools import SAFE, Result, ToolError, tool, win
from mochi.tools.web import _duckduckgo_raw, _fetch

VK_MEDIA_PLAY_PAUSE = 0xB3


def _youtube_first(query: str):
    """(video_id, title) of the top YouTube result, or None."""
    page = _fetch("https://www.youtube.com/results?search_query=" + urllib.parse.quote_plus(query),
                  headers={"Cookie": "CONSENT=YES+1"})
    # Each result looks like: "videoRenderer":{"videoId":"abc123xyz00", ... "title":{"runs":[{"text":"..."}]
    for m in re.finditer(r'"videoRenderer":\{"videoId":"([\w-]{11})"(.{0,1500}?)"title":\{"runs":\[\{"text":"(.*?)"\}',
                         page, re.S):
        try:
            title = json.loads(f'"{m.group(3)}"')
        except ValueError:
            title = m.group(3)
        return m.group(1), title
    m = re.search(r'"videoId":"([\w-]{11})"', page)
    return (m.group(1), query) if m else None


@tool("Play a song or video on YouTube right away (finds the best match and starts it playing "
      "in the browser). Use this whenever the user says 'play ...' and doesn't ask for Spotify.",
      {"query": ("string", "Song, artist or video to play, e.g. 'shape of you ed sheeran'")})
def play_youtube(query: str) -> Result:
    try:
        found = _youtube_first(query)
    except Exception:
        found = None
    if not found:
        webbrowser.open("https://www.youtube.com/results?search_query=" + urllib.parse.quote_plus(query))
        return Result(f"I couldn't pick a video automatically, so I opened YouTube results for '{query}'. "
                      "Click the one you want.")
    vid, title = found
    webbrowser.open(f"https://www.youtube.com/watch?v={vid}&autoplay=1")
    if win.IS_WINDOWS:
        for _ in range(16):
            time.sleep(0.5)
            if any("youtube" in w["title"].lower() for w in win.list_windows()):
                return Result(f"Playing '{title}' on YouTube. Verified: a YouTube window is open. "
                              "(If the browser blocked autoplay, one click on the video starts it.)")
    return Result(f"Opened '{title}' on YouTube; it should start playing.")


def _spotify_exe():
    for p in (Path(os.environ.get("APPDATA", "")) / "Spotify" / "Spotify.exe",
              Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WindowsApps" / "Spotify.exe"):
        if p.exists():
            return p
    return None


def _spotify_window():
    for w in win.list_windows():
        if w["exe"] == "spotify.exe":
            return w
    return None


def _spotify_track_id(query: str):
    page = _duckduckgo_raw(f"open.spotify.com track {query}")
    page = urllib.parse.unquote(page)
    m = re.search(r"open\.spotify\.com/track/([A-Za-z0-9]{22})", page)
    return m.group(1) if m else None


@tool("Play a song on Spotify (uses the Spotify app if it's installed, otherwise the Spotify website). "
      "Use when the user asks for Spotify, or 'play <song> on Spotify'.",
      {"query": ("string", "Song and artist, e.g. 'blinding lights the weeknd'")})
def play_spotify(query: str) -> Result:
    win.require_windows()
    try:
        track = _spotify_track_id(query)
    except Exception:
        track = None
    app = _spotify_exe() or _spotify_window()
    if not app:
        if track:
            webbrowser.open(f"https://open.spotify.com/track/{track}")
            return Result("Opened the song on the Spotify website. Browsers don't let websites start "
                          "music by themselves, so press the green play button once. Tip: installing the "
                          "Spotify app lets me start songs fully by myself, or I can play it on YouTube.")
        webbrowser.open("https://open.spotify.com/search/" + urllib.parse.quote(query))
        return Result(f"Opened Spotify search for '{query}' in the browser; click the song to play it.")

    if not track:
        os.startfile("spotify:search:" + urllib.parse.quote(query))
        return Result(f"Opened Spotify and searched for '{query}'. I couldn't find the exact track to "
                      "start, so please click it.")

    os.startfile(f"spotify:track:{track}")
    # Spotify's window title becomes "Artist - Song" while something is playing.
    words = [w for w in re.findall(r"\w+", query.lower()) if len(w) > 2]

    def playing_title():
        w = _spotify_window()
        t = (w or {}).get("title", "")
        return t if " - " in t and (not words or any(x in t.lower() for x in words)) else ""

    for attempt in range(3):
        for _ in range(8):
            time.sleep(0.5)
            t = playing_title()
            if t:
                return Result(f"Playing on Spotify. Verified: Spotify shows '{t}'.")
        w = _spotify_window()
        if not w:
            continue
        win.focus(w["hwnd"])
        time.sleep(0.4)
        if attempt == 0:
            win.press_key(0x0D)          # Enter plays the opened track
        else:
            win.press_key(VK_MEDIA_PLAY_PAUSE)
    return Result("Opened the song in the Spotify app, but I couldn't confirm it started. "
                  "If it's not playing, press the green play button once.")


@tool("Pause or resume whatever music or video is playing.")
def pause_or_resume() -> Result:
    win.require_windows()
    win.press_key(VK_MEDIA_PLAY_PAUSE)
    return Result("Pressed play/pause.")
