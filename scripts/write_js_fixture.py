"""Write the score fixture the Node test checks against score_weeks."""

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.areas import Area, haversine_miles
from src.calendar import scale_color
from src.scoring import score_weeks
from src.weather import ClimateProfile, WeekWeather, season_target, weekly_series

OUT = ROOT / "web" / "test" / "fixtures" / "parity.json"


def _area(**overrides) -> Area:
    fields = dict(
        id="red-rocks",
        name="Red Rocks",
        ring=2,
        region="Las Vegas",
        state="NV",
        lat=36.135,
        lon=-115.427,
        elevation_m=1200,
        types=["sport"],
        peak_months=[3, 4, 10, 11],
        style_offset_f=0.0,
        rain_sensitive=False,
    )
    fields.update(overrides)
    return Area(**fields)


def build_fixture() -> dict:
    area = _area()
    climate = ClimateProfile(70.0, 12.0, [60.0] * 365, [40.0] * 365, [0.01] * 365, "climate")
    week = WeekWeather(date(2026, 12, 14), 62.5, 41.0, 0.02, "forecast")
    scored = score_weeks(area, climate, [week])[0]
    season_area = _area(id="season", name="Season", peak_months=[6, 7], style_offset_f=-4.0)
    highs = [50 + (index % 10) for index in range(365)]
    t_opt, sigma = season_target(season_area, highs)
    weeks = [date(2026, 12, 14), date(2026, 12, 21)]
    forecast = [
        {"date": "2026-12-14", "high": 10, "low": 0, "precip": 0.1},
        {"date": "2026-12-15", "high": 20, "low": 5, "precip": 0.2},
        {"date": "2026-12-16", "high": 30, "low": 10, "precip": 0.3},
    ]
    seasonal = [{"date": "2026-12-21", "kind": "weekly", "anomaly": 2.0, "precip": 0.2}]
    series = weekly_series(area, climate, weeks, forecast, seasonal)
    return {
        "score": {
            "t_opt_f": 70.0,
            "sigma_f": 12.0,
            "high_f": 62.5,
            "low_f": 41.0,
            "precip_in": 0.02,
            "source": "forecast",
            "week_start": "2026-12-14",
            "expected": {
                "score": scored.score,
                "temp_index": scored.temp_index,
                "band": scored.band,
                "t_opt_f": scored.t_opt_f,
                "sigma_f": scored.sigma_f,
            },
        },
        "season_target": {
            "peak_months": [6, 7],
            "style_offset_f": -4.0,
            "expected_t_opt_f": t_opt,
            "expected_sigma_f": sigma,
        },
        "blend": {
            "doy_high": 60.0,
            "doy_low": 40.0,
            "doy_precip": 0.01,
            "weeks": ["2026-12-14", "2026-12-21"],
            "forecast": forecast,
            "seasonal": seasonal,
            "expected": [
                {
                    "week_start": item.week_start.isoformat(),
                    "high_f": item.high_f,
                    "low_f": item.low_f,
                    "precip_in": item.precip_in,
                    "source": item.source,
                }
                for item in series
            ],
        },
        "scale_color": {"index": 1, "hex": scale_color(1)},
        "haversine": {
            "lat1": 35.81509,
            "lon1": -106.532,
            "lat2": 35.207,
            "lon2": -106.448,
            "miles": haversine_miles(35.81509, -106.532, 35.207, -106.448),
        },
    }


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(build_fixture(), indent=2) + "\n")
    print(OUT)


if __name__ == "__main__":
    main()
