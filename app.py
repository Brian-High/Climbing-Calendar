from __future__ import annotations

import html
import re
from datetime import date

import requests
import streamlit as st

from src.areas import (
    ALBUQUERQUE,
    CLIMBING_TYPES,
    DEFAULT_HOME,
    MONTH_NAMES,
    attach_distances,
    catalog_stamp,
    filter_areas,
    geocode_home,
    load_builtin_areas,
    load_catalog,
    read_user_config,
    remove_user_area,
    resolve_place,
    save_user_config,
    search_places,
    set_home,
    slugify,
    style_offset_for_types,
    unique_id,
    upsert_user_area,
)
from src.calendar import (
    DEFAULT_PALETTE,
    build_heatmap,
    build_mobile_table,
    source_legend,
)
from src.coverage import assess_coverage, weather_answer
from src.locate import city_from_ip
from src.lookup import FEATURED_AREAS, match_area
from src.pin_map import render_pin_map
from src.place_field import place_field
from src.scoring import next_week_abs_index, optimal_plus_distance, score_weeks
from src.suggestions import clean_saved, place_kind_for_query
from src.weather import clear_area_weather, load_weekly_for_areas, week_starts

st.set_page_config(
    page_title="Climbing Weather Calendar",
    page_icon=":material/landscape:",
    layout="wide",
    initial_sidebar_state="collapsed",
)

SORT_OPTIONS = ["Temperature", "Trip", "Near", "A–Z"]
DEFAULT_SORT = "Temperature"
SORT_HELP = (
    "Temperature ranks areas by how close next week’s temperature is to each area’s ideal. "
    "Trip uses next week’s temperature, plus 0.5σ of penalty at the max-distance slider. "
    "Near orders areas by drive distance, closest first. "
    "A–Z orders areas alphabetically."
)
CATALOG_LABELS = {
    "Built-in list plus mine": "merged",
    "Only areas I add": "mine",
}
COMFORT_OPTIONS = [
    "Match the climbing type",
    "Cooler than a typical in-season day",
    "A typical in-season day",
    "Warmer than a typical in-season day",
    "Much colder",
]
COMFORT_OFFSET = {
    "Match the climbing type": None,
    "Cooler than a typical in-season day": -4.0,
    "A typical in-season day": 0.0,
    "Warmer than a typical in-season day": 3.0,
    "Much colder": -6.0,
}
SEASON_PRESETS = {
    "Shoulder": [3, 4, 5, 9, 10, 11],
    "Spring": [3, 4, 5, 6],
    "Summer": [6, 7, 8, 9],
    "Fall": [9, 10, 11],
    "Winter": [11, 12, 1, 2, 3],
    "All year": list(range(1, 13)),
}
BAND_COLOR = {
    "cold": "#60a5fa",
    "cool": "#7dd3fc",
    "right": "#4ade80",
    "warm": "#d4e05c",
    "hot": "#e7a08c",
}

WELCOME_CSS = """
<style>
  @import url('https://fonts.googleapis.com/css2?family=Fraunces:ital,opsz,wght@0,9..144,560;1,9..144,520&family=Outfit:wght@380;500;600&display=swap');
  .stApp {
    background:
      radial-gradient(1100px 520px at 78% -8%, rgba(134, 239, 172, 0.16), transparent 58%),
      radial-gradient(820px 480px at -12% 18%, rgba(47, 116, 196, 0.18), transparent 52%),
      #0b1020;
    font-family: Outfit, "Avenir Next", "Segoe UI", sans-serif;
  }
  header[data-testid="stHeader"], footer { display: none; }
  .block-container { max-width: 920px; padding-top: 3.2rem; padding-bottom: 3rem; }
  .hero h1 {
    font-family: Fraunces, Georgia, serif;
    font-weight: 560;
    font-size: clamp(2.7rem, 6vw, 4.5rem);
    line-height: 0.92;
    letter-spacing: -0.035em;
    color: #f8fafc;
    margin: 0.35rem 0 0.85rem;
  }
  .hero h1 em { font-style: italic; font-weight: 520; color: #86efac; }
  .eyebrow {
    color: #86efac;
    font-size: 0.78rem;
    font-weight: 600;
    letter-spacing: 0.16em;
    text-transform: uppercase;
  }
  .lede {
    color: #cbd5e1;
    font-size: 1.12rem;
    line-height: 1.5;
    max-width: 38rem;
    margin: 0 0 1.1rem;
  }
  .scale { display: flex; gap: 4px; max-width: 280px; height: 10px; margin-top: 0.2rem; }
  .scale span { flex: 1; border-radius: 99px; display: block; }
  .scale-labels {
    display: flex; justify-content: space-between; max-width: 280px;
    color: #94a3b8; font-size: 0.75rem; margin: 0.3rem 0 0.2rem;
  }
  .choice {
    background: rgba(15, 23, 42, 0.72);
    border: 1px solid rgba(226, 232, 240, 0.1);
    border-radius: 18px;
    padding: 1.05rem 1.15rem 0.35rem;
    min-height: 9.2rem;
  }
  .choice.where { box-shadow: inset 0 3px 0 #86efac; }
  .choice.year { box-shadow: inset 0 3px 0 #2f74c4; }
  .choice p { min-height: 4.5rem; }
  @media (max-width: 680px) { .choice p { min-height: 0; } }
  .choice .kicker {
    color: #86efac; font-size: 0.72rem; font-weight: 600;
    letter-spacing: 0.14em; text-transform: uppercase;
  }
  .choice h2 {
    font-family: Fraunces, Georgia, serif;
    color: #f8fafc; font-size: 1.55rem; font-weight: 560;
    margin: 0.3rem 0 0.35rem; letter-spacing: -0.02em;
  }
  .choice p { color: #cbd5e1; font-size: 0.98rem; line-height: 1.45; margin: 0; }
  .form-error {
    color: #fecaca; background: rgba(127, 29, 29, 0.45);
    border: 1px solid rgba(252, 165, 165, 0.35);
    border-radius: 12px; padding: 0.6rem 0.8rem; margin: 0.15rem 0 0.7rem;
  }
  .coverage { color: #94a3b8; font-size: 0.92rem; margin-top: 1.4rem; }
</style>
"""

APP_CSS = """
<style>
  @import url('https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,560&family=Outfit:wght@400;560;600&display=swap');
  .stApp { background-color: #0b1020; font-family: Outfit, "Avenir Next", "Segoe UI", sans-serif; }
  .block-container { padding-top: 1.2rem; }
  h1, h2, h3, p, label, .stMarkdown { color: #e5e7eb; }
  div[data-testid="stCaptionContainer"] { color: #94a3b8; }
  header[data-testid="stHeader"], footer { display: none; }
  .picks-label {
    color: #86efac; font-size: 0.75rem; font-weight: 600;
    letter-spacing: 0.14em; text-transform: uppercase; margin: 0.2rem 0 0.45rem;
  }
  .pick {
    display: flex; gap: 0.75rem; align-items: flex-start;
    background: #111827; border: 1px solid rgba(226, 232, 240, 0.1);
    border-radius: 14px; padding: 0.85rem 0.95rem; min-height: 6.4rem;
  }
  .pick-index {
    font-family: Fraunces, Georgia, serif; color: #94a3b8;
    font-size: 1.15rem; line-height: 1;
  }
  .pick-name {
    font-family: Fraunces, Georgia, serif; color: #f8fafc;
    font-size: 1.2rem; letter-spacing: -0.02em;
  }
  .pick-meta { color: #e5e7eb; margin-top: 0.25rem; font-size: 0.92rem; }
  .pick-region { color: #94a3b8; margin-top: 0.15rem; font-size: 0.82rem; }
  .dot {
    display: inline-block; width: 0.55rem; height: 0.55rem;
    border-radius: 99px; margin-right: 0.3rem; transform: translateY(1px);
  }
  /* Phones: less padding around the page and a smaller title, so the
     calendar starts higher on the screen. */
  @media (max-width: 640px) {
    .block-container { padding: 0.75rem 0.6rem 2rem; }
    h1 { font-size: 1.7rem; line-height: 1.15; padding: 0.25rem 0; }
  }
</style>
"""


def _init_state() -> None:
    cfg, _warnings = read_user_config()
    st.session_state.setdefault("view", "welcome")
    st.session_state.setdefault("home_query", cfg.get("home") or DEFAULT_HOME)
    st.session_state.setdefault("welcome_error", "")
    st.session_state.setdefault("focus_area_id", None)
    st.session_state.setdefault("home_override", None)
    st.session_state.setdefault("max_distance", 400)
    st.session_state.setdefault("browser_place_applied", False)
    st.session_state.setdefault("remember_place", None)


def _area_by_id(area_id: str | None):
    if not area_id:
        return None
    catalog, _warnings = load_catalog()
    return next((area for area in catalog if area.id == area_id), None)


def _remember_place(kind: str, label: str, lat: float, lon: float, query: str, *, area_id: str = "", detail: str = "") -> None:
    st.session_state.remember_place = {
        "kind": kind,
        "label": label,
        "detail": detail,
        "area_id": area_id,
        "lat": lat,
        "lon": lon,
        "query": query or label,
    }


def _open_area(area_id: str) -> None:
    area = _area_by_id(area_id)
    if area is None:
        return
    st.session_state.focus_area_id = area.id
    st.session_state.home_query = area.name
    st.session_state.home_override = (area.lat, area.lon, area.name)
    st.session_state.sort_by = DEFAULT_SORT
    st.session_state.welcome_error = ""
    st.session_state.view = "app"
    region = (area.region or "").strip()
    _remember_place(
        "crag",
        area.name,
        area.lat,
        area.lon,
        area.name,
        area_id=area.id,
        detail=f"Crag · {region}" if region else "Crag",
    )
    set_home(area.region or area.name)


def _open_place(query: str, lat: float, lon: float, label: str, *, kind: str = "place") -> None:
    st.session_state.focus_area_id = None
    st.session_state.home_query = label
    st.session_state.home_override = (lat, lon, label)
    st.session_state.sort_by = DEFAULT_SORT
    st.session_state.welcome_error = ""
    st.session_state.view = "app"
    if kind == "zip":
        detail = "ZIP"
    elif kind == "near":
        detail = "Near you"
    else:
        kind = "place"
        detail = "City"
    _remember_place(kind, label, lat, lon, query or label, detail=detail)
    set_home(label or query)


def _browse_new_mexico() -> None:
    st.session_state.focus_area_id = None
    _open_place("Albuquerque, NM", ALBUQUERQUE[0], ALBUQUERQUE[1], "Albuquerque, New Mexico")
    st.session_state.sort_by = DEFAULT_SORT


def _go(query: str) -> None:
    query = " ".join(query.strip().split())
    if not query:
        st.session_state.welcome_error = "Enter a crag, a city, or a ZIP code."
        return
    catalog, _warnings = load_catalog()
    area = match_area(catalog, query)
    if area is not None:
        _open_area(area.id)
        st.rerun()
    with st.spinner("Finding that place…"):
        place = resolve_place(query)
    if place.status == "offline":
        st.session_state.welcome_error = (
            "Place search is offline. Try again in a minute, or browse the New Mexico calendar."
        )
        return
    if place.status != "found" or place.lat is None or place.lon is None:
        st.session_state.welcome_error = (
            f'No crag or place matched "{query}". Try a crag name, a city, or a 5-digit ZIP.'
        )
        return
    _open_place(
        query,
        place.lat,
        place.lon,
        place.label or query,
        kind=place_kind_for_query(query),
    )
    st.rerun()


def _featured_chosen() -> None:
    label = st.session_state.get("featured_chip")
    mapping = {name: area_id for area_id, name in FEATURED_AREAS}
    area_id = mapping.get(label or "")
    if area_id:
        _open_area(area_id)


_MISSING = object()


def _reported_saved():
    """Browser payload once a field has reported it. `_MISSING` means not yet."""
    for key in ("welcome_place", "app_place"):
        state = st.session_state.get(key)
        if isinstance(state, dict) and "saved" in state:
            return state.get("saved")
    return _MISSING


def _open_saved(cleaned: dict) -> None:
    kind = cleaned["kind"]
    if kind == "crag" and cleaned["area_id"]:
        area = _area_by_id(cleaned["area_id"])
        if area is not None:
            _open_area(area.id)
            st.session_state.home_query = area.name
            st.session_state.home_override = (cleaned["lat"], cleaned["lon"], area.name)
            remembered = dict(st.session_state.remember_place or {})
            remembered["lat"] = cleaned["lat"]
            remembered["lon"] = cleaned["lon"]
            st.session_state.remember_place = remembered
            return
    if kind not in {"zip", "near", "place"}:
        kind = "place"
    _open_place(
        cleaned["query"] or cleaned["label"],
        cleaned["lat"],
        cleaned["lon"],
        cleaned["label"],
        kind=kind,
    )


def _maybe_apply_browser_place() -> None:
    """Reopen a saved city, ZIP, or crag once per session. An IP guess never does this."""
    if st.session_state.get("browser_place_applied"):
        return
    saved = _reported_saved()
    if saved is _MISSING:
        return
    st.session_state.browser_place_applied = True
    cleaned = clean_saved(saved)
    if cleaned is None:
        return
    _open_saved(cleaned)
    st.rerun()


def _visitor_ip() -> str | None:
    ip = st.context.ip_address
    if not ip:
        return None
    return str(ip)


def _ensure_near_city() -> dict | None:
    if "near_city" not in st.session_state:
        st.session_state.near_city = city_from_ip(_visitor_ip())
    return st.session_state.get("near_city")


def _ip_prefill(key: str) -> str:
    """City label for an empty field. A cleared field and a saved place stay as they are."""
    state = st.session_state.get(key)
    if not isinstance(state, dict) or "saved" not in state or state.get("saved"):
        return ""
    if "value" in state:
        return ""
    near = _ensure_near_city()
    if not near:
        return ""
    return str(near.get("label") or "")


def _mount_place_field(key: str, areas, *, label: str, placeholder: str, button_label: str):
    initial = _ip_prefill(key)
    near = st.session_state.get("near_city") if "near_city" in st.session_state else None
    return place_field(
        key=key,
        areas=areas,
        near=near,
        remember=st.session_state.get("remember_place"),
        placeholder=placeholder,
        button_label=button_label,
        label=label,
        initial=initial,
    )


def _apply_pick(pick: dict) -> None:
    cleaned = clean_saved(pick)
    if cleaned is None:
        _go(str(pick.get("label") or pick.get("query") or ""))
        return
    _open_saved(cleaned)
    st.rerun()


def _handle_place_result(result) -> None:
    pick = getattr(result, "pick", None)
    if isinstance(pick, dict):
        _apply_pick(pick)
        return
    submitted = getattr(result, "submit", None)
    if isinstance(submitted, str):
        _go(submitted)


def _seed_place_value(key: str, value: str) -> None:
    state = st.session_state.get(key)
    if isinstance(state, dict):
        state["value"] = value
        return
    st.session_state[key] = {"value": value}


def _map_home() -> tuple[float, float]:
    override = st.session_state.get("home_override")
    query = str(st.session_state.get("home_query") or "")
    if isinstance(override, (tuple, list)) and len(override) >= 2 and (
        len(override) < 3 or override[2] == query or not query
    ):
        return float(override[0]), float(override[1])
    lat, lon, _label = cached_geocode(query or DEFAULT_HOME)
    return float(lat), float(lon)


def _resolve_home(query: str) -> tuple[float, float, str]:
    override = st.session_state.get("home_override")
    if (
        isinstance(override, (tuple, list))
        and len(override) == 3
        and override[2] == query
    ):
        return float(override[0]), float(override[1]), str(override[2])
    if override:
        st.session_state.home_override = None
        st.session_state.focus_area_id = None
    return cached_geocode(query)


def _short_place(label: str) -> str:
    cleaned = label.split("(")[0].strip()
    short = cleaned.split(",")[0].strip()
    return short or cleaned or "here"


def _with_focus(areas, focus, pool):
    if focus is None or any(area.id == focus.id for area in areas):
        return list(areas)
    match = next((area for area in pool if area.id == focus.id), None)
    if match is None:
        return list(areas)
    return [match, *areas]


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def cached_geocode(query: str):
    return geocode_home(query)


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def cached_weather(area_ids: tuple[str, ...], catalog_stamp: float):
    """`catalog_stamp` is the config mtime, so an edit refreshes this cache."""
    del catalog_stamp
    catalog = {area.id: area for area in load_catalog()[0]}
    areas = [catalog[i] for i in area_ids if i in catalog]
    weeks = week_starts()
    climates, series = load_weekly_for_areas(areas, weeks)
    return weeks, climates, series


def _init_widget(key: str, value) -> None:
    if key not in st.session_state:
        st.session_state[key] = value


def _json_number(value: float) -> int | float:
    number = round(float(value), 5)
    if number.is_integer():
        return int(number)
    return number


def _month_names(months: list[int]) -> list[str]:
    return [MONTH_NAMES[month - 1] for month in months if 1 <= int(month) <= 12]


def _known_types(types: list[str]) -> tuple[list[str], list[str]]:
    known_names = {item.lower() for item in CLIMBING_TYPES}
    known = [item for item in types if item.lower() in known_names]
    custom = [item for item in types if item.lower() not in known_names]
    return known, custom


def _style_offset(choice: str, types: list[str], fallback: float) -> float:
    if choice == "Match the climbing type":
        return style_offset_for_types(types)
    mapped = COMFORT_OFFSET.get(choice)
    if mapped is None:
        return fallback
    return mapped


def _set_months(key: str, months: list[int]) -> None:
    st.session_state[key] = _month_names(months)


def _elev_value(value) -> int | None:
    if value is None or value == "":
        return None
    number = int(round(float(value)))
    return None if number <= 0 else number


def _pin_changed(previous: dict | None, area: dict) -> bool:
    if previous is None:
        return False
    if abs(float(previous.get("lat") or 0) - float(area["lat"])) > 1e-4:
        return True
    if abs(float(previous.get("lon") or 0) - float(area["lon"])) > 1e-4:
        return True
    return _elev_value(previous.get("elevation_m")) != _elev_value(area.get("elevation_m"))


def _save_list_settings() -> None:
    cfg, _warnings = read_user_config()
    if cfg.get("_invalid"):
        return
    cfg["catalog"] = CATALOG_LABELS.get(st.session_state.get("catalog_choice"), "merged")
    cfg["hidden_ids"] = list(st.session_state.get("hidden_area_ids") or [])
    save_user_config(cfg)


def _clear_replaced_weather(removed: dict) -> None:
    area_id = str(removed.get("id") or slugify(str(removed.get("name") or "")))
    if not area_id:
        return
    original = {area.id: area for area in load_builtin_areas()}.get(area_id)
    if original is None:
        clear_area_weather(area_id)
        return
    moved = (
        abs(original.lat - float(removed.get("lat") or original.lat)) > 1e-4
        or abs(original.lon - float(removed.get("lon") or original.lon)) > 1e-4
        or _elev_value(original.elevation_m) != _elev_value(removed.get("elevation_m"))
    )
    if moved:
        clear_area_weather(area_id)


def _remove_area(index: int) -> None:
    cfg, _warnings = read_user_config()
    if cfg.get("_invalid"):
        return
    removed = remove_user_area(cfg, index)
    if removed is None:
        return
    save_user_config(cfg)
    _clear_replaced_weather(removed)
    st.session_state["area_editor"] = "New area"


@st.dialog("Climbing areas", width="large", on_dismiss="rerun")
def areas_dialog(home_lat: float = ALBUQUERQUE[0], home_lon: float = ALBUQUERQUE[1]) -> None:
    cfg, warnings = read_user_config()
    for warning in warnings:
        st.warning(warning)
    if cfg.get("_invalid"):
        st.error("Fix data/user_config.json before adding areas. Nothing was changed.")
        return

    st.markdown(
        "Search for a place or click the map to drop a pin. "
        "Name the crag and mark the months when it is in season. "
        "Green weeks are daytime highs near the usual high in those months."
    )
    st.caption(f"Distances use **{cfg.get('home') or DEFAULT_HOME}**. Saved on this computer.")

    builtin = load_builtin_areas()
    names = {area.id: area.name for area in builtin}
    catalog_labels = list(CATALOG_LABELS)
    current_catalog = next(
        (label for label, value in CATALOG_LABELS.items() if value == cfg.get("catalog")),
        catalog_labels[0],
    )
    _init_widget("catalog_choice", current_catalog)
    _init_widget(
        "hidden_area_ids",
        [area_id for area_id in cfg.get("hidden_ids") or [] if area_id in names],
    )

    rows = list(cfg.get("areas") or [])
    if rows:
        st.subheader("Your areas")
        for index, row in enumerate(rows):
            label = str(row.get("name") or row.get("place") or f"Area {index + 1}")
            region = str(row.get("region") or "")
            left, right = st.columns([5, 1])
            left.markdown(f"**{label}**" + (f" · {region}" if region else ""))
            right.button("Remove", key=f"remove_area_{index}", on_click=_remove_area, args=(index,))

    st.subheader("Add or edit")
    option_rows: list[tuple[str, dict | None, int | None]] = [("New area", None, None)]
    for index, row in enumerate(rows):
        label = str(row.get("name") or row.get("place") or f"Area {index + 1}")
        suffix = row.get("id") or index
        option_rows.append((f"{label} ({suffix})", row, index))
    options = [label for label, _row, _index in option_rows]
    if st.session_state.get("area_editor") not in options:
        st.session_state["area_editor"] = "New area"
    choice = st.selectbox("Area", options, key="area_editor")
    _choice, selected, row_index = option_rows[options.index(choice)]
    existing = selected or {}
    prefix = "draft_new" if selected is None else f"draft_row_{row_index}"

    known, custom = _known_types([str(item) for item in existing.get("types") or []])
    if selected is None and not known:
        known = ["sport"]
    stored_offset = existing.get("style_offset_f")
    offset = style_offset_for_types(known + custom) if stored_offset is None else float(stored_offset)
    comfort = "Match the climbing type"
    if stored_offset is not None and abs(offset - style_offset_for_types(known + custom)) >= 1e-6:
        comfort = next(
            (
                label
                for label, value in COMFORT_OFFSET.items()
                if value is not None and abs(offset - value) < 1e-6
            ),
            f"Keep {offset:+.0f}°F",
        )
    comfort_options = list(COMFORT_OPTIONS)
    if comfort not in comfort_options:
        comfort_options.insert(0, comfort)

    _init_widget(f"{prefix}_name", str(existing.get("name") or ""))
    _init_widget(f"{prefix}_lat", float(existing.get("lat") or 0.0))
    _init_widget(f"{prefix}_lon", float(existing.get("lon") or 0.0))
    _init_widget(f"{prefix}_elev", int(existing.get("elevation_m") or 0))
    _init_widget(f"{prefix}_region", str(existing.get("region") or ""))
    _init_widget(f"{prefix}_state", str(existing.get("state") or ""))
    _init_widget(f"{prefix}_pinned", selected is not None)
    _init_widget(f"{prefix}_types", known)
    _init_widget(
        f"{prefix}_months",
        _month_names([int(month) for month in existing.get("peak_months") or []]),
    )
    _init_widget(f"{prefix}_comfort", comfort)
    _init_widget(f"{prefix}_rain", bool(existing.get("rain_sensitive", False)))

    st.text_input(
        "Search place",
        placeholder="Fontainebleau, or Red River Gorge",
        key="place_query",
    )
    if st.button("Search", key="place_search"):
        try:
            hits = search_places(str(st.session_state.get("place_query") or ""), count=5)
        except requests.RequestException:
            st.session_state["place_hits"] = []
            st.session_state["place_error"] = "Place search failed. Check the connection and try again."
        else:
            st.session_state["place_hits"] = [
                {
                    "name": hit.name,
                    "label": hit.label,
                    "lat": hit.lat,
                    "lon": hit.lon,
                    "elevation_m": hit.elevation_m,
                    "region": hit.region,
                    "state": hit.state,
                }
                for hit in hits
            ]
            st.session_state["place_error"] = (
                "" if hits else "No matches. Try a town, park, or crag name."
            )
    if st.session_state.get("place_error"):
        st.caption(st.session_state["place_error"])
    hits = list(st.session_state.get("place_hits") or [])
    if hits:
        labels = [str(hit["label"]) for hit in hits]
        if st.session_state.get("place_pick") not in labels:
            st.session_state["place_pick"] = labels[0]
        pick = st.radio("Matches", labels, key="place_pick")
        hit = hits[labels.index(pick)]
        if st.button("Use this place", key="use_place"):
            if not str(st.session_state.get(f"{prefix}_name") or "").strip():
                st.session_state[f"{prefix}_name"] = hit["name"]
            st.session_state[f"{prefix}_lat"] = float(hit["lat"])
            st.session_state[f"{prefix}_lon"] = float(hit["lon"])
            st.session_state[f"{prefix}_elev"] = int(hit["elevation_m"] or 0)
            st.session_state[f"{prefix}_region"] = hit["region"]
            st.session_state[f"{prefix}_state"] = hit["state"]
            st.session_state[f"{prefix}_pinned"] = True

    pinned_now = bool(st.session_state.get(f"{prefix}_pinned"))
    pin_lat = float(st.session_state.get(f"{prefix}_lat") or 0)
    pin_lon = float(st.session_state.get(f"{prefix}_lon") or 0)
    has_pin = pinned_now and not (pin_lat == 0.0 and pin_lon == 0.0)
    st.caption("Click the map to drop a pin. Pan across the US, or search for a place above.")
    if has_pin:
        clicked = render_pin_map(pin_lat, pin_lon, zoom=8, key=f"map_{prefix}_pin")
    else:
        clicked = render_pin_map(
            None,
            None,
            center_lat=float(home_lat),
            center_lon=float(home_lon),
            zoom=5,
            key=f"map_{prefix}_pick",
        )
    if clicked:
        st.session_state[f"{prefix}_lat"] = clicked[0]
        st.session_state[f"{prefix}_lon"] = clicked[1]
        st.session_state[f"{prefix}_pinned"] = True
        st.rerun(scope="fragment")

    st.text_input("Name", key=f"{prefix}_name")
    st.pills("Climbing type", CLIMBING_TYPES, selection_mode="multi", key=f"{prefix}_types")
    preset_cols = st.columns(len(SEASON_PRESETS))
    for column, (label, month_numbers) in zip(preset_cols, SEASON_PRESETS.items()):
        column.button(
            label,
            key=f"{prefix}_preset_{label}",
            on_click=_set_months,
            args=(f"{prefix}_months", month_numbers),
        )
    st.pills(
        "In-season months",
        MONTH_NAMES,
        selection_mode="multi",
        key=f"{prefix}_months",
        help="The target temperature is the usual daytime high in these months.",
    )
    st.selectbox(
        "Temperature target",
        comfort_options,
        key=f"{prefix}_comfort",
        help=(
            "Green is a daytime high near the usual high in the months you marked, plus this shift. "
            "Cooler fits friction bouldering. Warmer fits alpine rock. Much colder fits ice."
        ),
    )
    chosen_types = [str(item) for item in (st.session_state.get(f"{prefix}_types") or [])]
    shift = _style_offset(
        str(st.session_state.get(f"{prefix}_comfort") or ""),
        chosen_types + custom,
        offset,
    )
    st.caption(f"Target shift: {shift:+.0f}°F from the usual in-season high.")
    st.checkbox(
        "Rain shuts this down",
        key=f"{prefix}_rain",
        help="Saved with the area. The calendar still colors by temperature.",
    )
    with st.expander("Adjust the pin"):
        st.number_input(
            "Latitude",
            min_value=-90.0,
            max_value=90.0,
            step=0.001,
            format="%.5f",
            key=f"{prefix}_lat",
        )
        st.number_input(
            "Longitude",
            min_value=-180.0,
            max_value=180.0,
            step=0.001,
            format="%.5f",
            key=f"{prefix}_lon",
        )
        st.number_input(
            "Elevation (m)",
            min_value=0,
            max_value=9000,
            step=10,
            key=f"{prefix}_elev",
            help="0 lets the weather model choose the elevation for this pin.",
        )
        st.text_input("Region", key=f"{prefix}_region")

    with st.expander("Manage list"):
        st.radio(
            "Which areas to show",
            catalog_labels,
            key="catalog_choice",
            on_change=_save_list_settings,
            help="Only areas I add hides the built-in list. Use that outside the southern Rockies.",
        )
        if st.session_state.catalog_choice == catalog_labels[0]:
            st.multiselect(
                "Hide built-in areas",
                options=list(names),
                format_func=lambda area_id: names.get(area_id, area_id),
                key="hidden_area_ids",
                on_change=_save_list_settings,
            )

    if not st.button("Save area", type="primary", key="save_area"):
        return
    name = str(st.session_state.get(f"{prefix}_name") or "").strip()
    type_values = [str(item) for item in (st.session_state.get(f"{prefix}_types") or [])]
    month_labels = [str(item) for item in (st.session_state.get(f"{prefix}_months") or [])]
    month_numbers = [MONTH_NAMES.index(label) + 1 for label in month_labels if label in MONTH_NAMES]
    lat = float(st.session_state.get(f"{prefix}_lat") or 0)
    lon = float(st.session_state.get(f"{prefix}_lon") or 0)
    pinned = bool(st.session_state.get(f"{prefix}_pinned"))
    errors = []
    if not name:
        errors.append("Give the area a name.")
    if not type_values and not custom:
        errors.append("Choose at least one climbing type.")
    if not month_numbers:
        errors.append("Mark at least one in-season month. Shoulder is the usual rock season.")
    if not pinned and lat == 0 and lon == 0:
        errors.append("Search for the place, click the map, or enter a pin.")
    for message in errors:
        st.error(message)
    if errors:
        return
    elev = _elev_value(st.session_state.get(f"{prefix}_elev"))
    area = {
        "name": name,
        "region": str(st.session_state.get(f"{prefix}_region") or "").strip(),
        "state": str(st.session_state.get(f"{prefix}_state") or "").strip(),
        "lat": round(lat, 5),
        "lon": round(lon, 5),
        "elevation_m": elev,
        "types": type_values + custom,
        "peak_months": month_numbers,
        "style_offset_f": _json_number(
            _style_offset(
                str(st.session_state.get(f"{prefix}_comfort") or ""),
                type_values + custom,
                offset,
            )
        ),
        "rain_sensitive": bool(st.session_state.get(f"{prefix}_rain")),
    }
    fresh, _warnings = read_user_config()
    if selected is None:
        taken = {item.id for item in builtin}
        taken.update(str(row.get("id")) for row in (fresh.get("areas") or []) if row.get("id"))
        area["id"] = unique_id(name, taken)
        previous = None
    else:
        area["id"] = str(existing.get("id") or unique_id(name, set()))
        previous = existing
    if _pin_changed(previous, area):
        clear_area_weather(str(area["id"]))
    upsert_user_area(fresh, area, replace_index=row_index)
    save_user_config(fresh)
    if selected is None:
        for key in list(st.session_state.keys()):
            if str(key).startswith("draft_new"):
                del st.session_state[key]
    st.rerun()


def _hero() -> None:
    st.markdown(
        """
        <div class="hero">
          <div class="eyebrow">Climbing weather · Western US</div>
          <h1>When is the<br><em>rock</em><br>right?</h1>
          <p class="lede">Green weeks are in the pocket. Blue is cold. Rust is hot. Search a crag or a city to see the year.</p>
          <div class="scale" aria-hidden="true">
            <span style="background:#1e4a8c"></span>
            <span style="background:#2f74c4"></span>
            <span style="background:#4ade80"></span>
            <span style="background:#16a34a"></span>
            <span style="background:#d4e05c"></span>
            <span style="background:#d4a090"></span>
            <span style="background:#b85a45"></span>
          </div>
          <div class="scale-labels"><span>cold</span><span>right</span><span>hot</span></div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_welcome(catalog, warnings: list[str]) -> None:
    st.markdown(WELCOME_CSS, unsafe_allow_html=True)
    for warning in warnings:
        st.warning(warning)
    _hero()

    result = _mount_place_field(
        "welcome_place",
        catalog,
        label="Crag, city, or ZIP",
        placeholder="Red Rocks, Las Vegas, or 87102",
        button_label="Show the weather",
    )
    _handle_place_result(result)
    if st.session_state.welcome_error:
        st.markdown(
            f'<div class="form-error">{html.escape(st.session_state.welcome_error)}</div>',
            unsafe_allow_html=True,
        )

    st.pills(
        "Or start from a crag",
        [label for _area_id, label in FEATURED_AREAS],
        selection_mode="single",
        key="featured_chip",
        on_change=_featured_chosen,
    )
    with st.container(horizontal=True):
        st.button(
            "Browse the New Mexico calendar",
            type="tertiary",
            key="browse_nm",
            on_click=_browse_new_mexico,
        )
        add_area = st.button("Add a climbing area", type="tertiary", key="welcome_areas")
    if add_area:
        home_lat, home_lon = _map_home()
        areas_dialog(home_lat, home_lon)


def _week_label(day: date) -> str:
    return f"{day.strftime('%b')} {day.day}"


def _rank_week_index(n_weeks: int) -> int:
    return 1 if n_weeks > 1 else 0


def _render_picks(areas, scored, label: str) -> None:
    ranked = areas[:3]
    if not ranked:
        return
    sample = scored[ranked[0].id]
    cell = sample[_rank_week_index(len(sample))]
    st.markdown(
        f'<p class="picks-label">{html.escape(label)} · {_week_label(cell.week.week_start)}</p>',
        unsafe_allow_html=True,
    )
    columns = st.columns(len(ranked), gap="medium")
    for index, (column, area) in enumerate(zip(columns, ranked), start=1):
        week = scored[area.id][_rank_week_index(len(scored[area.id]))]
        color = BAND_COLOR.get(week.band, "#94a3b8")
        miles = f"{area.distance_mi:.0f} mi" if area.distance_mi is not None else "—"
        column.markdown(
            f"""
            <div class="pick">
              <div class="pick-index">{index:02d}</div>
              <div>
                <div class="pick-name">{html.escape(area.name)}</div>
                <div class="pick-meta"><span class="dot" style="background:{color}"></span>{html.escape(week.band.title())} · {week.week.high_f:.0f}° high · {miles}</div>
                <div class="pick-region">{html.escape(area.region)} · {html.escape(", ".join(area.types))}</div>
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def _render_add_prompt(coverage, lat: float, lon: float) -> None:
    if coverage.prompt_add == "loud":
        with st.container(border=True):
            st.subheader(coverage.headline)
            st.write(coverage.detail)
            if st.button(
                "Add a climbing area",
                type="primary",
                icon=":material/add_location:",
                key="add_loud",
            ):
                areas_dialog(lat, lon)
        return
    if coverage.prompt_add == "banner":
        with st.container(border=True):
            st.markdown(f"**{coverage.headline}** {coverage.detail}")
            if st.button(
                "Add a climbing area",
                icon=":material/add_location:",
                key="add_banner",
            ):
                areas_dialog(lat, lon)
        return
    if coverage.headline:
        st.info(f"{coverage.headline} {coverage.detail}")


_MOBILE_UA = re.compile(r"Mobi|iPhone|iPod", re.IGNORECASE)


def is_mobile_client() -> bool:
    """True when the browser looks like a phone, from the User-Agent header."""
    headers = getattr(st.context, "headers", None)
    user_agent = (headers.get("User-Agent", "") if headers else "") or ""
    return bool(_MOBILE_UA.search(user_agent))


def render_app(catalog, warnings: list[str]) -> None:
    st.markdown(APP_CSS, unsafe_allow_html=True)
    for warning in warnings:
        st.warning(warning)
    if st.session_state.get("sort_by") not in SORT_OPTIONS:
        # Also resets sessions that still hold a removed option such as "Closest".
        st.session_state.sort_by = DEFAULT_SORT

    home_query = str(st.session_state.get("home_query") or DEFAULT_HOME)
    lat, lon, home_label = _resolve_home(home_query)
    focus_id = st.session_state.get("focus_area_id")
    focus = next((area for area in catalog if area.id == focus_id), None) if focus_id else None
    place_name = focus.name if focus else _short_place(home_label)

    title_col, find_col, areas_col, filter_col = st.columns(
        [3.3, 2.2, 1.15, 1], vertical_alignment="bottom"
    )
    with title_col:
        if focus:
            st.caption("Climbing weather")
            st.title(focus.name)
        else:
            st.title(f"Climbing weather near {place_name}")
    with find_col:
        _app_find()
    add_clicked = False
    with areas_col:
        add_clicked = st.button(
            "Add area",
            icon=":material/add_location:",
            key="open_areas",
            width="stretch",
        )
    with filter_col:
        with st.popover("Filters", icon=":material/tune:", width="stretch"):
            home_query = st.text_input(
                "Home",
                key="home_query",
                help="Crag, city, street address, or US ZIP code.",
            )
            set_home(home_query)
            types = st.pills(
                "Climbing type",
                CLIMBING_TYPES,
                selection_mode="multi",
                default=["sport", "trad", "boulder"],
                key="type_filter",
            )
            search = st.text_input("Search areas", key="area_search")
    with title_col:
        if st.button("Change place", type="tertiary", key="change_place"):
            _seed_place_value("welcome_place", str(st.session_state.get("home_query") or ""))
            st.session_state.welcome_error = ""
            st.session_state.view = "welcome"
            st.rerun()

    if st.session_state.get("welcome_error"):
        st.error(st.session_state.welcome_error)

    if add_clicked:
        areas_dialog(lat, lon)
    if st.session_state.get("home_override") is None:
        if str(home_label).endswith("(fallback)"):
            st.warning(f'No place matched "{home_query}". Showing Albuquerque instead.')
        elif str(home_label).endswith("(offline)"):
            st.warning("Place search is offline. Showing Albuquerque until it responds.")

    distanced = attach_distances(catalog, lat, lon)
    max_distance = int(st.session_state.get("max_distance") or 400)
    types = list(types or [])
    search = str(search or "")
    nearby = [
        area
        for area in distanced
        if area.distance_mi is not None and area.distance_mi <= max_distance
    ]
    visible = filter_areas(nearby, types=types, search=search)
    visible = _with_focus(visible, focus, distanced)
    distances = [area.distance_mi for area in distanced if area.distance_mi is not None]
    nearest = min(distances) if distances else None
    place = place_name
    coverage = assess_coverage(
        len(nearby),
        len(visible),
        nearest,
        place=place,
        max_distance=max_distance,
    )

    type_label = ", ".join(types) if types else "all types"
    st.caption(
        f"From **{home_label}** · {len(nearby)} "
        f"{'area' if len(nearby) == 1 else 'areas'} within {max_distance} mi · "
        f"{type_label} · week columns start this week"
    )
    st.slider(
        "Max distance (miles)",
        min_value=50,
        max_value=1500,
        step=25,
        key="max_distance",
        help="Areas farther than this stay off the calendar.",
    )
    _render_add_prompt(coverage, lat, lon)

    if not coverage.show_chart:
        return

    areas = visible
    sort_by = st.segmented_control(
        "Sort",
        SORT_OPTIONS,
        key="sort_by",
        required=True,
        help=SORT_HELP,
    )
    if sort_by not in SORT_OPTIONS:
        sort_by = DEFAULT_SORT

    with st.spinner("Loading weather (forecast + climate normals)…"):
        weeks, climates, series = cached_weather(tuple(area.id for area in areas), catalog_stamp())

    scored = {
        area.id: score_weeks(area, climates[area.id], series[area.id])
        for area in areas
    }

    if sort_by == "Temperature":
        areas = sorted(areas, key=lambda area: (next_week_abs_index(scored[area.id]), area.name))
    elif sort_by == "Trip":
        areas = sorted(
            areas,
            key=lambda area: (
                optimal_plus_distance(
                    next_week_abs_index(scored[area.id]),
                    area.distance_mi,
                    ref_miles=float(max_distance),
                    distance_weight_sigma=0.5,
                ),
                area.name,
            ),
        )
    elif sort_by == "Near":
        areas = sorted(areas, key=lambda area: (area.distance_mi or 1e9, area.name))
    else:
        areas = sorted(areas, key=lambda area: area.name)

    if focus is not None:
        areas = [area for area in areas if area.id == focus.id] + [
            area for area in areas if area.id != focus.id
        ]
        if focus.id in scored:
            week = scored[focus.id][0]
            st.subheader(weather_answer(focus.name, week.week.high_f, week.band))

    if sort_by in {"Temperature", "Trip", "Near"}:
        if sort_by == "Trip":
            pick_label = "Best next week, drive included"
        elif sort_by == "Near":
            pick_label = "Closest areas"
        else:
            pick_label = "Best next week"
        _render_picks(areas, scored, pick_label)

    mobile = is_mobile_client()
    if mobile:
        # Phones get an HTML table: weeks across in landscape, and weeks down
        # the rows with areas across in portrait (switched by CSS orientation).
        st.html(
            build_mobile_table(
                areas,
                scored,
                weeks,
                mark_next_week=True,
            ),
        )
    else:
        st.plotly_chart(
            build_heatmap(
                areas,
                scored,
                weeks,
                palette=DEFAULT_PALETTE,
                mark_next_week=True,
            ),
            width="stretch",
        )
    if not mobile:
        st.markdown(source_legend())

    with st.expander("Area details"):
        rows = []
        for area in areas:
            climate = climates[area.id]
            abs_idx = next_week_abs_index(scored[area.id])
            rows.append(
                {
                    "Area": area.name,
                    "Region": area.region or area.state,
                    "Miles": area.distance_mi,
                    "Types": ", ".join(area.types),
                    "Season": area.peak_month_label,
                    "T_opt °F": round(climate.t_opt_f, 1),
                    "|σ| next week": round(abs_idx, 2),
                    "T_opt source": climate.source,
                }
            )
        st.dataframe(rows, width="stretch", hide_index=True)


@st.fragment
def _app_find() -> None:
    areas, _warnings = load_catalog()
    result = _mount_place_field(
        "app_place",
        areas,
        label="",
        placeholder="Red Rocks or Las Vegas",
        button_label="Show",
    )
    _handle_place_result(result)
    if st.session_state.get("welcome_error"):
        st.error(st.session_state.welcome_error)


def main() -> None:
    _init_state()
    _maybe_apply_browser_place()
    catalog, warnings = load_catalog()
    if st.session_state.view == "welcome":
        render_welcome(catalog, warnings)
    else:
        render_app(catalog, warnings)


if __name__ == "__main__":
    main()
