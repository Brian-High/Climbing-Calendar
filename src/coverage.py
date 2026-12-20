from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Coverage:
    kind: str  # "empty" | "sparse" | "distance" | "filtered" | "ready"
    nearby: int
    headline: str
    detail: str
    show_chart: bool
    prompt_add: str  # "loud" | "banner" | "quiet"


def assess_coverage(
    nearby: int,
    visible: int,
    nearest_mi: float | None,
    *,
    place: str,
    max_distance: int,
) -> Coverage:
    if (
        nearby == 0
        and nearest_mi is not None
        and nearest_mi <= 250
        and nearest_mi > max_distance
    ):
        return Coverage(
            kind="distance",
            nearby=nearby,
            headline=f"Nothing within {max_distance} miles of {place}.",
            detail=(
                f"The nearest area is {nearest_mi:.0f} miles away. "
                "Raise the distance to see it."
            ),
            show_chart=False,
            prompt_add="quiet",
        )

    if nearby == 0:
        detail = "Add the crag you came for. Search for the place or drop a pin on the map."
        if nearest_mi is not None:
            detail += f" The nearest saved area is {nearest_mi:.0f} miles away."
        return Coverage(
            kind="empty",
            nearby=nearby,
            headline=f"No climbing areas near {place} yet.",
            detail=detail,
            show_chart=False,
            prompt_add="loud",
        )

    if nearby >= 4 and visible == 0:
        return Coverage(
            kind="filtered",
            nearby=nearby,
            headline="Nothing matches these filters.",
            detail="Change the climbing type or the area search. The areas are still on the list.",
            show_chart=False,
            prompt_add="quiet",
        )

    if 1 <= nearby <= 3:
        detail = "Missing one? Add it. It takes a minute."
        if visible == 0:
            detail += " These filters hide the areas that are nearby."
        return Coverage(
            kind="sparse",
            nearby=nearby,
            headline=f"Only a few areas near {place}.",
            detail=detail,
            show_chart=visible > 0,
            prompt_add="banner",
        )

    return Coverage(
        kind="ready",
        nearby=nearby,
        headline="",
        detail="",
        show_chart=True,
        prompt_add="quiet",
    )


BAND_PHRASE = {
    "right": "in the pocket",
    "cold": "cold",
    "cool": "cool",
    "warm": "warm",
    "hot": "hot",
}


def weather_answer(name: str, high_f: float, band: str) -> str:
    """Example: 'Red Rocks · this week · 68° high · in the pocket'"""
    phrase = BAND_PHRASE.get(band, band)
    return f"{name} · this week · {high_f:.0f}° high · {phrase}"
