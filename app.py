from __future__ import annotations

import html
from datetime import date

import requests
import streamlit as st

from src.areas import (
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
from src.calendar import DEFAULT_PALETTE, build_heatmap, empty_figure, source_legend
from src.scoring import next_week_abs_index, optimal_plus_distance, score_weeks, season_curve_key
from src.weather import clear_area_weather, load_weekly_for_areas, week_starts

st.set_page_config(
    page_title="Climbing Weather Calendar",
    page_icon=":material/landscape:",
    layout="wide",
    initial_sidebar_state="collapsed",
)

SORT_OPTIONS = ["Closest", "Trip", "Season curve", "Near", "A–Z"]
SORT_HELP = (
    "Closest ranks by next week only. "
    "Trip uses next week, plus 0.5σ of penalty at the max-distance slider. "
    "Season curve lines up each area’s green band so cold and hot form pockets."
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
EXAMPLES = {
    "Albuquerque": "Albuquerque, NM",
    "Santa Fe": "Santa Fe, NM",
    "Boulder": "Boulder, CO",
    "87102": "87102",
}
SPOTLIGHT_IDS = (
    "sandia-mountains",
    "hueco-tanks",
    "indian-creek",
    "red-rocks",
    "yosemite-valley",
    "smith-rock",
)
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
  .st-key-go_where button, .st-key-go_calendar button {
    min-height: 3rem; border-radius: 12px; font-weight: 600;
  }
  .st-key-go_where button {
    background: #86efac; color: #052e16; border: 1px solid #86efac;
  }
  .st-key-go_where button:hover { background: #bbf7d0; color: #052e16; border-color: #bbf7d0; }
  .st-key-go_calendar button {
    background: #1e293b; color: #f8fafc; border: 1px solid rgba(248, 250, 252, 0.22);
  }
  .st-key-go_calendar button:hover { border-color: #f8fafc; color: #f8fafc; }
  .st-key-welcome_query input { font-size: 1.05rem; }
  div[data-testid="stForm"] { border: none; padding: 0; }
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
</style>
"""


def _init_state() -> None:
    cfg, _warnings = read_user_config()
    st.session_state.setdefault("view", "welcome")
    st.session_state.setdefault("intent", "calendar")
    st.session_state.setdefault("home_query", cfg.get("home") or DEFAULT_HOME)
    st.session_state.setdefault("welcome_query", "")
    st.session_state.setdefault("welcome_error", "")


def _apply_example() -> None:
    pick = st.session_state.get("welcome_example")
    if pick in EXAMPLES:
        st.session_state.welcome_query = EXAMPLES[pick]
        st.session_state.welcome_error = ""


def _browse_new_mexico() -> None:
    st.session_state.welcome_query = "Albuquerque, NM"
    st.session_state.home_query = "Albuquerque, NM"
    set_home("Albuquerque, NM")
    st.session_state.intent = "calendar"
    st.session_state.sort_by = "Season curve"
    st.session_state.welcome_error = ""
    st.session_state.view = "app"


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


def _enter(intent: str) -> None:
    query = st.session_state.get("welcome_query", "").strip()
    if not query:
        st.session_state.welcome_error = "Enter a city, street address, or ZIP code."
        return
    with st.spinner("Finding that place…"):
        place = resolve_place(query)
    if place.status == "offline":
        st.session_state.welcome_error = (
            "Place search is offline. Try again in a minute, or browse the New Mexico calendar."
        )
        return
    if place.status != "found":
        st.session_state.welcome_error = (
            f'No place matched "{query}". Try a city, a full street address, or a 5-digit ZIP.'
        )
        return
    st.session_state.welcome_error = ""
    st.session_state.home_query = query
    set_home(query)
    st.session_state.intent = intent
    st.session_state.sort_by = "Trip" if intent == "where" else "Season curve"
    st.session_state.view = "app"
    st.rerun()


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
def areas_dialog() -> None:
    cfg, warnings = read_user_config()
    for warning in warnings:
        st.warning(warning)
    if cfg.get("_invalid"):
        st.error("Fix data/user_config.json before adding areas. Nothing was changed.")
        return

    st.markdown(
        "The built-in list is the southern Rockies. For another region, set your home, "
        "then add the crags you climb. Search for the place, mark the in-season months, "
        "and choose how the temperature should feel. Green weeks are daytime highs near "
        "the usual high in those months."
    )
    st.caption(
        f"Distances use Home: **{cfg.get('home') or DEFAULT_HOME}**. "
        "Edits go to `data/user_config.json`. Field notes are in `data/user_config.example.json`."
    )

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
        errors.append("Search for the place and choose Use this place, or enter a pin.")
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


def _hero(area_count: int, scope: str) -> None:
    st.markdown(
        f"""
        <div class="hero">
          <div class="eyebrow">{html.escape(scope)} · {area_count} crags · 52 weeks</div>
          <h1>Climbing<br><em>Weather</em><br>Calendar</h1>
          <p class="lede">See when the rock is right. Enter a city, address, or ZIP, then ask where to climb, or open the year for your area.</p>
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
    cfg, _config_warnings = read_user_config()
    added = len(cfg.get("areas") or [])
    if cfg.get("catalog") == "mine":
        scope = "Your climbing areas"
    elif added:
        scope = "Western climbing areas, plus yours"
    else:
        scope = "Western climbing areas"
    by_id = {area.id: area.name for area in catalog}
    if cfg.get("catalog") == "mine":
        spotlight = " · ".join(area.name for area in catalog[:6]) or "No areas yet. Add the crags you climb."
    else:
        spotlight = " · ".join(by_id[i] for i in SPOTLIGHT_IDS if i in by_id)
    _hero(len(catalog), scope)

    with st.form("start", clear_on_submit=False, border=False):
        st.text_input(
            "Start from",
            key="welcome_query",
            placeholder="City, address, or ZIP",
            help="City, street address, or US ZIP code.",
        )
        error_slot = st.empty()
        where_col, year_col = st.columns(2, gap="large")
        with where_col:
            st.markdown(
                """
                <div class="choice where">
                  <div class="kicker">This week</div>
                  <h2>Where should I climb?</h2>
                  <p>Next week's weather, with a penalty for the longer drive. Better days nearby rise first.</p>
                </div>
                """,
                unsafe_allow_html=True,
            )
            where = st.form_submit_button(
                "Where should I climb?",
                type="primary",
                icon=":material/hiking:",
                key="go_where",
                width="stretch",
            )
        with year_col:
            st.markdown(
                """
                <div class="choice year">
                  <div class="kicker">Your area</div>
                  <h2>Calendar for your area</h2>
                  <p>A year of color for every crag in range. Green is in the pocket. Blue is cold. Rust is hot.</p>
                </div>
                """,
                unsafe_allow_html=True,
            )
            calendar = st.form_submit_button(
                "Open the calendar",
                type="secondary",
                icon=":material/calendar_month:",
                key="go_calendar",
                width="stretch",
            )
        if where:
            _enter("where")
        elif calendar:
            _enter("calendar")
        if st.session_state.welcome_error:
            error_slot.markdown(
                f'<div class="form-error">{html.escape(st.session_state.welcome_error)}</div>',
                unsafe_allow_html=True,
            )

    st.pills(
        "Try a start",
        list(EXAMPLES),
        selection_mode="single",
        key="welcome_example",
        on_change=_apply_example,
    )
    st.button(
        "Browse the New Mexico calendar",
        type="tertiary",
        key="browse_nm",
        on_click=_browse_new_mexico,
    )
    if st.button("Add a climbing area", type="tertiary", key="welcome_areas"):
        areas_dialog()
    st.markdown(
        f'<p class="coverage">{html.escape(spotlight)}</p>',
        unsafe_allow_html=True,
    )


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


def render_app(catalog, warnings: list[str]) -> None:
    st.markdown(APP_CSS, unsafe_allow_html=True)
    for warning in warnings:
        st.warning(warning)
    intent = st.session_state.get("intent", "calendar")
    if "sort_by" not in st.session_state:
        st.session_state.sort_by = "Trip" if intent == "where" else "Season curve"

    title_col, place_col, areas_col, filter_col = st.columns(
        [4.6, 1.35, 1, 1], vertical_alignment="bottom"
    )
    with title_col:
        st.title("Where should I climb?" if intent == "where" else "Climbing Weather Calendar")
    with place_col:
        if st.button("Change place", type="tertiary", key="change_place"):
            st.session_state.welcome_query = st.session_state.get("home_query", "")
            st.session_state.welcome_example = None
            st.session_state.welcome_error = ""
            st.session_state.view = "welcome"
            st.rerun()
    with areas_col:
        if st.button("Areas", icon=":material/add_location:", key="open_areas", width="stretch"):
            areas_dialog()
    with filter_col:
        with st.popover("Filters", icon=":material/tune:", width="stretch"):
            home_query = st.text_input(
                "Home",
                key="home_query",
                help="City, street address, or US ZIP code.",
            )
            set_home(home_query)
            max_distance = st.slider("Max distance (miles)", 50, 1500, 400, 25)
            types = st.pills(
                "Climbing type",
                CLIMBING_TYPES,
                selection_mode="multi",
                default=["sport", "trad", "boulder"],
            )
            search = st.text_input("Search areas")

    types = list(types or [])
    lat, lon, home_label = cached_geocode(home_query)
    if home_label.endswith("(fallback)"):
        st.warning(f'No place matched "{home_query}". Showing Albuquerque instead.')
    elif home_label.endswith("(offline)"):
        st.warning("Place search is offline. Showing Albuquerque until it responds.")

    areas = attach_distances(catalog, lat, lon)
    areas = filter_areas(
        areas,
        types=types,
        max_distance_mi=float(max_distance),
        search=search,
    )

    n = len(areas)
    type_label = ", ".join(types) if types else "all types"
    st.caption(
        f"From **{home_label}** · {n} {'area' if n == 1 else 'areas'} within {max_distance} mi · "
        f"{type_label} · 52 weeks starting this week"
    )

    sort_by = st.segmented_control(
        "Sort",
        SORT_OPTIONS,
        key="sort_by",
        required=True,
        help=SORT_HELP,
    )
    sort_by = sort_by or "Closest"

    if not areas:
        st.plotly_chart(
            empty_figure(
                "No areas match these filters. Raise the distance, change the climbing type, or add a crag with Areas.",
            ),
            width="stretch",
        )
        return

    with st.spinner("Loading weather (forecast + climate normals)…"):
        weeks, climates, series = cached_weather(tuple(a.id for a in areas), catalog_stamp())

    scored = {
        area.id: score_weeks(area, climates[area.id], series[area.id])
        for area in areas
    }

    if sort_by == "Closest":
        areas = sorted(areas, key=lambda a: (next_week_abs_index(scored[a.id]), a.name))
    elif sort_by == "Trip":
        areas = sorted(
            areas,
            key=lambda a: (
                optimal_plus_distance(
                    next_week_abs_index(scored[a.id]),
                    a.distance_mi,
                    ref_miles=float(max_distance),
                    distance_weight_sigma=0.5,
                ),
                a.name,
            ),
        )
    elif sort_by == "Season curve":
        areas = sorted(
            areas,
            key=lambda a: (-season_curve_key(scored[a.id]), a.name),
        )
    elif sort_by == "Near":
        areas = sorted(areas, key=lambda a: (a.distance_mi or 1e9, a.name))
    else:
        areas = sorted(areas, key=lambda a: a.name)

    if intent == "where" and sort_by in {"Closest", "Trip"}:
        label = "Best next week, drive included" if sort_by == "Trip" else "Best next week"
        _render_picks(areas, scored, label)

    st.plotly_chart(
        build_heatmap(areas, scored, weeks, palette=DEFAULT_PALETTE),
        width="stretch",
    )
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


def main() -> None:
    _init_state()
    catalog, warnings = load_catalog()
    if st.session_state.view == "welcome":
        render_welcome(catalog, warnings)
    else:
        render_app(catalog, warnings)


if __name__ == "__main__":
    main()
