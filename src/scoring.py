from __future__ import annotations

import math
from dataclasses import dataclass

from src.areas import Area
from src.weather import ClimateProfile, WeekWeather

TEMP_INDEX_CLIP = 2.5
# Floor on the color/ranking band so green covers a usable climbing window,
# not just the narrow std-dev of peak-season highs.
MIN_BAND_F = 16.0
BANDS = ("cold", "cool", "ideal", "warm", "hot")
BAND_INDEX = {name: i for i, name in enumerate(BANDS)}


def effective_sigma(sigma_f: float) -> float:
    return max(sigma_f, MIN_BAND_F)


def season_band(index: float) -> str:
    if index <= -1.0:
        return "cold"
    if index < -0.5:
        return "cool"
    if index <= 0.5:
        return "ideal"
    if index <= 1.0:
        return "warm"
    return "hot"


@dataclass
class ScoredWeek:
    week: WeekWeather
    score: float
    temp_index: float
    band: str
    t_opt_f: float
    sigma_f: float


def gaussian_score(temp_f: float, t_opt_f: float, sigma_f: float) -> float:
    return math.exp(-0.5 * ((temp_f - t_opt_f) / sigma_f) ** 2)


def temp_index(temp_f: float, t_opt_f: float, sigma_f: float) -> float:
    """Signed distance from optimal, in σ. Negative = cold, positive = hot."""
    raw = (temp_f - t_opt_f) / max(sigma_f, 1e-6)
    return max(-TEMP_INDEX_CLIP, min(TEMP_INDEX_CLIP, raw))


def score_weeks(area: Area, climate: ClimateProfile, weeks: list[WeekWeather]) -> list[ScoredWeek]:
    scored = []
    for week in weeks:
        band_f = effective_sigma(climate.sigma_f)
        idx = temp_index(week.high_f, climate.t_opt_f, band_f)
        scored.append(
            ScoredWeek(
                week=week,
                score=gaussian_score(week.high_f, climate.t_opt_f, band_f),
                temp_index=idx,
                band=season_band(idx),
                t_opt_f=climate.t_opt_f,
                sigma_f=band_f,
            )
        )
    return scored


def upcoming_rank(scored: list[ScoredWeek], horizon: int = 8) -> float:
    window = scored[:horizon]
    if not window:
        return 0.0
    top = sorted((s.score for s in window), reverse=True)[:3]
    return sum(top) / len(top)


def upcoming_abs_index(scored: list[ScoredWeek], horizon: int = 8) -> float:
    """Mean |temp_index| of the 3 closest weeks in the next `horizon` weeks. Lower is better."""
    window = scored[:horizon]
    if not window:
        return 99.0
    closest = sorted(abs(s.temp_index) for s in window)[:3]
    return sum(closest) / len(closest)


def next_week_abs_index(scored: list[ScoredWeek]) -> float:
    """|temp_index| for next week (second column). Lower is better."""
    if not scored:
        return 99.0
    i = 1 if len(scored) > 1 else 0
    return abs(scored[i].temp_index)


def season_curve_key(scored: list[ScoredWeek]) -> float:
    """Circular week of the green/optimal season, in [0, n).

    Neighboring rows then share the same bell of green, with cold and hot at
    the edges. The year wraps, so late-summer green at both ends of the
    calendar counts as one season, not two.
    """
    n = len(scored)
    if n == 0:
        return 0.0
    sx = 0.0
    sy = 0.0
    for i, cell in enumerate(scored):
        weight = math.exp(-0.5 * (cell.temp_index ** 2))
        angle = 2.0 * math.pi * i / n
        sx += weight * math.cos(angle)
        sy += weight * math.sin(angle)
    if sx == 0.0 and sy == 0.0:
        return 0.0
    return (math.atan2(sy, sx) % (2.0 * math.pi)) / (2.0 * math.pi) * n


def optimal_plus_distance(
    abs_index: float,
    distance_mi: float | None,
    ref_miles: float = 400.0,
    distance_weight_sigma: float = 0.5,
) -> float:
    """Combine closeness to optimal with distance. `ref_miles` costs `distance_weight_sigma` σ."""
    dist = 0.0 if distance_mi is None else max(distance_mi, 0.0)
    ref = max(ref_miles, 1.0)
    return abs_index + distance_weight_sigma * (dist / ref)
