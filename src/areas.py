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
USER_CONFIG_PATH = ROOT / "data" / "user_config.json"

RING_LABELS = {
    0: "New Mexico",
    1: "Nearby",
    2: "Longer trip",
    3: "Destinations",
}

CLIMBING_TYPES = ["sport", "trad", "boulder", "alpine", "ice"]
MONTH_NAMES = [
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
]
DEFAULT_HOME = "Albuquerque, NM"
ALBUQUERQUE = (35.0844, -106.6504)
CATALOG_MERGED = "merged"
CATALOG_MINE = "mine"

# Shift from the usual in-season daytime high. Friction wants it cooler.
# Alpine days run warmer than the high-country median. Ice wants cold.
STYLE_OFFSET_F = {
    "ice": -6.0,
    "alpine": 3.0,
    "boulder": -4.0,
}


@dataclass
class Area:
    id: str
    name: str
    ring: int
    region: str
    state: str
    lat: float
    lon: float
    elevation_m: int | None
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
        return ", ".join(MONTH_NAMES[m - 1] for m in self.peak_months)


@dataclass(frozen=True)
class PlaceHit:
    name: str
    label: str
    lat: float
    lon: float
    elevation_m: int | None
    region: str
    state: str


def slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug or "area"


def unique_id(name: str, taken: set[str]) -> str:
    base = slugify(name)
    if base not in taken:
        return base
    number = 2
    while f"{base}-{number}" in taken:
        number += 1
    return f"{base}-{number}"


def style_offset_for_types(types: list[str]) -> float:
    selected = {t.lower() for t in types}
    for name in ("ice", "alpine", "boulder"):
        if name in selected:
            return STYLE_OFFSET_F[name]
    return 0.0


def _elevation(value: object) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(round(float(value)))
    except (TypeError, ValueError) as exc:
        raise ValueError("elevation_m must be a number.") from exc


def _as_bool(value: object) -> bool:
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "y"}
    return bool(value)


def _default_config() -> dict:
    return {
        "home": DEFAULT_HOME,
        "catalog": CATALOG_MERGED,
        "hidden_ids": [],
        "areas": [],
    }


def read_user_config(path: Path = USER_CONFIG_PATH) -> tuple[dict, list[str]]:
    """Load the local config. A missing file uses the built-in defaults.

    Invalid JSON is not rewritten. `_invalid` is set so saves refuse until the
    file is fixed.
    """
    cfg = _default_config()
    if not path.exists():
        return cfg, []
    try:
        raw = json.loads(path.read_text())
    except json.JSONDecodeError as exc:
        cfg["_invalid"] = True
        cfg["_invalid_message"] = f"Could not read {path.name}: {exc}"
        return cfg, [cfg["_invalid_message"]]
    if not isinstance(raw, dict):
        cfg["_invalid"] = True
        cfg["_invalid_message"] = f"{path.name} must be a JSON object."
        return cfg, [cfg["_invalid_message"]]
    cfg.update(raw)
    warnings: list[str] = []
    if cfg.get("catalog") not in {CATALOG_MERGED, CATALOG_MINE}:
        warnings.append(
            f"{path.name} catalog must be {CATALOG_MERGED!r} or {CATALOG_MINE!r}. Using the built-in list plus yours."
        )
        cfg["catalog"] = CATALOG_MERGED
    if not isinstance(cfg.get("hidden_ids"), list):
        warnings.append(f"{path.name} hidden_ids must be a list.")
        cfg["hidden_ids"] = []
    if not isinstance(cfg.get("areas"), list):
        warnings.append(f"{path.name} areas must be a list.")
        cfg["areas"] = []
    home = str(cfg.get("home") or "").strip()
    cfg["home"] = home or DEFAULT_HOME
    return cfg, warnings


def save_user_config(cfg: dict, path: Path = USER_CONFIG_PATH) -> None:
    if cfg.get("_invalid"):
        raise ValueError(cfg.get("_invalid_message") or f"Fix {path.name} before saving.")
    ordered = {
        "home": str(cfg.get("home") or DEFAULT_HOME),
        "catalog": cfg.get("catalog") if cfg.get("catalog") in {CATALOG_MERGED, CATALOG_MINE} else CATALOG_MERGED,
        "hidden_ids": [str(item) for item in (cfg.get("hidden_ids") or [])],
        "areas": list(cfg.get("areas") or []),
    }
    for key, value in cfg.items():
        if key not in ordered and key not in {"_invalid", "_invalid_message"}:
            ordered[key] = value
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(ordered, indent=2, ensure_ascii=False) + "\n")
    tmp.replace(path)


def set_home(home: str, path: Path = USER_CONFIG_PATH) -> None:
    cfg, _warnings = read_user_config(path)
    if cfg.get("_invalid"):
        return
    home = home.strip() or DEFAULT_HOME
    if cfg.get("home") == home and path.exists():
        return
    if not path.exists() and home == DEFAULT_HOME:
        return
    cfg["home"] = home
    save_user_config(cfg, path)


def _clean_area_row(row: dict) -> dict:
    cleaned = dict(row)
    if cleaned.get("elevation_m") is None:
        cleaned.pop("elevation_m", None)
    return cleaned


def upsert_user_area(cfg: dict, area: dict, *, replace_index: int | None = None) -> dict:
    areas: list[dict] = []
    replaced = False
    for index, row in enumerate(cfg.get("areas") or []):
        if replace_index is not None and index == replace_index:
            merged = _clean_area_row({**row, **area})
            areas.append(merged)
            replaced = True
        elif area.get("id") and row.get("id") == area.get("id"):
            continue
        else:
            areas.append(row)
    if not replaced:
        areas.append(_clean_area_row(area))
    cfg["areas"] = areas
    return cfg


def remove_user_area(cfg: dict, index: int) -> dict | None:
    areas = list(cfg.get("areas") or [])
    if not 0 <= index < len(areas):
        return None
    removed = areas.pop(index)
    cfg["areas"] = areas
    return removed


@lru_cache(maxsize=64)
def search_places(query: str, count: int = 5) -> tuple[PlaceHit, ...]:
    query = query.strip()
    if not query:
        return ()
    resp = requests.get(
        "https://geocoding-api.open-meteo.com/v1/search",
        params={"name": query, "count": count, "language": "en", "format": "json"},
        timeout=15,
    )
    resp.raise_for_status()
    hits: list[PlaceHit] = []
    for row in resp.json().get("results") or []:
        admin = row.get("admin1") or ""
        country = row.get("country") or ""
        name = row.get("name") or query
        region = ", ".join(part for part in (admin, country) if part)
        label = ", ".join(part for part in (name, admin, country) if part)
        elev = row.get("elevation")
        hits.append(
            PlaceHit(
                name=name,
                label=label,
                lat=float(row["latitude"]),
                lon=float(row["longitude"]),
                elevation_m=None if elev is None else int(round(float(elev))),
                region=region,
                state=row.get("country_code") or "",
            )
        )
    return tuple(hits)


def area_from_dict(row: dict, *, taken_ids: set[str] | None = None) -> Area:
    if not isinstance(row, dict):
        raise ValueError("Each area must be a JSON object.")
    name = str(row.get("name") or "").strip()
    lat = row.get("lat")
    lon = row.get("lon")
    if lat is None or lon is None:
        place = str(row.get("place") or name).strip()
        if not place:
            raise ValueError("An area needs a name and either lat/lon or place.")
        hits = search_places(place, count=1)
        if not hits:
            raise ValueError(f"Could not locate {place}.")
        hit = hits[0]
        lat = hit.lat
        lon = hit.lon
        name = name or hit.name
        region = str(row.get("region") or hit.region)
        state = str(row.get("state") or hit.state)
        elevation = row["elevation_m"] if "elevation_m" in row else hit.elevation_m
    else:
        if not name:
            raise ValueError("An area is missing a name.")
        lat = float(lat)
        lon = float(lon)
        region = str(row.get("region") or "")
        state = str(row.get("state") or "")
        elevation = row.get("elevation_m")
    if not (-90 <= float(lat) <= 90 and -180 <= float(lon) <= 180):
        raise ValueError(f"{name} has a latitude or longitude out of range.")
    types = [str(item).strip() for item in (row.get("types") or []) if str(item).strip()]
    if not types:
        types = ["sport"]
    months: list[int] = []
    for month in row.get("peak_months") or []:
        number = int(month)
        if 1 <= number <= 12 and number not in months:
            months.append(number)
    if not months:
        months = list(range(1, 13))
    if row.get("style_offset_f") is None:
        offset = style_offset_for_types(types)
    else:
        offset = float(row["style_offset_f"])
    area_id = str(row.get("id") or "").strip()
    if not area_id:
        area_id = unique_id(name, taken_ids or set())
    return Area(
        id=area_id,
        name=name,
        ring=int(row.get("ring") or 0),
        region=region,
        state=state,
        lat=float(lat),
        lon=float(lon),
        elevation_m=_elevation(elevation),
        types=types,
        peak_months=months,
        style_offset_f=offset,
        rain_sensitive=_as_bool(row.get("rain_sensitive", False)),
    )


def load_builtin_areas(path: Path = AREAS_PATH) -> list[Area]:
    raw = json.loads(path.read_text())
    return [area_from_dict(row) for row in raw]


def load_catalog(
    path: Path = AREAS_PATH,
    user_path: Path = USER_CONFIG_PATH,
) -> tuple[list[Area], list[str]]:
    """Built-in areas plus the user's config.

    `catalog` of `mine` ignores the built-in list. A user area with the same
    id replaces that built-in area. `hidden_ids` drops built-in areas.
    """
    cfg, warnings = read_user_config(user_path)
    if cfg.get("_invalid"):
        return load_builtin_areas(path), warnings
    builtin = [] if cfg.get("catalog") == CATALOG_MINE else load_builtin_areas(path)
    hidden = {str(item) for item in cfg.get("hidden_ids") or []}
    by_id: dict[str, Area] = {}
    order: list[str] = []
    for area in builtin:
        if area.id in hidden:
            continue
        by_id[area.id] = area
        order.append(area.id)
    taken = set(by_id)
    for row in cfg.get("areas") or []:
        if not isinstance(row, dict):
            warnings.append("Skipped an area that is not a JSON object.")
            continue
        try:
            area = area_from_dict(row, taken_ids=taken)
        except (ValueError, requests.RequestException, TypeError) as exc:
            label = row.get("name") or row.get("place") or "an area"
            warnings.append(f"Skipped {label}: {exc}")
            continue
        if area.id not in by_id:
            order.append(area.id)
        by_id[area.id] = area
        taken.add(area.id)
    return [by_id[area_id] for area_id in order], warnings


def load_areas(path: Path = AREAS_PATH, user_path: Path = USER_CONFIG_PATH) -> list[Area]:
    areas, _warnings = load_catalog(path, user_path)
    return areas


def catalog_stamp(
    areas_path: Path = AREAS_PATH,
    user_path: Path = USER_CONFIG_PATH,
) -> float:
    stamp = 0.0
    for path in (areas_path, user_path):
        if path.exists():
            stamp = max(stamp, path.stat().st_mtime)
    return stamp


# City names go to Open-Meteo. US ZIPs go to Zippopotam. Street addresses go to
# Nominatim, which is the one of the three that actually resolves a street.
_NOMINATIM_UA = "ClimbingWeatherCalendar/1.0 (personal climbing weather planner)"
_ZIP_RE = re.compile(r"^(?:zip(?:code)?\s*[:#-]?\s*)?(\d{5})(?:-\d{4})?$", re.IGNORECASE)
_ADDRESS_RE = re.compile(
    r"^\d+\s+\S+|\b(?:st|street|ave|avenue|rd|road|blvd|boulevard|dr|drive|ln|lane|hwy|highway)\b",
    re.IGNORECASE,
)
_PLACE_CACHE: dict[str, "Place"] = {}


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


def haversine_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 3958.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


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
