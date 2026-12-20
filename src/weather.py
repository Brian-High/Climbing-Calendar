from __future__ import annotations

import json
import math
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Iterable

import numpy as np
import requests

from src.areas import Area

ROOT = Path(__file__).resolve().parents[1]
CACHE_DIR = ROOT / "data" / "cache"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
SEASONAL_URL = "https://seasonal-api.open-meteo.com/v1/seasonal"

CLIMATE_TTL_DAYS = 30
FORECAST_TTL_HOURS = 6
SEASONAL_TTL_HOURS = 24
CLIMATE_YEARS = 15
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "climbing-weather-calendar/0.1"})


@dataclass
class WeekWeather:
    week_start: date
    high_f: float
    low_f: float
    precip_in: float
    source: str  # forecast | seasonal | climate | synthetic


@dataclass
class ClimateProfile:
    t_opt_f: float
    sigma_f: float
    doy_high: list[float]
    doy_low: list[float]
    doy_precip: list[float]
    source: str


def week_starts(today: date | None = None, n: int = 52) -> list[date]:
    today = today or date.today()
    monday = today - timedelta(days=today.weekday())
    return [monday + timedelta(weeks=i) for i in range(n)]


def year_days(today: date | None = None, n: int = 365) -> list[date]:
    today = today or date.today()
    return [today + timedelta(days=i) for i in range(n)]


def _cache_path(*parts: str) -> Path:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    return CACHE_DIR.joinpath(*parts)


def _read_json(path: Path, max_age: timedelta) -> dict | None:
    if not path.exists():
        return None
    mtime = datetime.fromtimestamp(path.stat().st_mtime)
    if datetime.now() - mtime > max_age:
        return None
    try:
        return json.loads(path.read_text())
    except json.JSONDecodeError:
        return None


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload))


def _doy_index(day: date) -> int:
    return min(day.timetuple().tm_yday, 365) - 1


def season_target(area: Area, doy_high: Iterable[float]) -> tuple[float, float]:
    """Target high and band width from this area's in-season months.

    Daily normals stay with the pin. The target moves when the season or the
    style shift changes, so a config edit does not need a new download.
    """
    highs = np.asarray(doy_high, dtype=float)
    months = set(area.peak_months) or set(range(1, 13))
    mask = np.array([_month_from_doy(i + 1) in months for i in range(len(highs))])
    season_highs = highs[mask]
    if season_highs.size == 0 or np.all(np.isnan(season_highs)):
        season_highs = highs[~np.isnan(highs)]
    t_opt = float(np.median(season_highs)) + float(area.style_offset_f)
    sigma = float(np.clip(np.nanstd(season_highs), 12.0, 18.0))
    return t_opt, sigma


def with_season_target(area: Area, profile: ClimateProfile) -> ClimateProfile:
    if not profile.doy_high:
        return profile
    t_opt, sigma = season_target(area, profile.doy_high)
    return ClimateProfile(
        t_opt_f=t_opt,
        sigma_f=sigma,
        doy_high=profile.doy_high,
        doy_low=profile.doy_low,
        doy_precip=profile.doy_precip,
        source=profile.source,
    )


def synthetic_climate(area: Area) -> ClimateProfile:
    """Physical annual cycle (hot July, cold January). T_opt still comes from peak months."""
    # Rough Southwest / interior West climatology.
    elevation = 1200 if area.elevation_m is None else area.elevation_m
    elev_cool = (elevation - 1200) / 1000 * 7.5
    mean = 68 - elev_cool - max(0.0, area.lat - 32) * 0.35
    amplitude = 18 + max(0.0, area.lat - 28) * 0.45
    highs, lows, precips = [], [], []
    for doy in range(1, 366):
        # Peak heat around day 200 (mid-July).
        phase = 2 * math.pi * (doy - 200) / 365.0
        high = float(np.clip(mean + amplitude * math.cos(phase), 20, 105))
        lows.append(high - 22)
        highs.append(high)
        monsoon = math.exp(-0.5 * ((doy - 210) / 25) ** 2)
        winter_storm = math.exp(-0.5 * ((doy - 20) / 40) ** 2)
        precips.append(0.12 + 0.45 * monsoon + 0.12 * winter_storm)
    t_opt, sigma = season_target(area, highs)
    return ClimateProfile(t_opt, sigma, highs, lows, precips, "synthetic")


def _month_from_doy(doy: int) -> int:
    return (date(2025, 1, 1) + timedelta(days=doy - 1)).month


def _get_json(url: str, params: dict, timeout: int = 60, retries: int = 4) -> dict:
    last_error: Exception | None = None
    for attempt in range(retries):
        try:
            resp = SESSION.get(url, params=params, timeout=timeout)
            if resp.status_code == 429:
                time.sleep(1.5 * (attempt + 1))
                continue
            resp.raise_for_status()
            return resp.json()
        except requests.RequestException as exc:
            last_error = exc
            time.sleep(0.8 * (attempt + 1))
    assert last_error is not None
    raise last_error


def fetch_archive_daily(area: Area) -> dict:
    end = date(date.today().year - 1, 12, 31)
    start = date(end.year - (CLIMATE_YEARS - 1), 1, 1)
    params = {
        "latitude": area.lat,
        "longitude": area.lon,
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum",
        "temperature_unit": "fahrenheit",
        "precipitation_unit": "inch",
        "timezone": "auto",
    }
    if area.elevation_m is None:
        return _get_json(ARCHIVE_URL, params)
    try:
        return _get_json(ARCHIVE_URL, {**params, "elevation": area.elevation_m})
    except requests.HTTPError:
        return _get_json(ARCHIVE_URL, params)


def climate_from_archive(area: Area, payload: dict) -> ClimateProfile:
    daily = payload["daily"]
    times = [datetime.fromisoformat(t).date() for t in daily["time"]]
    highs = np.array(daily["temperature_2m_max"], dtype=float)
    lows = np.array(daily["temperature_2m_min"], dtype=float)
    precip = np.array(daily["precipitation_sum"], dtype=float)
    doy = np.array([_doy_index(t) for t in times])

    doy_high = np.full(365, np.nan)
    doy_low = np.full(365, np.nan)
    doy_precip = np.full(365, np.nan)
    for i in range(365):
        mask = doy == i
        if mask.any():
            doy_high[i] = np.nanmean(highs[mask])
            doy_low[i] = np.nanmean(lows[mask])
            doy_precip[i] = np.nanmean(precip[mask])

    # Fill any gaps from neighbors.
    for arr in (doy_high, doy_low, doy_precip):
        nans = np.isnan(arr)
        if nans.any():
            idx = np.arange(len(arr))
            arr[nans] = np.interp(idx[nans], idx[~nans], arr[~nans])

    t_opt, sigma = season_target(area, doy_high)
    return ClimateProfile(
        t_opt_f=t_opt,
        sigma_f=sigma,
        doy_high=doy_high.tolist(),
        doy_low=doy_low.tolist(),
        doy_precip=doy_precip.tolist(),
        source="climate",
    )


def _cached_profile(area: Area, cached: dict) -> ClimateProfile:
    profile = ClimateProfile(
        t_opt_f=cached["t_opt_f"],
        sigma_f=cached["sigma_f"],
        doy_high=cached["doy_high"],
        doy_low=cached["doy_low"],
        doy_precip=cached["doy_precip"],
        source=cached.get("source", "climate"),
    )
    return with_season_target(area, profile)


def clear_area_weather(area_id: str) -> None:
    for kind in ("climate", "forecast", "seasonal"):
        _cache_path(kind, f"{area_id}.json").unlink(missing_ok=True)


def load_climate(area: Area) -> ClimateProfile:
    path = _cache_path("climate", f"{area.id}.json")
    cached = _read_json(path, timedelta(days=CLIMATE_TTL_DAYS))
    if cached and cached.get("source") != "synthetic":
        return _cached_profile(area, cached)
    if cached and cached.get("source") == "synthetic":
        short = _read_json(path, timedelta(hours=6))
        if short:
            return _cached_profile(area, cached)
    try:
        payload = fetch_archive_daily(area)
        profile = climate_from_archive(area, payload)
    except (requests.RequestException, KeyError, ValueError, AssertionError):
        profile = synthetic_climate(area)
    profile = with_season_target(area, profile)
    _write_json(
        path,
        {
            "t_opt_f": profile.t_opt_f,
            "sigma_f": profile.sigma_f,
            "doy_high": profile.doy_high,
            "doy_low": profile.doy_low,
            "doy_precip": profile.doy_precip,
            "source": profile.source,
        },
    )
    return profile


def load_climates(areas: Iterable[Area]) -> dict[str, ClimateProfile]:
    areas = list(areas)
    out: dict[str, ClimateProfile] = {}
    missing = []
    for area in areas:
        path = _cache_path("climate", f"{area.id}.json")
        cached = _read_json(path, timedelta(days=CLIMATE_TTL_DAYS))
        if cached:
            out[area.id] = _cached_profile(area, cached)
        else:
            missing.append(area)

    if missing:
        with ThreadPoolExecutor(max_workers=3) as pool:
            futures = {pool.submit(load_climate, area): area for area in missing}
            for fut in as_completed(futures):
                area = futures[fut]
                out[area.id] = fut.result()
    return out


def climate_week(profile: ClimateProfile, start: date) -> WeekWeather:
    idxs = [_doy_index(start + timedelta(days=i)) for i in range(7)]
    high = float(np.mean([profile.doy_high[i] for i in idxs]))
    low = float(np.mean([profile.doy_low[i] for i in idxs]))
    precip = float(np.sum([profile.doy_precip[i] for i in idxs]))
    return WeekWeather(start, high, low, precip, "climate")


def climate_day(profile: ClimateProfile, day: date) -> WeekWeather:
    i = _doy_index(day)
    return WeekWeather(
        week_start=day,
        high_f=float(profile.doy_high[i]),
        low_f=float(profile.doy_low[i]),
        precip_in=float(profile.doy_precip[i]),
        source="climate",
    )


def fetch_forecast(areas: list[Area]) -> dict[str, list[dict]]:
    """Daily forecast keyed by area id."""
    by_id: dict[str, list[dict]] = {}
    missing: list[Area] = []
    for area in areas:
        cached = _read_json(_cache_path("forecast", f"{area.id}.json"), timedelta(hours=FORECAST_TTL_HOURS))
        if cached:
            by_id[area.id] = cached
        else:
            missing.append(area)

    for i in range(0, len(missing), 8):
        batch = missing[i : i + 8]
        try:
            payload = _get_json(
                FORECAST_URL,
                {
                    "latitude": ",".join(str(a.lat) for a in batch),
                    "longitude": ",".join(str(a.lon) for a in batch),
                    "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum",
                    "forecast_days": 16,
                    "temperature_unit": "fahrenheit",
                    "precipitation_unit": "inch",
                    "timezone": "auto",
                },
            )
        except requests.RequestException:
            continue
        responses = payload if isinstance(payload, list) else [payload]
        for area, item in zip(batch, responses):
            daily = item.get("daily") or {}
            days = []
            for t, hi, lo, pr in zip(
                daily.get("time", []),
                daily.get("temperature_2m_max", []),
                daily.get("temperature_2m_min", []),
                daily.get("precipitation_sum", []),
            ):
                if hi is None:
                    continue
                days.append(
                    {
                        "date": t,
                        "high": hi,
                        "low": lo if lo is not None else hi - 20,
                        "precip": pr or 0.0,
                    }
                )
            by_id[area.id] = days
            _write_json(_cache_path("forecast", f"{area.id}.json"), days)
    return by_id


def fetch_seasonal(areas: list[Area]) -> dict[str, list[dict]]:
    def _pack(block: dict, kind: str) -> list[dict]:
        times = block.get("time") or []
        anoms = block.get("temperature_2m_anomaly") or [None] * len(times)
        precips = block.get("precipitation_mean") or [None] * len(times)
        rows = []
        for t, anom, pr in zip(times, anoms, precips):
            if anom is None and pr is None:
                continue
            rows.append(
                {
                    "date": t[:10],
                    "kind": kind,
                    "anomaly": anom,
                    "precip": pr,
                }
            )
        return rows

    def _one(area: Area) -> tuple[str, list[dict]]:
        payload = _get_json(
            SEASONAL_URL,
            {
                "latitude": area.lat,
                "longitude": area.lon,
                "weekly": "temperature_2m_anomaly,precipitation_mean",
                "monthly": "temperature_2m_anomaly,precipitation_mean",
                "forecast_days": 210,
                "temperature_unit": "fahrenheit",
                "precipitation_unit": "inch",
            },
            timeout=45,
        )
        rows = _pack(payload.get("weekly") or {}, "weekly")
        rows.extend(_pack(payload.get("monthly") or {}, "monthly"))
        return area.id, rows

    by_id: dict[str, list[dict]] = {}
    missing: list[Area] = []
    for area in areas:
        cached = _read_json(
            _cache_path("seasonal", f"{area.id}.json"),
            timedelta(hours=SEASONAL_TTL_HOURS),
        )
        if cached is not None:
            by_id[area.id] = cached
        else:
            missing.append(area)

    if missing:
        with ThreadPoolExecutor(max_workers=3) as pool:
            futures = [pool.submit(_one, area) for area in missing]
            for fut in as_completed(futures):
                try:
                    area_id, rows = fut.result()
                except (requests.RequestException, KeyError, ValueError):
                    continue
                by_id[area_id] = rows
                _write_json(_cache_path("seasonal", f"{area_id}.json"), rows)
    return by_id


def _aggregate_forecast_week(days: list[dict], start: date) -> WeekWeather | None:
    end = start + timedelta(days=6)
    hits = []
    for d in days:
        day = date.fromisoformat(d["date"][:10])
        if start <= day <= end:
            hits.append(d)
    if len(hits) < 3:
        return None
    return WeekWeather(
        week_start=start,
        high_f=float(np.mean([h["high"] for h in hits])),
        low_f=float(np.mean([h["low"] for h in hits])),
        precip_in=float(np.sum([h["precip"] for h in hits])),
        source="forecast",
    )


def _anomaly_to_f(anom: float | None) -> float:
    if anom is None:
        return 0.0
    anom = float(anom)
    return anom * 1.8 if abs(anom) <= 20 else anom


def _seasonal_week(rows: list[dict], start: date, climate: WeekWeather) -> WeekWeather | None:
    weekly = None
    monthly = None
    for row in rows:
        day = date.fromisoformat(row["date"][:10])
        if row.get("kind") == "weekly" and abs((day - start).days) <= 3:
            weekly = row
        if row.get("kind") == "monthly" and day.year == start.year and day.month == start.month:
            monthly = row
    chosen = weekly or monthly
    if chosen is None:
        return None
    anom_f = _anomaly_to_f(chosen.get("anomaly"))
    precip = climate.precip_in
    if chosen.get("precip") is not None:
        raw = float(chosen["precip"])
        if chosen.get("kind") == "monthly":
            raw = raw / 4.0
        precip = 0.5 * climate.precip_in + 0.5 * raw
    return WeekWeather(start, climate.high_f + anom_f, climate.low_f + anom_f, precip, "seasonal")


def weekly_series(
    area: Area,
    climate: ClimateProfile,
    weeks: list[date],
    forecast_days: list[dict] | None,
    seasonal_rows: list[dict] | None,
) -> list[WeekWeather]:
    series = []
    for start in weeks:
        climate_w = climate_week(climate, start)
        week = climate_w
        if seasonal_rows:
            seasonal_w = _seasonal_week(seasonal_rows, start, climate_w)
            if seasonal_w is not None:
                week = seasonal_w
        if forecast_days:
            forecast_w = _aggregate_forecast_week(forecast_days, start)
            if forecast_w is not None:
                week = forecast_w
        series.append(week)
    return series


def _forecast_on_day(days: list[dict], day: date) -> WeekWeather | None:
    for d in days:
        if date.fromisoformat(d["date"][:10]) == day:
            return WeekWeather(day, float(d["high"]), float(d["low"]), float(d["precip"]), "forecast")
    return None


def daily_series(
    area: Area,
    climate: ClimateProfile,
    days: list[date],
    forecast_days: list[dict] | None,
    seasonal_rows: list[dict] | None,
) -> list[WeekWeather]:
    series = []
    for day in days:
        climate_d = climate_day(climate, day)
        cell = climate_d
        if seasonal_rows:
            seasonal_d = _seasonal_week(seasonal_rows, day, climate_d)
            if seasonal_d is not None:
                # Keep daily climate precip; seasonal only shifts temperature.
                cell = WeekWeather(
                    day,
                    seasonal_d.high_f,
                    seasonal_d.low_f,
                    climate_d.precip_in,
                    "seasonal",
                )
        if forecast_days:
            forecast_d = _forecast_on_day(forecast_days, day)
            if forecast_d is not None:
                cell = forecast_d
        series.append(cell)
    return series


def load_daily_for_areas(
    areas: list[Area], days: list[date] | None = None
) -> tuple[dict[str, ClimateProfile], dict[str, list[WeekWeather]]]:
    days = days or year_days()
    climates = load_climates(areas)
    forecasts = fetch_forecast(areas)
    seasonals = fetch_seasonal(areas)
    series = {
        area.id: daily_series(
            area,
            climates[area.id],
            days,
            forecasts.get(area.id),
            seasonals.get(area.id),
        )
        for area in areas
    }
    return climates, series


def load_weekly_for_areas(areas: list[Area], weeks: list[date] | None = None) -> tuple[dict[str, ClimateProfile], dict[str, list[WeekWeather]]]:
    weeks = weeks or week_starts()
    climates = load_climates(areas)
    forecasts = fetch_forecast(areas)
    seasonals = fetch_seasonal(areas)
    series = {
        area.id: weekly_series(
            area,
            climates[area.id],
            weeks,
            forecasts.get(area.id),
            seasonals.get(area.id),
        )
        for area in areas
    }
    return climates, series
