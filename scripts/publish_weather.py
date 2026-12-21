"""Publish catalog weather for the static site.

The page blends and scores these series. This script only fetches them.
A failed fetch keeps the previous series for that area. An empty catalog
is never written over a good file.

GitHub Actions runs this on a schedule and, for a dry run, skips the push.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.areas import Area, load_builtin_areas
from src.weather import (
    CLIMATE_TTL_DAYS,
    ClimateProfile,
    climate_from_archive,
    fetch_archive_daily,
    fetch_forecast,
    fetch_seasonal,
    synthetic_climate,
    with_season_target,
)

def _parse_time(value: object) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _stamp(when: datetime) -> str:
    return when.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _has_climate(block: dict) -> bool:
    climate = block.get("climate")
    if not isinstance(climate, dict):
        return False
    highs = climate.get("doy_high")
    return isinstance(highs, list) and len(highs) >= 365 and isinstance(block.get("t_opt_f"), (int, float))


def climate_is_fresh(block: dict, now: datetime) -> bool:
    """True when the stored 15-year curve is present and not older than 30 days."""
    if not _has_climate(block):
        return False
    fetched = _parse_time(block["climate"].get("fetched_at"))
    if fetched is None:
        return False
    return now - fetched <= timedelta(days=CLIMATE_TTL_DAYS)


def _kept_series(block: dict, key: str) -> list:
    value = block.get(key)
    return value if isinstance(value, list) else []


def _climate_payload(profile: ClimateProfile, fetched_at: str) -> dict:
    return {
        "fetched_at": fetched_at,
        "doy_high": profile.doy_high,
        "doy_low": profile.doy_low,
        "doy_precip": profile.doy_precip,
        "source": profile.source,
    }


def assemble(areas: list[Area], previous: dict, *, now: datetime, forecast_for, seasonal_for, climate_for) -> dict:
    """Blend each area's new fetch with the previous file.

    `forecast_for` and `seasonal_for` return None when that fetch failed.
    `climate_for` returns None when the archive fetch failed.
    """
    prev_areas = previous.get("areas") if isinstance(previous, dict) else {}
    if not isinstance(prev_areas, dict):
        prev_areas = {}
    out: dict[str, dict] = {}
    for area in areas:
        prev = prev_areas.get(area.id)
        prev = prev if isinstance(prev, dict) else {}
        if climate_is_fresh(prev, now):
            t_opt = prev["t_opt_f"]
            sigma = prev["sigma_f"]
            climate = prev["climate"]
        else:
            profile = climate_for(area)
            if profile is None and _has_climate(prev):
                t_opt = prev["t_opt_f"]
                sigma = prev["sigma_f"]
                climate = prev["climate"]
            else:
                if profile is None:
                    profile = synthetic_climate(area)
                t_opt = profile.t_opt_f
                sigma = profile.sigma_f
                climate = _climate_payload(profile, _stamp(now))
        forecast = forecast_for(area)
        if forecast is None:
            forecast = _kept_series(prev, "forecast")
        seasonal = seasonal_for(area)
        if seasonal is None:
            seasonal = _kept_series(prev, "seasonal")
        out[area.id] = {
            "t_opt_f": t_opt,
            "sigma_f": sigma,
            "climate": climate,
            "forecast": forecast,
            "seasonal": seasonal,
        }
    return {"generated_at": _stamp(now), "areas": out}


def document_from_cache(areas: list[Area], cache_dir: Path, now: datetime) -> dict:
    """Build weather.json from data/cache without calling Open-Meteo."""
    out: dict[str, dict] = {}
    for area in areas:
        climate_path = cache_dir / "climate" / f"{area.id}.json"
        if not climate_path.exists():
            continue
        cached = json.loads(climate_path.read_text())
        if not isinstance(cached.get("doy_high"), list) or len(cached["doy_high"]) < 365:
            continue
        fetched = datetime.fromtimestamp(climate_path.stat().st_mtime, timezone.utc)
        forecast_path = cache_dir / "forecast" / f"{area.id}.json"
        seasonal_path = cache_dir / "seasonal" / f"{area.id}.json"
        forecast = json.loads(forecast_path.read_text()) if forecast_path.exists() else []
        seasonal = json.loads(seasonal_path.read_text()) if seasonal_path.exists() else []
        if not isinstance(forecast, list):
            forecast = []
        if not isinstance(seasonal, list):
            seasonal = []
        out[area.id] = {
            "t_opt_f": cached["t_opt_f"],
            "sigma_f": cached["sigma_f"],
            "climate": {
                "fetched_at": _stamp(fetched),
                "doy_high": cached["doy_high"],
                "doy_low": cached["doy_low"],
                "doy_precip": cached["doy_precip"],
                "source": cached.get("source", "climate"),
            },
            "forecast": forecast,
            "seasonal": seasonal,
        }
    return {"generated_at": _stamp(now), "areas": out}


def write_document(path: Path, document: dict, previous: dict | None) -> bool:
    """Write weather.json unless it would be empty or the series are unchanged."""
    areas = document.get("areas") or {}
    if not areas:
        raise RuntimeError("Refusing to write an empty weather file.")
    prev_areas = previous.get("areas") if isinstance(previous, dict) else None
    if prev_areas == areas:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(document, separators=(",", ":")))
    temporary.replace(path)
    return True


def make_fetches(areas: list[Area]):
    """Fetch forecast and seasonal once for the whole catalog. Climate is per area."""
    state: dict[str, dict | None] = {"forecast": None, "seasonal": None}

    def forecast_for(area: Area):
        if state["forecast"] is None:
            state["forecast"] = fetch_forecast(areas)
        days = state["forecast"].get(area.id)
        return days if isinstance(days, list) else None

    def seasonal_for(area: Area):
        if state["seasonal"] is None:
            state["seasonal"] = fetch_seasonal(areas)
        rows = state["seasonal"].get(area.id)
        return rows if isinstance(rows, list) else None

    def climate_for(area: Area):
        try:
            profile = climate_from_archive(area, fetch_archive_daily(area))
        except (requests.RequestException, KeyError, ValueError, AssertionError):
            return None
        return with_season_target(area, profile)

    return forecast_for, seasonal_for, climate_for


def publish(areas: list[Area], previous: dict, weather_path: Path, *, now: datetime, from_cache: Path | None = None) -> bool:
    if from_cache is not None:
        document = document_from_cache(areas, from_cache, now)
    else:
        forecast_for, seasonal_for, climate_for = make_fetches(areas)
        document = assemble(
            areas,
            previous,
            now=now,
            forecast_for=forecast_for,
            seasonal_for=seasonal_for,
            climate_for=climate_for,
        )
    return write_document(weather_path, document, previous)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Write web/data/weather.json for the static calendar.")
    parser.add_argument("--from-cache", action="store_true", help="Use data/cache instead of Open-Meteo.")
    parser.add_argument("--areas", type=Path, default=ROOT / "data" / "areas.json")
    parser.add_argument("--cache", type=Path, default=ROOT / "data" / "cache")
    parser.add_argument("--weather", type=Path, default=ROOT / "web" / "data" / "weather.json")
    parser.add_argument("--copy-areas", type=Path, default=ROOT / "web" / "data" / "areas.json")
    args = parser.parse_args(argv)
    areas = load_builtin_areas(args.areas)
    previous: dict = {}
    if args.weather.exists():
        try:
            previous = json.loads(args.weather.read_text())
        except json.JSONDecodeError:
            previous = {}
    now = datetime.now(timezone.utc)
    wrote = publish(
        areas,
        previous,
        args.weather,
        now=now,
        from_cache=args.cache if args.from_cache else None,
    )
    args.copy_areas.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(args.areas, args.copy_areas)
    count = 0
    if args.weather.exists():
        count = len(json.loads(args.weather.read_text()).get("areas") or {})
    print(f"{count} areas in {args.weather} ({'updated' if wrote else 'unchanged'})")


if __name__ == "__main__":
    main()
