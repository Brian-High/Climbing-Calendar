"""Rank crag, city, and ZIP suggestions for the address field.

The list builder is pure. Place and ZIP lookups are injected so tests never
touch the network. `lookup_hits` is the only function that geocodes.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

import requests

from src.areas import PlaceHit, resolve_place, search_places
from src.lookup import FEATURED_AREAS, _normalize, ranked_areas

SUGGESTION_LIMIT = 8
_ZIP_RE = re.compile(r"^(\d{5})(?:-\d{4})?$")
_KINDS = {"crag", "place", "zip", "near"}


@dataclass(frozen=True)
class Suggestion:
    kind: str
    label: str
    detail: str
    lat: float | None
    lon: float | None
    query: str
    area_id: str = ""

    def as_dict(self) -> dict:
        return {
            "kind": self.kind,
            "label": self.label,
            "detail": self.detail,
            "area_id": self.area_id,
            "lat": self.lat,
            "lon": self.lon,
            "query": self.query,
        }


def place_kind_for_query(query: str) -> str:
    if _ZIP_RE.match(query.strip()):
        return "zip"
    return "place"


def city_label(hit: PlaceHit) -> str:
    if (hit.state or "").upper() == "US":
        admin = (hit.region or "").split(",")[0].strip()
        return ", ".join(part for part in (hit.name, admin) if part) or hit.label
    return hit.label


def _coords(lat: object, lon: object) -> tuple[float, float] | None:
    if lat is None or lon is None or lat == "" or lon == "":
        return None
    try:
        lat_f = float(lat)
        lon_f = float(lon)
    except (TypeError, ValueError):
        return None
    if not (-90 <= lat_f <= 90 and -180 <= lon_f <= 180):
        return None
    return lat_f, lon_f


def clean_saved(payload: object) -> dict | None:
    """Return a browser location payload, or None when it cannot reopen a place."""
    if not isinstance(payload, dict):
        return None
    kind = payload.get("kind")
    if kind not in _KINDS:
        return None
    label = str(payload.get("label") or "").strip()
    if not label:
        return None
    coords = _coords(payload.get("lat"), payload.get("lon"))
    if coords is None:
        return None
    area_id = str(payload.get("area_id") or "").strip()
    if kind == "crag" and not area_id:
        return None
    lat, lon = coords
    return {
        "kind": kind,
        "label": label,
        "detail": str(payload.get("detail") or ""),
        "area_id": area_id,
        "lat": lat,
        "lon": lon,
        "query": str(payload.get("query") or label).strip() or label,
    }


def _crag(area) -> Suggestion:
    region = (area.region or "").strip()
    detail = f"Crag · {region}" if region else "Crag"
    return Suggestion("crag", area.name, detail, area.lat, area.lon, area.name, area.id)


def _near_suggestion(near: dict | None) -> Suggestion | None:
    if not isinstance(near, dict):
        return None
    label = str(near.get("label") or "").strip()
    coords = _coords(near.get("lat"), near.get("lon"))
    if not label or coords is None:
        return None
    lat, lon = coords
    return Suggestion("near", label, "Near you", lat, lon, label)


def _matches_near(query_norm: str, label: str) -> bool:
    if not query_norm:
        return True
    label_norm = _normalize(label)
    city_norm = _normalize(label.split(",")[0])
    return label_norm.startswith(query_norm) or city_norm.startswith(query_norm)


def suggestions_for(
    query: str,
    areas: Sequence,
    *,
    near: dict | None = None,
    places: Sequence[PlaceHit] = (),
    zip_hit: tuple | None = None,
    limit: int = SUGGESTION_LIMIT,
) -> list[Suggestion]:
    """Order suggestions: near you, strong crags, cities and ZIPs, then weaker crags."""
    text = " ".join(str(query or "").split())
    query_norm = _normalize(text)
    by_id = {area.id: area for area in areas}
    items: list[Suggestion] = []
    seen: set[tuple[str, str]] = set()

    def add(item: Suggestion | None) -> bool:
        if item is None or len(items) >= limit:
            return False
        key = (item.kind, item.label.casefold())
        if key in seen:
            return True
        seen.add(key)
        items.append(item)
        return True

    near_item = _near_suggestion(near)
    if near_item is not None and _matches_near(query_norm, near_item.label):
        add(near_item)

    if not query_norm:
        for area_id, _label in FEATURED_AREAS:
            area = by_id.get(area_id)
            if area is None:
                continue
            if not add(_crag(area)):
                break
        return items

    ranked = ranked_areas(list(areas), text)
    strong = [area for area, score in ranked if score >= 75]
    weak = [area for area, score in ranked if score < 75]
    strong_names = {_normalize(area.name) for area in strong}
    for area in strong:
        if not add(_crag(area)):
            return items

    if zip_hit and len(zip_hit) >= 3:
        coords = _coords(zip_hit[0], zip_hit[1])
        label = str(zip_hit[2] or "").strip()
        if coords is not None and label:
            lat, lon = coords
            if not add(Suggestion("zip", label, "ZIP", lat, lon, label)):
                return items

    ordered_places = sorted(places, key=lambda hit: (hit.state or "").upper() != "US")
    for hit in ordered_places:
        if _normalize(hit.name) in strong_names:
            continue
        label = city_label(hit)
        if near_item is not None and label.casefold() == near_item.label.casefold():
            continue
        if not add(Suggestion("place", label, "City", hit.lat, hit.lon, label)):
            return items

    for area in weak:
        if not add(_crag(area)):
            break
    return items


def lookup_hits(query: str) -> tuple[tuple[PlaceHit, ...], tuple[float, float, str] | None]:
    """Geocode a typed city or a full US ZIP. Short and partial numeric queries stay local."""
    text = " ".join(query.strip().split())
    if _ZIP_RE.match(text):
        place = resolve_place(text)
        if place.status == "found" and place.lat is not None and place.lon is not None:
            return (), (place.lat, place.lon, place.label or text)
        return (), None
    if len(text) >= 3 and not text.isdigit():
        try:
            return search_places(text, count=5), None
        except (requests.RequestException, ValueError):
            return (), None
    return (), None
