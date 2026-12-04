"""Closest hospitals and pharmacies around the Mac's position.

The list is ranked by straight-line distance. Each line links to driving directions
from that position. A missing position stays missing. Nothing here uses "near me",
because that phrase would search around the person who opens the link.
"""

import json
import math
import subprocess
import threading
import urllib.request
from pathlib import Path

OVERPASS_URLS = (
    "https://overpass.openstreetmap.fr/api/interpreter",
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
)
PHOTON_URL = "https://photon.komoot.io/api/"
SEARCH_RADIUS_M = 5000
LIST_LIMIT = 5


def haversine_m(lat1, lng1, lat2, lng2):
    """Straight-line distance in metres."""
    radius = 6_371_000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * radius * math.asin(min(1.0, math.sqrt(a)))


def rank_places(lat, lng, elements):
    """Hospitals and pharmacies from an Overpass result, closest first."""
    ranked = []
    for element in elements:
        point = _point(element)
        if point is None:
            continue
        tags = element.get("tags") or {}
        kind = _kind(tags)
        if kind is None:
            continue
        name = (tags.get("name") or "").strip() or ("Pharmacy" if kind == "pharmacy" else "Hospital")
        plat, plng = point
        ranked.append({
            "kind": kind,
            "name": name,
            "phone": (tags.get("phone") or tags.get("contact:phone") or "").strip(),
            "lat": plat,
            "lng": plng,
            "meters": haversine_m(lat, lng, plat, plng),
        })
        ranked.sort(key=lambda place: place["meters"])
    return [place for place in ranked if place["meters"] <= SEARCH_RADIUS_M]


def format_places(lat, lng, ranked, *, limit=LIST_LIMIT):
    """The block appended to the emergency message."""
    lines = [f"Position: {lat:.5f}, {lng:.5f}"]
    for kind, title in (("hospital", "Hospitals, closest first"), ("pharmacy", "Pharmacies, closest first")):
        rows = [place for place in ranked if place["kind"] == kind][:limit]
        lines.append(title + ":")
        if not rows:
            lines.append("None found within 5 km.")
            continue
        for index, place in enumerate(rows, 1):
            link = ("https://www.google.com/maps/dir/?api=1"
                    f"&origin={lat:.5f},{lng:.5f}"
                    f"&destination={place['lat']:.5f},{place['lng']:.5f}&travelmode=driving")
            lines.append(f"{index}. {place['name']} — {place['meters'] / 1000:.1f} km — {link}")
    return "\n".join(lines)


def location_pin(lat, lng):
    """A Google Maps pin on his coordinates, so the link does not search around the recipient."""
    return f"https://www.google.com/maps?q={lat:.5f},{lng:.5f}&z=17"


def nearest_hospital(ranked):
    """The closest named hospital, or None. A phone is included only when that place listed one."""
    for place in ranked:
        if place["kind"] != "hospital":
            continue
        name = (place.get("name") or "").strip()
        if not name or name == "Hospital":
            continue
        return {"name": name, "phone": _first_phone(place.get("phone")), "meters": place["meters"]}
    return None


def _first_phone(value):
    text = str(value or "").strip()
    for separator in (";", ","):
        text = text.split(separator)[0].strip()
    return text


def distance_text(meters):
    if meters < 1000:
        return f"{meters:.0f} m"
    return f"{meters / 1000:.1f} km"


def hospital_map(lat, lng):
    """Hospitals on Google Maps, centered on his coordinates."""
    return f"https://www.google.com/maps/search/hospital/@{lat:.5f},{lng:.5f},15z"


def map_links(lat, lng):
    """Google searches centered on his position, not on whoever opens the link."""
    return (
        f"Hospitals map: https://www.google.com/maps/search/hospital/@{lat:.5f},{lng:.5f},15z\n"
        f"Pharmacies map: https://www.google.com/maps/search/pharmacy/@{lat:.5f},{lng:.5f},15z"
    )


def overpass_elements(lat, lng, radius=SEARCH_RADIUS_M, timeout=8):
    """Hospitals and pharmacies. Tries the next map server when one fails."""
    query = f"""
[out:json][timeout:{timeout}];
(
  nwr["amenity"="hospital"](around:{radius},{lat},{lng});
  nwr["healthcare"="hospital"](around:{radius},{lat},{lng});
  nwr["amenity"="pharmacy"](around:{radius},{lat},{lng});
  nwr["shop"="chemist"](around:{radius},{lat},{lng});
);
out center tags;
"""
    errors = []
    for url in OVERPASS_URLS:
        request = urllib.request.Request(
            url, data=query.encode("utf-8"),
            headers={"User-Agent": "GestureLayer-emergency-lab"},
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout + 2) as response:
                payload = json.loads(response.read().decode("utf-8"))
            return payload.get("elements") or []
        except (OSError, json.JSONDecodeError, TimeoutError) as error:
            errors.append(error)
    raise errors[-1]


def photon_elements(lat, lng, limit=8):
    """A backup name list, kept only when the place is actually near the position."""
    elements = []
    for kind in ("hospital", "pharmacy"):
        url = f"{PHOTON_URL}?q={kind}&lat={lat}&lon={lng}&limit={limit}&lang=en"
        request = urllib.request.Request(url, headers={"User-Agent": "GestureLayer-emergency-lab"})
        with urllib.request.urlopen(request, timeout=8) as response:
            payload = json.loads(response.read().decode("utf-8"))
        for feature in payload.get("features") or []:
            coordinates = (feature.get("geometry") or {}).get("coordinates") or []
            if len(coordinates) < 2:
                continue
            props = feature.get("properties") or {}
            elements.append({
                "lat": coordinates[1], "lon": coordinates[0],
                "tags": {"name": props.get("name") or "", "amenity": kind},
            })
    return elements


def _location_helper():
    """Build GestureLayer Location the first time. Its bundle is what macOS can authorize."""
    root = Path(__file__).resolve().parent
    app = root / "LocationHelper.app"
    binary = app / "Contents" / "MacOS" / "LocationHelper"
    source = root / "location_helper.swift"
    if binary.is_file() and source.is_file() and binary.stat().st_mtime >= source.stat().st_mtime:
        return binary
    if not source.is_file():
        return None
    macos = binary.parent
    macos.mkdir(parents=True, exist_ok=True)
    plist = app / "Contents" / "Info.plist"
    plist.write_text("""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleExecutable</key><string>LocationHelper</string>
  <key>CFBundleIdentifier</key><string>co.gesturelayer.locationhelper</string>
  <key>CFBundleName</key><string>GestureLayer Location</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>1.0</string>
  <key>LSMinimumSystemVersion</key><string>14.0</string>
  <key>LSUIElement</key><false/>
  <key>NSLocationUsageDescription</key>
  <string>GestureLayer reads this Mac's position to list the closest hospitals and pharmacies.</string>
  <key>NSLocationAlwaysAndWhenInUseUsageDescription</key>
  <string>GestureLayer reads this Mac's position to list the closest hospitals and pharmacies.</string>
</dict></plist>
""", encoding="utf-8")
    built = subprocess.run(
        ["swiftc", "-O", "-framework", "CoreLocation", "-o", str(binary), str(source)],
        capture_output=True, text=True,
    )
    return binary if built.returncode == 0 and binary.is_file() else None


def mac_location(timeout=30.0):
    """(latitude, longitude) from this Mac, or None when Location Services has no fix.

    Python itself cannot ask for location. A small helper app, GestureLayer Location, asks once.
    """
    binary = _location_helper()
    if binary is None:
        return None
    try:
        result = subprocess.run([str(binary)], capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None
    parts = result.stdout.split()
    if result.returncode != 0 or len(parts) != 2:
        return None
    try:
        return float(parts[0]), float(parts[1])
    except ValueError:
        return None


class NearbyPlaces:
    """Looks up the pin and the nearest hospital beside the camera loop."""

    def __init__(self, locate=mac_location, fetch=overpass_elements):
        self._locate = locate
        self._fetch = fetch
        self._facts = None
        self._thread = None
        self._lock = threading.Lock()

    def start(self):
        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self._run, name="nearest-places", daemon=True)
        self._thread.start()

    def facts_now(self):
        """Whatever is known now: position, pin, nearest named hospital, a hospital map. Never
        waits. An alert must not be delayed by a map lookup (scope §24): the position is ready
        as soon as the Mac knows it, and the hospital follows when its lookup finishes."""
        with self._lock:
            return dict(self._facts or {"position": "", "pin": "", "hospital": None, "hospital_map": ""})

    def _run(self):
        facts = {"position": "", "pin": "", "hospital": None, "hospital_map": ""}
        fix = None
        try:
            fix = self._locate()
        except Exception:
            fix = None
        if fix is not None:
            facts["position"] = f"{fix[0]:.5f}, {fix[1]:.5f}"
            facts["pin"] = location_pin(*fix)
            facts["hospital_map"] = hospital_map(*fix)
            with self._lock:
                self._facts = dict(facts)
            ranked = []
            try:
                ranked = rank_places(*fix, self._fetch(*fix))
            except Exception:
                try:
                    ranked = rank_places(*fix, photon_elements(*fix))
                except Exception:
                    ranked = []
            facts["hospital"] = nearest_hospital(ranked)
        with self._lock:
            self._facts = facts


def _point(element):
    if "lat" in element and "lon" in element:
        return float(element["lat"]), float(element["lon"])
    center = element.get("center") or {}
    if "lat" in center and "lon" in center:
        return float(center["lat"]), float(center["lon"])
    return None


def _kind(tags):
    if tags.get("amenity") == "hospital":
        return "hospital"
    if tags.get("amenity") == "pharmacy" or tags.get("shop") == "chemist":
        return "pharmacy"
    return None
