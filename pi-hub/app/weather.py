"""Real weather, never guessed: Open-Meteo (free, no account or key). Only the city name and its map position leave
the computer. Understands typos ("wats the wether tmrw") and everyday questions ("do I need a jacket?").
"""
from __future__ import annotations

import datetime as dt
import re

import httpx

_ASK = re.compile(
    r"\b(?:weather|wether|whether\s+(?:like|today|tomorrow|tmrw|outside)|wheather|weathr|wheater|weahter|forecast|"
    r"forcast|forcaste|temperature|temp\s+(?:outside|today|tomorrow|tmrw)|"
    r"(?:is|will)\s+it\s+(?:gonna\s+|going\s+to\s+)?(?:be\s+)?(?:rain|snow|storm|sunny|cold|hot|warm|windy|cloudy)|"
    r"(?:gonna|going\s+to|will\s+it)\s+(?:rain|snow|storm)|"
    r"how\s+(?:hot|cold|warm)\s+(?:is\s+it|will\s+it\s+be|outside)|"
    r"do\s+i\s+need\s+(?:a|an|my)?\s*(?:jacket|coat|umbrella|sweater|hoodie|sunscreen)|"
    r"should\s+i\s+(?:wear|bring)\s+(?:a|an|my)?\s*(?:jacket|coat|umbrella|sweater|hoodie|shorts))\b", re.I)

_CODES = {0: "clear", 1: "mostly clear", 2: "partly cloudy", 3: "cloudy", 45: "foggy", 48: "foggy",
          51: "light drizzle", 53: "drizzle", 55: "heavy drizzle", 56: "freezing drizzle", 57: "freezing drizzle",
          61: "light rain", 63: "rain", 65: "heavy rain", 66: "freezing rain", 67: "freezing rain",
          71: "light snow", 73: "snow", 75: "heavy snow", 77: "snow grains", 80: "rain showers", 81: "rain showers",
          82: "heavy rain showers", 85: "snow showers", 86: "heavy snow showers", 95: "thunderstorms",
          96: "thunderstorms with hail", 99: "thunderstorms with hail"}
_DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


_GENERAL = re.compile(r"\b(?:boil\w*|freez\w*|melt\w*|difference|between|climate|average|celsius|fahrenheit|kelvin|"
                      r"planet|sun'?s|surface|body|oven|cook\w*|water|science|define|definition|mean(?:s|ing)?|causes?|"
                      r"why|explain|history|record|hottest|coldest|ever|absolute|convert)\b", re.I)
_NOW = re.compile(r"\b(?:today|tonight|tomorrow|tmrw|tmr|outside|right\s+now|this\s+(?:week|weekend|morning|afternoon|"
                  r"evening)|forecast|forcast|jacket|coat|umbrella|sweater|hoodie|sunscreen|shorts|here)\b", re.I)


def is_weather(text: str) -> bool:
    """The weather where you are (or a named city), not a science question that mentions temperature or climate."""
    t = text or ""
    if not _ASK.search(t):
        return False
    return not (_GENERAL.search(t) and not _NOW.search(t))


def place_in(text: str) -> str:
    """'weather in Chicago tomorrow' -> 'Chicago' ('' when no place is named)."""
    m = re.search(r"\b(?:in|for|at|near)\s+(?P<p>[a-z][a-z .'-]{1,40}?)(?:\s+(?:today|tonight|tomorrow|tmrw|tmr|this|"
                  r"on|next|right\s+now|now|rn|later|over|for)\b|[?.!,]|$)", text or "", re.I)
    if not m:
        return ""
    p = m.group("p").strip()
    if re.fullmatch(r"(?:the\s+)?(?:morning|afternoon|evening|weekend|week|area|city|town|here|my\s+area|a\s+bit|"
                    r"general|\w+day)", p, re.I):
        return ""
    return p


def which_day(text: str, today: dt.date | None = None) -> tuple[int, str]:
    """(days from today, how to say it): 0 'today', 1 'tomorrow', the weekend, a named day."""
    t = (text or "").lower()
    today = today or dt.date.today()
    if re.search(r"\b(?:tomorrow|tmrw|tmr|tomorow|tommorow|tommorrow|2morrow|tmro)\b", t):
        return 1, "tomorrow"
    if re.search(r"\bweekend\b", t):
        n = (5 - today.weekday()) % 7
        return n, "Saturday" if n else "today (Saturday)"
    for i, d in enumerate(_DAYS):
        if re.search(rf"\b{d}\b", t):
            n = (i - today.weekday()) % 7
            return n, "today" if n == 0 else d.capitalize()
    if re.search(r"\btonight\b", t):
        return 0, "tonight"
    return 0, "today"


_CACHE: dict = {}


def geocode(place: str) -> dict | None:
    import time as _t

    hit = _CACHE.get(('g', place.lower()))
    if hit and _t.time() - hit[0] < 86400:
        return hit[1]
    out = _geocode(place)
    if out:
        _CACHE[('g', place.lower())] = (_t.time(), out)
    return out


def _geocode(place: str) -> dict | None:
    r = httpx.get("https://geocoding-api.open-meteo.com/v1/search",
                  params={"name": place, "count": 1, "language": "en", "format": "json"}, timeout=8)
    res = (r.json().get("results") or [None])[0]
    if not res:
        return None
    label = ", ".join(x for x in (res.get("name"), res.get("admin1")) if x)
    return {"lat": res["latitude"], "lon": res["longitude"], "label": label}


def forecast(lat: float, lon: float) -> dict:
    import time as _t

    key = ('f', round(lat, 2), round(lon, 2))
    hit = _CACHE.get(key)
    if hit and _t.time() - hit[0] < 600:  # the same forecast for 10 minutes (fetched while you type)
        return hit[1]
    out = _forecast(lat, lon)
    if out:
        _CACHE[key] = (_t.time(), out)
    return out


def _forecast(lat: float, lon: float) -> dict:
    r = httpx.get("https://api.open-meteo.com/v1/forecast", params={
        "latitude": lat, "longitude": lon, "timezone": "auto", "forecast_days": 7,
        "temperature_unit": "fahrenheit", "wind_speed_unit": "mph", "precipitation_unit": "inch",
        "current": "temperature_2m,apparent_temperature,weather_code,wind_speed_10m",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max"}, timeout=8)
    r.raise_for_status()
    return r.json()


def describe(data: dict, label: str, day: int, day_word: str, text: str = "") -> str:
    daily = data.get("daily") or {}
    i = min(day, len(daily.get("time") or [0]) - 1)
    hi, lo = round(daily["temperature_2m_max"][i]), round(daily["temperature_2m_min"][i])
    sky = _CODES.get(int(daily["weather_code"][i]), "mixed")
    rain = daily.get("precipitation_probability_max", [None] * 7)[i]
    when = day_word[0].upper() + day_word[1:]
    if day == 0 and data.get("current"):
        c = data["current"]
        now = round(c["temperature_2m"])
        feels = round(c.get("apparent_temperature", now))
        line = (f"Right now in {label}: {now}°F" + (f" (feels like {feels}°F)" if abs(feels - now) >= 4 else "") +
                f", {_CODES.get(int(c['weather_code']), sky)}. Today: high {hi}°F, low {lo}°F")
    else:
        line = f"{when} in {label}: {sky}, high {hi}°F, low {lo}°F"
    if rain is not None and rain >= 20:
        wet = "snow" if re.search(r"snow", sky) or hi <= 34 else "rain"
        line += f", {rain}% chance of {wet}"
    line += "."
    t = (text or "").lower()
    if re.search(r"jacket|coat|sweater|hoodie", t):
        line += (" Yes, bring a warm coat." if hi < 45 else " A light jacket is a good idea." if hi < 62
                 else " You probably won't need one.")
    elif re.search(r"umbrella", t):
        line += " Yes, take an umbrella." if (rain or 0) >= 40 else " You probably won't need one."
    elif re.search(r"shorts", t):
        line += " Shorts weather!" if hi >= 72 else " Probably too cold for shorts."
    elif re.search(r"sunscreen", t):
        line += " Yes, if you'll be outside a while." if sky in ("clear", "mostly clear") and hi >= 60 else " Probably not needed."
    return line
