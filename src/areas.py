from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
AREAS_PATH = ROOT / "data" / "areas.json"

RING_LABELS = {
    0: "New Mexico",
    1: "Nearby",
    2: "Longer trip",
    3: "Destinations",
}

CLIMBING_TYPES = ["sport", "trad", "boulder", "alpine", "ice"]
DEFAULT_HOME = "Albuquerque, NM"
ALBUQUERQUE = (35.0844, -106.6504)
# City names go to Open-Meteo. US ZIPs go to Zippopotam. Street addresses go to
# Nominatim, which is the one of the three that actually resolves a street.
_NOMINATIM_UA = "ClimbingWeatherCalendar/1.0 (personal climbing weather planner)"
_ZIP_RE = re.compile(r"^(?:zip(?:code)?\s*[:#-]?\s*)?(\d{5})(?:-\d{4})?$", re.IGNORECASE)
_ADDRESS_RE = re.compile(
    r"^\d+\s+\S+|\b(?:st|street|ave|avenue|rd|road|blvd|boulevard|dr|drive|ln|lane|hwy|highway)\b",
    re.IGNORECASE,
)
_PLACE_CACHE: dict[str, "Place"] = {}


@dataclass
class Area:
    id: str
    name: str
    ring: int
    region: str
    state: str
    lat: float
    lon: float
    elevation_m: int
    types: list[str]
    peak_months: list[int]
    style_offset_f: float
    rain_sensitive: bool
    distance_mi: float | None = None

    @property
    def ring_label(self) -> str:
        return RING_LABELS.get(self.ring, "Other")

    @property
    def peak_month_label(self) -> str:
        names = [
            "Jan", "Feb", "Mar", "Apr", "May", "Jun",
            "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
        ]
        return ", ".join(names[m - 1] for m in self.peak_months)


def load_areas(path: Path = AREAS_PATH) -> list[Area]:
    raw = json.loads(path.read_text())
    return [Area(**row) for row in raw]


def haversine_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 3958.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


@dataclass(frozen=True)
class Place:
    status: str  # found | missing | offline
    lat: float | None = None
    lon: float | None = None
    label: str = ""


def _found(lat: float, lon: float, label: str) -> Place:
    return Place("found", lat, lon, label)


def _looks_like_address(query: str) -> bool:
    return _ZIP_RE.match(query) is None and _ADDRESS_RE.search(query) is not None


def _geocode_zip(zip_code: str) -> tuple[float, float, str] | None:
    resp = requests.get(f"https://api.zippopotam.us/us/{zip_code}", timeout=12)
    if resp.status_code == 404:
        return None
    resp.raise_for_status()
    payload = resp.json()
    places = payload.get("places") or []
    if not places:
        return None
    place = places[0]
    city = place.get("place name") or zip_code
    state = place.get("state abbreviation") or ""
    label = f"{city}, {state} {zip_code}".strip()
    return float(place["latitude"]), float(place["longitude"]), label


def _nominatim_label(hit: dict) -> str:
    address = hit.get("address") or {}
    house = address.get("house_number")
    road = address.get("road")
    city = (
        address.get("city")
        or address.get("town")
        or address.get("village")
        or address.get("hamlet")
        or address.get("municipality")
    )
    state = address.get("state")
    postcode = address.get("postcode")
    parts: list[str] = []
    if house and road:
        parts.append(f"{house} {road}")
    elif road:
        parts.append(road)
    if city:
        parts.append(city)
    tail = " ".join(part for part in (state, postcode) if part)
    if tail:
        parts.append(tail)
    if parts:
        return ", ".join(parts)
    display = hit.get("display_name") or ""
    return ", ".join(display.split(", ")[:3]) or display


def _geocode_nominatim(query: str) -> tuple[float, float, str] | None:
    resp = requests.get(
        "https://nominatim.openstreetmap.org/search",
        params={
            "q": query,
            "format": "jsonv2",
            "limit": 1,
            "addressdetails": 1,
            "countrycodes": "us",
        },
        headers={"User-Agent": _NOMINATIM_UA, "Accept-Language": "en"},
        timeout=15,
    )
    resp.raise_for_status()
    results = resp.json()
    if not results:
        return None
    hit = results[0]
    return float(hit["lat"]), float(hit["lon"]), _nominatim_label(hit)


def _geocode_open_meteo(query: str) -> tuple[float, float, str] | None:
    resp = requests.get(
        "https://geocoding-api.open-meteo.com/v1/search",
        params={"name": query, "count": 1, "language": "en", "format": "json"},
        timeout=15,
    )
    resp.raise_for_status()
    results = resp.json().get("results") or []
    if not results:
        return None
    hit = results[0]
    parts = [hit.get("name"), hit.get("admin1")]
    if hit.get("country") and hit.get("country_code") != "US":
        parts.append(hit.get("country"))
    label = ", ".join(part for part in parts if part)
    return float(hit["latitude"]), float(hit["longitude"]), label


def _call_geocoder(fn) -> tuple[tuple[float, float, str] | None, str]:
    """Return (hit, 'ok') or (None, 'error'). A hit of None with 'ok' means the service answered and found nothing."""
    try:
        return fn(), "ok"
    except requests.RequestException:
        return None, "error"


def _lookup_place(query: str) -> Place:
    """Try the provider that fits the query, then the others. Offline only if none answered."""
    zip_match = _ZIP_RE.match(query)
    address = _looks_like_address(query)
    saw_response = False
    saw_error = False

    def run(fn) -> tuple[float, float, str] | None:
        nonlocal saw_response, saw_error
        found, status = _call_geocoder(fn)
        if status == "error":
            saw_error = True
            return None
        saw_response = True
        return found

    if zip_match:
        found = run(lambda: _geocode_zip(zip_match.group(1)))
        if found:
            return _found(*found)

    if address:
        found = run(lambda: _geocode_nominatim(query))
        if found:
            return _found(*found)
        # A street search that answered "nothing" should not fall through to a
        # city guess and pin the calendar on the wrong town.
        if saw_response:
            return Place("missing")

    found = run(lambda: _geocode_open_meteo(query))
    if found:
        return _found(*found)

    if not address:
        found = run(lambda: _geocode_nominatim(query))
        if found:
            return _found(*found)

    if saw_error and not saw_response:
        return Place("offline")
    return Place("missing")


def resolve_place(query: str) -> Place:
    """Find a city, street address, or US ZIP. Does not fall back to Albuquerque."""
    query = " ".join(query.strip().split())
    if not query:
        return Place("missing")
    key = query.casefold()
    cached = _PLACE_CACHE.get(key)
    if cached is not None:
        return cached
    if key in {"albuquerque", "albuquerque, nm", "abq"}:
        place = _found(*ALBUQUERQUE, "Albuquerque, New Mexico")
        _PLACE_CACHE[key] = place
        return place
    place = _lookup_place(query)
    if place.status != "offline":
        _PLACE_CACHE[key] = place
    return place


@lru_cache(maxsize=64)
def geocode_home(query: str) -> tuple[float, float, str]:
    query = query.strip() or DEFAULT_HOME
    place = resolve_place(query)
    if place.status == "found" and place.lat is not None and place.lon is not None:
        return place.lat, place.lon, place.label
    if place.status == "offline":
        return (*ALBUQUERQUE, "Albuquerque, New Mexico (offline)")
    return (*ALBUQUERQUE, "Albuquerque, New Mexico (fallback)")


def attach_distances(areas: list[Area], home_lat: float, home_lon: float) -> list[Area]:
    out = []
    for area in areas:
        out.append(
            Area(
                **{
                    **area.__dict__,
                    "distance_mi": round(
                        haversine_miles(home_lat, home_lon, area.lat, area.lon), 1
                    ),
                }
            )
        )
    return out


def filter_areas(
    areas: list[Area],
    *,
    types: list[str] | None = None,
    max_distance_mi: float | None = None,
    search: str = "",
) -> list[Area]:
    selected = {t.lower() for t in (types or [])}
    needle = search.strip().lower()
    filtered = []
    for area in areas:
        if selected and not selected.intersection(t.lower() for t in area.types):
            continue
        if max_distance_mi is not None and area.distance_mi is not None:
            if area.distance_mi > max_distance_mi:
                continue
        if needle:
            blob = f"{area.name} {area.region} {area.state}".lower()
            if needle not in blob:
                continue
        filtered.append(area)
    return filtered
