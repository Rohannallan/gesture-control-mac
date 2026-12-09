"""The day's heat, from Open-Meteo, for Ruby (owner, 9 December 2026: "get the weather data from internet").

    .venv/bin/python -m gesture_control.weather city Hyderabad          # once: choose the city
    .venv/bin/python -m gesture_control.weather city Visakhapatnam --region coastal
    .venv/bin/python -m gesture_control.weather show                    # fetch now and print

What leaves the Mac: the city name once (to find it), then only its coordinates rounded to 0.1°
(about 10 km), never the Mac's own position. What comes back: daily highs. No key, no account.

Heat is judged by the India Meteorological Department's published heatwave definition, applied
to Open-Meteo's forecast for one point (IMD declares a heatwave from two or more stations on two
days; this is a forecast, so Ruby calls it "heatwave conditions forecast", never an IMD warning):

- the day's high is at least 40 °C on the plains (37 °C coastal, 30 °C hills) and at least 4.5 °C
  above normal (severe: more than 6.4 °C above), or
- the high is at least 45 °C (severe: at least 47 °C), whatever the normal.

"Normal" is the 1991–2020 mean high for those calendar days from Open-Meteo's archive (ERA5), fetched
once and kept: an approximation of IMD's station normals. Without it, only the absolute 45/47 °C
rule is used, and the reason is said. A failed fetch leaves the last forecast with its age, or
nothing: never a made-up temperature. Nothing here waits on the camera loop or blocks an alert.
"""

import argparse
import json
import statistics
import threading
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

PATH = Path.home() / "Library" / "Application Support" / "GestureLayer" / "weather.json"
GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
TIMEOUT_S = 10.0
REFRESH_S = 3 * 3600  # a forecast older than this is fetched again
STALE_S = 18 * 3600  # older than this, Ruby no longer gives it as today's forecast
ROUND = 1  # decimal places of the coordinates sent: 0.1° is about 10 km
NORMAL_YEARS = (1991, 2020)
NORMAL_WINDOW_DAYS = 3  # each calendar day's normal is the mean over ±3 days, every year

# IMD's heatwave definition (mausam.imd.gov.in/pdfs/heatcolduser/Definition.pdf).
THRESHOLD_C = {"plains": 40.0, "coastal": 37.0, "hills": 30.0}
DEPARTURE_C, SEVERE_DEPARTURE_C = 4.5, 6.4
ABSOLUTE_C, SEVERE_ABSOLUTE_C = 45.0, 47.0
HEATWAVE, SEVERE = "heatwave", "severe heatwave"


def _get(url, params, opener):
    with opener(url + "?" + urllib.parse.urlencode(params), timeout=TIMEOUT_S) as response:
        return json.load(response)


def find_city(name, *, opener=urllib.request.urlopen):
    """Places called `name`, as (label, latitude, longitude): the most populous first."""
    data = _get(GEOCODE_URL, {"name": name, "count": 5, "language": "en", "format": "json"}, opener)
    places = []
    for place in data.get("results") or ():
        label = ", ".join(part for part in (place.get("name"), place.get("admin1"), place.get("country")) if part)
        places.append((label, round(place["latitude"], ROUND), round(place["longitude"], ROUND)))
    return places


def heat_level(high, normal, region="plains"):
    """HEATWAVE, SEVERE or None for a day's high (°C). `normal` may be None: then only the
    absolute rule applies."""
    if high is None:
        return None
    if high >= SEVERE_ABSOLUTE_C:
        return SEVERE
    level = HEATWAVE if high >= ABSOLUTE_C else None
    if normal is not None and high >= THRESHOLD_C[region]:
        departure = high - normal
        if departure > SEVERE_DEPARTURE_C:
            return SEVERE
        if departure >= DEPARTURE_C:
            level = HEATWAVE
    return level


def normals_from(daily):
    """{"MM-DD": mean high} from an archive's daily highs, each day ± NORMAL_WINDOW_DAYS."""
    by_day = {}
    for day, high in zip(daily.get("time", ()), daily.get("temperature_2m_max", ())):
        if high is None:
            continue
        when = date.fromisoformat(day)
        for shift in range(-NORMAL_WINDOW_DAYS, NORMAL_WINDOW_DAYS + 1):
            by_day.setdefault((when + timedelta(days=shift)).strftime("%m-%d"), []).append(high)
    return {key: round(statistics.fmean(values), 1) for key, values in sorted(by_day.items())}


class Weather:
    """The chosen city, its normals and its latest forecast, kept in one local file."""

    def __init__(self, path=PATH, *, opener=urllib.request.urlopen, now=datetime.now):
        self.path, self._open, self._now = Path(path), opener, now
        self._lock = threading.Lock()

    def load(self):
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _save(self, data):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        temporary.replace(self.path)

    def choose(self, label, latitude, longitude, region="plains"):
        """Keep the city; its forecast and normals are fetched again."""
        if region not in THRESHOLD_C:
            raise ValueError(f"region must be one of {', '.join(THRESHOLD_C)}")
        with self._lock:
            self._save({"city": label, "latitude": round(latitude, ROUND), "longitude": round(longitude, ROUND),
                        "region": region})

    def refresh(self, *, force=False):
        """Fetch the forecast (and the normals, once) when due. Returns the kept data. A failure
        keeps what was there and records the error in words."""
        with self._lock:
            data = self.load()
            if "latitude" not in data:
                return data
            now = self._now().astimezone()
            fetched = data.get("fetched_at")
            if not force and fetched and (now - datetime.fromisoformat(fetched)).total_seconds() < REFRESH_S:
                return data
            place = {"latitude": data["latitude"], "longitude": data["longitude"]}
            try:
                forecast = _get(FORECAST_URL, {**place, "daily": "temperature_2m_max,apparent_temperature_max",
                                               "timezone": "auto", "forecast_days": 3}, self._open)["daily"]
                data["days"] = [{"date": day, "high": high, "feels": feels} for day, high, feels in
                                zip(forecast["time"], forecast["temperature_2m_max"],
                                    forecast["apparent_temperature_max"])]
                data["fetched_at"] = now.isoformat(timespec="seconds")
                data.pop("error", None)
            except (OSError, ValueError, KeyError, TypeError) as error:
                data["error"] = f"the forecast could not be fetched ({type(error).__name__})"
            if "normals" not in data:
                try:
                    start, end = NORMAL_YEARS
                    archive = _get(ARCHIVE_URL, {**place, "start_date": f"{start}-01-01",
                                                 "end_date": f"{end}-12-31", "daily": "temperature_2m_max",
                                                 "timezone": "auto"}, self._open)["daily"]
                    data["normals"] = normals_from(archive)
                except (OSError, ValueError, KeyError, TypeError):
                    pass  # tried again at the next refresh; meanwhile only the absolute rule applies
            self._save(data)
            return data

    def today(self, data=None):
        """Today's forecast as a dict (date, high, feels, normal, level), or None when there is
        no forecast younger than STALE_S."""
        data = self.load() if data is None else data
        fetched = data.get("fetched_at")
        now = self._now().astimezone()
        if not fetched or (now - datetime.fromisoformat(fetched)).total_seconds() > STALE_S:
            return None
        for day in data.get("days", ()):
            if day["date"] == now.date().isoformat():
                normal = (data.get("normals") or {}).get(now.strftime("%m-%d"))
                return {**day, "normal": normal, "level": heat_level(day["high"], normal, data.get("region", "plains"))}
        return None

    def words(self):
        """The weather for Ruby's conversation, in words, or None."""
        data = self.load()
        day = self.today(data)
        if day is None:
            return None
        text = (f"Forecast for {data['city']} today (Open-Meteo): high {round(day['high'])} °C, "
                f"feels like {round(day['feels'])} °C" if day["feels"] is not None
                else f"Forecast for {data['city']} today (Open-Meteo): high {round(day['high'])} °C")
        if day["normal"] is not None:
            text += f", normal for the date about {round(day['normal'])} °C"
        if day["level"]:
            text += f". By IMD's definition, {day['level']} conditions are forecast"
        return text + "."

    def warning(self):
        """What Ruby says when she wakes on a heat day, once a day; None otherwise."""
        with self._lock:
            data = self.load()
            day = self.today(data)
            if day is None or day["level"] is None or data.get("warned") == day["date"]:
                return None
            data["warned"] = day["date"]
            self._save(data)
        return (f"Sir, {day['level']} conditions are forecast in {data['city']} today: "
                f"a high of {round(day['high'])} degrees. Please drink water through the day, stay out of the "
                f"afternoon sun, and check on anyone older at home.")


def refresh_in_background(weather=None):
    """Fetch on a thread of its own, so nothing waits for the network."""
    weather = weather or Weather()
    thread = threading.Thread(target=weather.refresh, name="weather", daemon=True)
    thread.start()
    return thread


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="action", required=True)
    city = sub.add_parser("city", help="choose the city (only its rounded coordinates are sent)")
    city.add_argument("name", nargs="+")
    city.add_argument("--region", choices=sorted(THRESHOLD_C), default="plains")
    sub.add_parser("show", help="fetch now and print today's forecast")
    args = parser.parse_args(argv)
    weather = Weather()
    if args.action == "city":
        places = find_city(" ".join(args.name))
        if not places:
            print("No place by that name was found.")
            return 1
        for number, (label, *_ignored) in enumerate(places, 1):
            print(f"{number}. {label}")
        choice = input("Which one? [1] ").strip() or "1"
        label, latitude, longitude = places[int(choice) - 1]
        weather.choose(label, latitude, longitude, args.region)
        print(f"Kept {label} ({latitude}, {longitude}), {args.region}.")
    data = weather.refresh(force=True)
    if "latitude" not in data:
        print("No city yet: .venv/bin/python -m gesture_control.weather city NAME")
        return 1
    print(weather.words() or data.get("error") or "No forecast for today yet.")
    if "normals" not in data:
        print("Normals for the date are not in yet: only the 45/47 °C rule applies.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
