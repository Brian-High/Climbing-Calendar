"""Match a typed query to one climbing area."""

from __future__ import annotations

import re

from src.areas import Area

FEATURED_AREAS: list[tuple[str, str]] = [
    ("red-rocks", "Red Rocks"),
    ("joshua-tree", "Joshua Tree"),
    ("yosemite-valley", "Yosemite"),
    ("hueco-tanks", "Hueco"),
    ("indian-creek", "Indian Creek"),
    ("smith-rock", "Smith Rock"),
]

_NON_ALNUM = re.compile(r"[^a-z0-9]+")


def _normalize(text: str) -> str:
    cleaned = _NON_ALNUM.sub(" ", text.lower())
    tokens: list[str] = []
    for token in cleaned.split():
        if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
            token = token[:-1]
        tokens.append(token)
    return " ".join(tokens)


def _score(name: str, area_id: str, query: str) -> int | None:
    if query == name or query == area_id:
        return 100
    if len(query) >= 4 and (name.startswith(query) or area_id.startswith(query)):
        return 80
    if len(name) >= 4 and query.startswith(name):
        return 70
    query_tokens = query.split()
    if not query_tokens or any(len(token) < 3 for token in query_tokens):
        return None
    name_tokens = set(name.split())
    if all(token in name_tokens for token in query_tokens):
        return 60 + len(query_tokens)
    return None


def match_area(areas: list[Area], query: str) -> Area | None:
    normalized_query = _normalize(query)
    if not normalized_query:
        return None
    best: Area | None = None
    best_score = 0
    tied = False
    for area in areas:
        score = _score(_normalize(area.name), _normalize(area.id), normalized_query)
        if score is None:
            continue
        if best is None or score > best_score:
            best = area
            best_score = score
            tied = False
        elif score == best_score:
            tied = True
    if tied:
        return None
    return best
