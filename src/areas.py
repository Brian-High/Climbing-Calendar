from __future__ import annotations

import json
import math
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


@lru_cache(maxsize=64)
def geocode_home(query: str) -> tuple[float, float, str]:
    query = query.strip() or DEFAULT_HOME
    if query.lower() in {"albuquerque", "albuquerque, nm", "abq"}:
        return (*ALBUQUERQUE, "Albuquerque, New Mexico")
    try:
        resp = requests.get(
            "https://geocoding-api.open-meteo.com/v1/search",
            params={"name": query, "count": 1, "language": "en", "format": "json"},
            timeout=15,
        )
        resp.raise_for_status()
        results = resp.json().get("results") or []
        if not results:
            return (*ALBUQUERQUE, "Albuquerque, New Mexico (fallback)")
        hit = results[0]
        label = ", ".join(
            part for part in (hit.get("name"), hit.get("admin1"), hit.get("country")) if part
        )
        return float(hit["latitude"]), float(hit["longitude"]), label
    except requests.RequestException:
        return (*ALBUQUERQUE, "Albuquerque, New Mexico (offline)")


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
