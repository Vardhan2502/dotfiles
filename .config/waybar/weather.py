#!/usr/bin/env python3
"""Fetch and cache weather data via IP geolocation + Open-Meteo (no API key).

Usage:
  weather.py            Print Waybar JSON (uses cache if fresh < 15 min)
  weather.py --refresh  Force refresh and print Waybar JSON
  weather.py --json     Print full cached weather payload as JSON
"""

import json
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime

CACHE_FILE = os.path.expanduser("~/.cache/waybar-weather.json")
CONFIG_FILE = os.path.expanduser("~/.config/waybar/weather-location.json")
WEATHER_TTL = 15 * 60       # 15 minutes
LOCATION_TTL = 6 * 3600     # 6 hours

# WMO Weather interpretation codes -> (day_icon, night_icon, description)
WMO_CODES = {
    0: ("󰖙", "󰖔", "Clear sky"),
    1: ("󰖕", "󰼱", "Mostly clear"),
    2: ("󰖕", "󰼱", "Partly cloudy"),
    3: ("󰖐", "󰖐", "Overcast"),
    45: ("󰖑", "󰖑", "Fog"),
    48: ("󰖑", "󰖑", "Rime fog"),
    51: ("󰖗", "󰖗", "Light drizzle"),
    53: ("󰖗", "󰖗", "Drizzle"),
    55: ("󰖗", "󰖗", "Dense drizzle"),
    56: ("󰖗", "󰖗", "Freezing drizzle"),
    57: ("󰖗", "󰖗", "Heavy freezing drizzle"),
    61: ("󰖗", "󰖗", "Light rain"),
    63: ("󰖖", "󰖖", "Rain"),
    65: ("󰖖", "󰖖", "Heavy rain"),
    66: ("󰖗", "󰖗", "Freezing rain"),
    67: ("󰖖", "󰖖", "Heavy freezing rain"),
    71: ("󰖘", "󰖘", "Light snow"),
    73: ("󰖘", "󰖘", "Snow"),
    75: ("󰖘", "󰖘", "Heavy snow"),
    77: ("󰖘", "󰖘", "Snow grains"),
    80: ("󰖗", "󰖗", "Light showers"),
    81: ("󰖖", "󰖖", "Showers"),
    82: ("󰖖", "󰖖", "Violent showers"),
    85: ("󰖘", "󰖘", "Snow showers"),
    86: ("󰖘", "󰖘", "Heavy snow showers"),
    95: ("󰖓", "󰖓", "Thunderstorm"),
    96: ("󰖓", "󰖓", "Thunderstorm w/ hail"),
    99: ("󰖓", "󰖓", "Severe thunderstorm"),
}

COMPASS = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")


def weather_info(code, is_day=True):
    day_ic, night_ic, desc = WMO_CODES.get(int(code or 0), ("󰖐", "󰖐", "Unknown"))
    return (day_ic if is_day else night_ic), desc


def wind_compass(degrees):
    if degrees is None:
        return ""
    idx = int((float(degrees) + 22.5) // 45) % 8
    return COMPASS[idx]


def http_json(url, timeout=8):
    req = urllib.request.Request(
        url, headers={"User-Agent": "waybar-weather/1.0"}
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def load_cache():
    try:
        with open(CACHE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            return data
    except (OSError, ValueError):
        pass
    return None


def save_cache(data):
    os.makedirs(os.path.dirname(CACHE_FILE), exist_ok=True)
    tmp = f"{CACHE_FILE}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, CACHE_FILE)


def load_saved_location():
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if (
            isinstance(data, dict)
            and data.get("lat") is not None
            and data.get("lon") is not None
        ):
            return {
                "city": data.get("city") or "Custom",
                "region": data.get("region") or "",
                "country": data.get("country") or "",
                "lat": float(data["lat"]),
                "lon": float(data["lon"]),
                "manual": True,
            }
    except (OSError, ValueError):
        pass
    return None


def save_location(loc):
    os.makedirs(os.path.dirname(CONFIG_FILE), exist_ok=True)
    payload = {
        "city": loc.get("city") or "Custom",
        "region": loc.get("region") or "",
        "country": loc.get("country") or "",
        "lat": float(loc["lat"]),
        "lon": float(loc["lon"]),
    }
    tmp = f"{CONFIG_FILE}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    os.replace(tmp, CONFIG_FILE)


def clear_saved_location():
    try:
        os.unlink(CONFIG_FILE)
    except OSError:
        pass


def search_locations(query, count=6):
    q = (query or "").strip()
    if not q:
        return []
    params = urllib.parse.urlencode(
        {"name": q, "count": count, "language": "en", "format": "json"}
    )
    url = f"https://geocoding-api.open-meteo.com/v1/search?{params}"
    raw = http_json(url, timeout=8)
    results = []
    for item in raw.get("results") or []:
        if item.get("latitude") is None or item.get("longitude") is None:
            continue
        results.append(
            {
                "city": item.get("name") or q,
                "region": item.get("admin1") or "",
                "country": item.get("country_code") or item.get("country") or "",
                "lat": float(item["latitude"]),
                "lon": float(item["longitude"]),
                "manual": True,
            }
        )
    return results


def fetch_location(existing_loc=None):
    now = time.time()
    if (
        isinstance(existing_loc, dict)
        and not existing_loc.get("manual")
        and existing_loc.get("lat") is not None
        and existing_loc.get("lon") is not None
        and now - float(existing_loc.get("fetched_at", 0)) < LOCATION_TTL
    ):
        return existing_loc

    # Primary: ipwho.is
    try:
        d = http_json("https://ipwho.is/", timeout=6)
        if d.get("success") and d.get("latitude") is not None:
            return {
                "city": d.get("city") or d.get("region") or "Local",
                "region": d.get("region") or "",
                "country": d.get("country_code") or d.get("country") or "",
                "lat": float(d["latitude"]),
                "lon": float(d["longitude"]),
                "fetched_at": now,
            }
    except Exception:
        pass

    # Fallback: ipinfo.io
    try:
        d = http_json("https://ipinfo.io/json", timeout=6)
        loc = d.get("loc", "")
        if "," in loc:
            lat_s, lon_s = loc.split(",", 1)
            return {
                "city": d.get("city") or d.get("region") or "Local",
                "region": d.get("region") or "",
                "country": d.get("country") or "",
                "lat": float(lat_s),
                "lon": float(lon_s),
                "fetched_at": now,
            }
    except Exception:
        pass

    return existing_loc


def fetch_weather(force=False):
    cache = load_cache() or {}
    now = time.time()
    saved_loc = load_saved_location()

    cached_loc = cache.get("location") or {}
    loc_mismatch = False
    if saved_loc:
        try:
            loc_mismatch = (
                not cached_loc.get("manual")
                or abs(float(cached_loc.get("lat", 999)) - saved_loc["lat"]) > 1e-4
                or abs(float(cached_loc.get("lon", 999)) - saved_loc["lon"]) > 1e-4
            )
        except (TypeError, ValueError):
            loc_mismatch = True
    elif cached_loc.get("manual"):
        loc_mismatch = True

    if (
        not force
        and not loc_mismatch
        and cache.get("current")
        and now - float(cache.get("fetched_at", 0)) < WEATHER_TTL
    ):
        return cache

    loc = saved_loc if saved_loc else fetch_location(cached_loc)
    if not loc or loc.get("lat") is None or loc.get("lon") is None:
        return cache if cache.get("current") else None

    params = urllib.parse.urlencode(
        {
            "latitude": f"{loc['lat']:.4f}",
            "longitude": f"{loc['lon']:.4f}",
            "current": ",".join(
                [
                    "temperature_2m",
                    "relative_humidity_2m",
                    "apparent_temperature",
                    "is_day",
                    "precipitation",
                    "weather_code",
                    "surface_pressure",
                    "wind_speed_10m",
                    "wind_direction_10m",
                    "uv_index",
                    "visibility",
                ]
            ),
            "hourly": "temperature_2m,weather_code,precipitation_probability,is_day",
            "daily": ",".join(
                [
                    "weather_code",
                    "temperature_2m_max",
                    "temperature_2m_min",
                    "sunrise",
                    "sunset",
                    "precipitation_probability_max",
                    "uv_index_max",
                ]
            ),
            "timezone": "auto",
            "forecast_days": 5,
        }
    )
    url = f"https://api.open-meteo.com/v1/forecast?{params}"
    try:
        raw = http_json(url, timeout=10)
    except Exception:
        return cache if cache.get("current") else None

    cur = raw.get("current") or {}
    daily = raw.get("daily") or {}
    hourly = raw.get("hourly") or {}

    code = int(cur.get("weather_code", 0))
    is_day = bool(cur.get("is_day", 1))
    icon, desc = weather_info(code, is_day)

    # Next 6 hours starting from the current local hour
    cur_time_str = cur.get("time", "")
    cur_hour_key = cur_time_str[:13]  # "YYYY-MM-DDTHH"
    h_times = hourly.get("time") or []
    h_temps = hourly.get("temperature_2m") or []
    h_codes = hourly.get("weather_code") or []
    h_pops = hourly.get("precipitation_probability") or []
    h_days = hourly.get("is_day") or []

    start_idx = 0
    for idx, ts in enumerate(h_times):
        if ts[:13] >= cur_hour_key:
            start_idx = idx
            break

    hours_out = []
    for idx in range(start_idx, min(len(h_times), start_idx + 6)):
        ts = h_times[idx]
        try:
            dt = datetime.fromisoformat(ts)
            label = "Now" if idx == start_idx else dt.strftime("%I%p").lstrip("0").lower()
        except ValueError:
            label = ts[11:16]
        h_is_day = bool(h_days[idx]) if idx < len(h_days) else True
        h_code = int(h_codes[idx]) if idx < len(h_codes) else 0
        h_icon, _ = weather_info(h_code, h_is_day)
        hours_out.append(
            {
                "label": label,
                "temp": round(float(h_temps[idx])) if idx < len(h_temps) and h_temps[idx] is not None else None,
                "icon": h_icon,
                "pop": int(h_pops[idx]) if idx < len(h_pops) and h_pops[idx] is not None else 0,
            }
        )

    # Daily forecast (today + next 3 days)
    d_times = daily.get("time") or []
    d_codes = daily.get("weather_code") or []
    d_max = daily.get("temperature_2m_max") or []
    d_min = daily.get("temperature_2m_min") or []
    d_pops = daily.get("precipitation_probability_max") or []
    d_sunrise = daily.get("sunrise") or []
    d_sunset = daily.get("sunset") or []
    d_uv = daily.get("uv_index_max") or []

    days_out = []
    for idx in range(min(len(d_times), 4)):
        ts = d_times[idx]
        try:
            dt = datetime.fromisoformat(ts)
            label = "Today" if idx == 0 else dt.strftime("%a")
        except ValueError:
            label = ts
        d_code = int(d_codes[idx]) if idx < len(d_codes) else 0
        d_icon, d_desc = weather_info(d_code, True)
        days_out.append(
            {
                "label": label,
                "icon": d_icon,
                "desc": d_desc,
                "high": round(float(d_max[idx])) if idx < len(d_max) and d_max[idx] is not None else None,
                "low": round(float(d_min[idx])) if idx < len(d_min) and d_min[idx] is not None else None,
                "pop": int(d_pops[idx]) if idx < len(d_pops) and d_pops[idx] is not None else 0,
            }
        )

    def fmt_clock(iso_s):
        try:
            return datetime.fromisoformat(iso_s).strftime("%I:%M %p").lstrip("0")
        except Exception:
            return ""

    data = {
        "fetched_at": now,
        "updated_label": datetime.now().strftime("%I:%M %p").lstrip("0"),
        "location": loc,
        "current": {
            "temp": round(float(cur["temperature_2m"])) if cur.get("temperature_2m") is not None else None,
            "feels_like": round(float(cur["apparent_temperature"])) if cur.get("apparent_temperature") is not None else None,
            "humidity": int(cur["relative_humidity_2m"]) if cur.get("relative_humidity_2m") is not None else None,
            "wind_speed": round(float(cur["wind_speed_10m"])) if cur.get("wind_speed_10m") is not None else None,
            "wind_dir": wind_compass(cur.get("wind_direction_10m")),
            "pressure": round(float(cur["surface_pressure"])) if cur.get("surface_pressure") is not None else None,
            "uv_index": round(float(cur["uv_index"]), 1) if cur.get("uv_index") is not None else None,
            "visibility_km": round(float(cur["visibility"]) / 1000.0, 1) if cur.get("visibility") is not None else None,
            "precip": float(cur["precipitation"]) if cur.get("precipitation") is not None else 0.0,
            "rain_chance": int(d_pops[0]) if d_pops and d_pops[0] is not None else 0,
            "uv_max": round(float(d_uv[0]), 1) if d_uv and d_uv[0] is not None else None,
            "high": round(float(d_max[0])) if d_max and d_max[0] is not None else None,
            "low": round(float(d_min[0])) if d_min and d_min[0] is not None else None,
            "sunrise": fmt_clock(d_sunrise[0]) if d_sunrise else "",
            "sunset": fmt_clock(d_sunset[0]) if d_sunset else "",
            "icon": icon,
            "desc": desc,
            "code": code,
            "is_day": is_day,
        },
        "hourly": hours_out,
        "daily": days_out,
    }
    save_cache(data)
    return data


def format_waybar(data):
    if not data or not data.get("current") or data["current"].get("temp") is None:
        return {"text": "󰖐 --°", "class": "offline"}
    cur = data["current"]
    icon = cur.get("icon", "󰖐")
    temp = cur.get("temp")
    stale = time.time() - float(data.get("fetched_at", 0)) > WEATHER_TTL * 2
    return {
        "text": f"{icon}  {temp}°C",
        "class": "stale" if stale else "ok",
    }


def main():
    args = sys.argv[1:]
    force = "--refresh" in args
    want_json = "--json" in args
    if "--auto-location" in args:
        clear_saved_location()
        force = True
    elif "--set-location" in args:
        idx = args.index("--set-location")
        query = " ".join(args[idx + 1 :]).strip()
        if not query:
            print("Usage: weather.py --set-location <city>", file=sys.stderr)
            sys.exit(2)
        try:
            matches = search_locations(query, count=1)
        except Exception as exc:
            print(f"Location lookup failed: {exc}", file=sys.stderr)
            sys.exit(1)
        if not matches:
            print(f"No location found for: {query}", file=sys.stderr)
            sys.exit(1)
        save_location(matches[0])
        force = True
    data = fetch_weather(force=force)
    if want_json:
        print(json.dumps(data or {}, ensure_ascii=False))
    else:
        print(json.dumps(format_waybar(data), ensure_ascii=False))


if __name__ == "__main__":
    main()
