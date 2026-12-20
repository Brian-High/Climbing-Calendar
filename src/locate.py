"""Guess a nearby city from a visitor IP. Never used as a saved home."""

from __future__ import annotations

import ipaddress
from functools import lru_cache

import requests

_TIMEOUT_SECONDS = 2.5


def _public_ip(ip: str | None) -> str | None:
    if ip is None:
        return None
    text = str(ip).strip()
    if not text:
        return None
    try:
        addr = ipaddress.ip_address(text)
    except ValueError:
        return None
    if (
        addr.is_private
        or addr.is_loopback
        or addr.is_reserved
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_unspecified
    ):
        return None
    return str(addr)


def city_from_payload(payload: object) -> dict | None:
    """Read an ipwho.is JSON body. Returns None when it has no usable city."""
    if not isinstance(payload, dict) or payload.get("success") is False:
        return None
    city = str(payload.get("city") or "").strip()
    region = str(payload.get("region") or payload.get("regionName") or "").strip()
    lat = payload.get("latitude", payload.get("lat"))
    lon = payload.get("longitude", payload.get("lon"))
    if not city or lat is None or lon is None:
        return None
    try:
        lat_f = float(lat)
        lon_f = float(lon)
    except (TypeError, ValueError):
        return None
    if not (-90 <= lat_f <= 90 and -180 <= lon_f <= 180):
        return None
    label = ", ".join(part for part in (city, region) if part)
    return {
        "kind": "near",
        "label": label,
        "detail": "Near you",
        "area_id": "",
        "lat": lat_f,
        "lon": lon_f,
        "query": label,
    }


@lru_cache(maxsize=32)
def _fetch_ip_city(ip: str) -> dict | None:
    try:
        resp = requests.get(f"https://ipwho.is/{ip}", timeout=_TIMEOUT_SECONDS)
        resp.raise_for_status()
        payload = resp.json()
    except (requests.RequestException, ValueError):
        return None
    return city_from_payload(payload)


def city_from_ip(ip: str | None) -> dict | None:
    """Return a nearby city for a public IP.

    Loopback, private, and missing addresses return None without a request.
    A failed lookup also returns None.
    """
    public = _public_ip(ip)
    if public is None:
        return None
    return _fetch_ip_city(public)
