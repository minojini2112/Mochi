"""Reminders, routines and the morning brief."""
import json
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime

from mochi import config
from mochi.services import reminders as store
from mochi.tools import CHANGE, Result, ToolError, tool

BRIEF_ID = "morning-brief"
BRIEF_REQUEST = "Give me my morning brief."


def _when_label(a: dict) -> str:
    try:
        when = store.parse_when(a.get("when", ""))
        return store.nice_time(when.strftime(store.FMT))
    except ValueError:
        return a.get("when", "?")


@tool("Set a reminder for the user, or a routine Mochi runs itself at a time. Use kind='say' to remind "
      "the user of something ('study', 'call mum'), kind='task' for a request Mochi should carry out "
      "then (e.g. 'open my study playlist'). Can repeat.",
      {"when": ("string", "When: an exact local time 'YYYY-MM-DDTHH:MM' (preferred), or '6pm', "
                          "'in 20 minutes', 'tomorrow 7am'"),
       "message": ("string", "What to remind the user of, or the request to run for kind='task'"),
       "repeat": ("string", "none (default), daily, weekdays, weekly or hourly", False),
       "kind": ("string", "say (default) or task", False)},
      risk=CHANGE,
      explain=lambda a: (f"{'Run' if a.get('kind') == 'task' else 'Remind you'} at {_when_label(a)}"
                         f"{'' if a.get('repeat', 'none') in ('', 'none') else ', ' + a['repeat']}: "
                         f"{a.get('message', '')}"))
def set_reminder(when: str, message: str, repeat: str = "none", kind: str = "say") -> Result:
    try:
        moment = store.parse_when(when)
    except ValueError as e:
        raise ToolError(f"{e}. Please give the time as YYYY-MM-DDTHH:MM.")
    if moment < datetime.now().replace(second=0, microsecond=0):
        raise ToolError("That time is already in the past.")
    item = store.add(moment, message, (repeat or "none").lower(), (kind or "say").lower())
    return Result(f"Saved. {store.describe(item)}",
                  undo=lambda: (store.remove(item["id"]), "Removed that reminder.")[1],
                  undo_label="remove the reminder")


@tool("List the user's upcoming reminders and routines (with their ids).")
def list_reminders() -> Result:
    items = store.load()
    if not items:
        return Result("There are no reminders or routines set.")
    return Result("Upcoming:\n" + "\n".join(store.describe(r) for r in items))


@tool("Cancel a reminder or routine by its id (see list_reminders).",
      {"reminder_id": ("string", "The id shown in brackets by list_reminders")}, risk=CHANGE)
def cancel_reminder(reminder_id: str) -> Result:
    item = store.remove(reminder_id.strip("[] "))
    if not item:
        raise ToolError(f"There's no reminder with id {reminder_id}.")
    return Result(f"Cancelled: {store.describe(item)}",
                  undo=lambda: (store.restore(item), "Put the reminder back.")[1],
                  undo_label="put the reminder back")


# ------------------------------------------------------------------ weather
WEATHER_CODES = {
    0: "clear sky", 1: "mostly clear", 2: "partly cloudy", 3: "overcast", 45: "fog", 48: "fog",
    51: "light drizzle", 53: "drizzle", 55: "heavy drizzle", 61: "light rain", 63: "rain",
    65: "heavy rain", 66: "freezing rain", 67: "freezing rain", 71: "light snow", 73: "snow",
    75: "heavy snow", 77: "snow grains", 80: "rain showers", 81: "rain showers",
    82: "violent rain showers", 85: "snow showers", 86: "snow showers", 95: "thunderstorms",
    96: "thunderstorms with hail", 99: "thunderstorms with hail",
}


def _get_json(url: str, timeout: int = 12):
    req = urllib.request.Request(url, headers={"User-Agent": "Mochi-desktop-companion"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def weather_text(city: str) -> str:
    """Today's weather from Open-Meteo (free, no key needed)."""
    geo = _get_json("https://geocoding-api.open-meteo.com/v1/search?count=1&format=json&name="
                    + urllib.parse.quote(city))
    if not geo.get("results"):
        raise ToolError(f"I couldn't find a place called '{city}'.")
    place = geo["results"][0]
    q = urllib.parse.urlencode({
        "latitude": place["latitude"], "longitude": place["longitude"], "timezone": "auto",
        "current": "temperature_2m,apparent_temperature,weather_code",
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max,weather_code",
        "forecast_days": 1})
    w = _get_json("https://api.open-meteo.com/v1/forecast?" + q)
    cur, day = w.get("current", {}), w.get("daily", {})
    first = lambda key: (day.get(key) or [None])[0]
    return (f"Weather in {place['name']}, {place.get('country', '')}: now {cur.get('temperature_2m')}°C "
            f"(feels like {cur.get('apparent_temperature')}°C), "
            f"{WEATHER_CODES.get(cur.get('weather_code'), 'mixed')}. Today {first('temperature_2m_min')}"
            f"–{first('temperature_2m_max')}°C, {WEATHER_CODES.get(first('weather_code'), 'mixed')}, "
            f"{first('precipitation_probability_max')}% chance of rain.")


@tool("Get the weather right now and today for a city (fast, no web search needed).",
      {"city": ("string", "City name; empty = the user's home city from settings", False)})
def get_weather(city: str = "") -> Result:
    city = city or config.brain_settings().get("city", "")
    if not city:
        raise ToolError("I don't know which city. Ask the user, or they can set \"city\" in settings.")
    try:
        return Result(weather_text(city))
    except ToolError:
        raise
    except Exception as e:
        raise ToolError(f"I couldn't get the weather: {e}")


def headlines(n: int = 6) -> list:
    """Top news headlines from Google News RSS (no key needed)."""
    country = (config.brain_settings().get("news_country") or "US").upper()
    url = f"https://news.google.com/rss?hl=en-{country}&gl={country}&ceid={country}:en"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=12) as r:
        root = ET.fromstring(r.read())
    return [item.findtext("title", "").strip() for item in root.iter("item")][:n]


@tool("Collect everything for the user's morning brief: date, weather, today's calendar, unread "
      "email, reminders and top news. Then tell the user the highlights warmly in a few sentences.")
def morning_brief() -> Result:
    s = config.brain_settings()
    parts = [f"Today is {datetime.now():%A, %d %B %Y}."]
    if s.get("city"):
        try:
            parts.append(weather_text(s["city"]))
        except Exception as e:
            parts.append(f"(Weather unavailable: {e})")
    else:
        parts.append("(No home city set, so no weather. The user can say 'my city is ...'.)")
    try:
        from mochi.tools import google
        if google.is_set_up():
            parts.append(google.calendar_events(days=1).message)
            parts.append(google.gmail_list("is:unread in:inbox newer_than:2d", 5).message)
    except Exception as e:
        parts.append(f"(Calendar/email unavailable: {e})")
    today = datetime.now().strftime("%Y-%m-%d")
    todays = [store.describe(r) for r in store.load()
              if r["when"].startswith(today) and r["id"] != BRIEF_ID]
    parts.append("Reminders today:\n" + "\n".join(todays) if todays else "No reminders today.")
    try:
        parts.append("Top news:\n" + "\n".join(f"- {h}" for h in headlines()))
    except Exception as e:
        parts.append(f"(News unavailable: {e})")
    return Result("\n\n".join(parts))


@tool("Turn the daily morning brief on or off, and set its time and the user's home city (for weather).",
      {"time": ("string", "Time like '07:30' (24-hour) or '7:30am'", False),
       "city": ("string", "The user's home city for the weather", False),
       "enabled": ("boolean", "true to turn it on (default), false to turn it off", False)},
      risk=CHANGE,
      explain=lambda a: ("Turn off the morning brief" if a.get("enabled") is False else
                         f"Give you a morning brief every day at {a.get('time') or 'the usual time'}"
                         + (f" (weather for {a['city']})" if a.get("city") else "")))
def configure_morning_brief(time: str = "", city: str = "", enabled: bool = True) -> Result:
    if city:
        config.save_brain_setting("city", city.strip())
    if not enabled:
        config.save_brain_setting("morning_brief_time", "")
        store.remove(BRIEF_ID)
        return Result("The morning brief is turned off.")
    time = time or config.brain_settings().get("morning_brief_time") or "08:00"
    try:
        moment = store.parse_when(time)
    except ValueError as e:
        raise ToolError(str(e))
    config.save_brain_setting("morning_brief_time", moment.strftime("%H:%M"))
    store.add(moment, BRIEF_REQUEST, "daily", "task", rid=BRIEF_ID)
    city = config.brain_settings().get("city") or "no city set yet"
    return Result(f"Morning brief set for {moment:%H:%M} every day (weather: {city}).")


@tool("Save the user's home city (used for weather and the morning brief).",
      {"city": ("string", "City name, e.g. Colombo")}, risk=CHANGE,
      explain=lambda a: f"Remember that your home city is {a.get('city')}")
def set_home_city(city: str) -> Result:
    old = config.brain_settings().get("city", "")
    config.save_brain_setting("city", city.strip())
    return Result(f"Home city set to {city.strip()}.",
                  undo=lambda: (config.save_brain_setting("city", old), "Put the old city back.")[1],
                  undo_label="put the old city back")
