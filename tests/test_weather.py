"""Weather: what is sent, IMD's heatwave rule, and never a made-up temperature."""

import io
import json
import tempfile
import unittest
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path

from gesture_control.weather import (
    HEATWAVE, SEVERE, Weather, find_city, heat_level, normals_from)

IST = timezone(timedelta(hours=5, minutes=30))
NOW = datetime(2026, 5, 20, 7, 0, tzinfo=IST)


class Opener:
    """Answers like Open-Meteo and keeps every URL it was asked for."""

    def __init__(self, highs=(44.0, 45.5, 41.0), fail=False):
        self.urls, self.highs, self.fail = [], highs, fail

    def __call__(self, url, timeout):
        self.urls.append(url)
        if self.fail:
            raise OSError("offline")
        if "geocoding" in url:
            body = {"results": [{"name": "Hyderabad", "admin1": "Telangana", "country": "India",
                                 "latitude": 17.38405, "longitude": 78.45636}]}
        elif "archive" in url:
            body = {"daily": {"time": ["2020-05-19", "2020-05-20", "2020-05-21"],
                              "temperature_2m_max": [38.0, 39.0, 40.0]}}
        else:
            days = [(NOW.date() + timedelta(days=n)).isoformat() for n in range(3)]
            body = {"daily": {"time": days, "temperature_2m_max": list(self.highs),
                              "apparent_temperature_max": [high + 3 for high in self.highs]}}
        return io.BytesIO(json.dumps(body).encode())


def weather(folder, opener, now=NOW):
    item = Weather(Path(folder) / "weather.json", opener=opener, now=lambda: now)
    item.choose("Hyderabad, Telangana, India", 17.38405, 78.45636)
    return item


class Rule(unittest.TestCase):
    def test_imd_definition(self):
        self.assertIsNone(heat_level(44.0, 41.0))  # 3 °C above normal: not yet
        self.assertEqual(heat_level(44.0, 39.0), HEATWAVE)  # 5 °C above normal, over 40 °C
        self.assertEqual(heat_level(44.0, 37.0), SEVERE)  # 7 °C above normal
        self.assertIsNone(heat_level(39.0, 30.0))  # under 40 °C on the plains
        self.assertEqual(heat_level(39.0, 30.0, "coastal"), SEVERE)  # coastal threshold is 37 °C
        self.assertEqual(heat_level(45.0, None), HEATWAVE)  # absolute, normal unknown
        self.assertEqual(heat_level(47.0, None), SEVERE)
        self.assertIsNone(heat_level(44.9, None))
        self.assertIsNone(heat_level(None, 39.0))  # missing is missing

    def test_each_day_normal_is_the_mean_around_it(self):
        normals = normals_from({"time": ["2020-05-19", "2020-05-20", "2020-05-21"],
                                "temperature_2m_max": [38.0, 39.0, None]})
        self.assertEqual(normals["05-20"], 38.5)


class Fetching(unittest.TestCase):
    def test_only_rounded_coordinates_are_sent(self):
        opener = Opener()
        with tempfile.TemporaryDirectory() as folder:
            weather(folder, opener).refresh()
        for url in opener.urls:
            query = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
            self.assertEqual((query["latitude"], query["longitude"]), (["17.4"], ["78.5"]), url)

    def test_city_search_rounds_too(self):
        self.assertEqual(find_city("Hyderabad", opener=Opener()), [("Hyderabad, Telangana, India", 17.4, 78.5)])

    def test_a_heat_day_is_told_once(self):
        with tempfile.TemporaryDirectory() as folder:
            item = weather(folder, Opener(highs=(45.5, 44.0, 41.0)))
            item.refresh()
            self.assertIn("heatwave conditions are forecast", item.words())
            said = item.warning()
            self.assertIn("a high of 46 degrees", said)
            self.assertIsNone(item.warning())

    def test_an_ordinary_day_gives_words_and_no_warning(self):
        with tempfile.TemporaryDirectory() as folder:
            item = weather(folder, Opener(highs=(36.0, 37.0, 38.0)))
            item.refresh()
            self.assertEqual(item.words(), "Forecast for Hyderabad, Telangana, India today (Open-Meteo): high 36 °C, "
                                           "feels like 39 °C, normal for the date about 39 °C.")
            self.assertIsNone(item.warning())

    def test_offline_keeps_nothing_made_up(self):
        with tempfile.TemporaryDirectory() as folder:
            item = weather(folder, Opener(fail=True))
            data = item.refresh()
            self.assertIn("could not be fetched", data["error"])
            self.assertIsNone(item.words())
            self.assertIsNone(item.warning())

    def test_an_old_forecast_is_not_given_as_today(self):
        with tempfile.TemporaryDirectory() as folder:
            weather(folder, Opener(highs=(46.0, 46.0, 46.0))).refresh()
            later = Weather(Path(folder) / "weather.json", opener=Opener(fail=True),
                            now=lambda: NOW + timedelta(hours=20))
            self.assertIsNone(later.words())

    def test_a_fresh_forecast_is_not_fetched_again(self):
        opener = Opener()
        with tempfile.TemporaryDirectory() as folder:
            item = weather(folder, opener)
            item.refresh()
            count = len(opener.urls)
            item.refresh()
            self.assertEqual(len(opener.urls), count)

    def test_no_city_no_request(self):
        opener = Opener()
        with tempfile.TemporaryDirectory() as folder:
            Weather(Path(folder) / "weather.json", opener=opener, now=lambda: NOW).refresh()
        self.assertEqual(opener.urls, [])


if __name__ == "__main__":
    unittest.main()
