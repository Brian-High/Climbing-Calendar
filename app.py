from __future__ import annotations

import html
from datetime import date

import streamlit as st

from src.areas import (
    CLIMBING_TYPES,
    DEFAULT_HOME,
    RING_LABELS,
    attach_distances,
    filter_areas,
    geocode_home,
    load_areas,
    resolve_place,
)
from src.calendar import DEFAULT_PALETTE, build_heatmap, empty_figure, source_legend
from src.scoring import next_week_abs_index, optimal_plus_distance, score_weeks, season_curve_key
from src.weather import load_weekly_for_areas, week_starts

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
    st.session_state.setdefault("view", "welcome")
    st.session_state.setdefault("intent", "calendar")
    st.session_state.setdefault("home_query", DEFAULT_HOME)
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
    st.session_state.intent = "calendar"
    st.session_state.sort_by = "Season curve"
    st.session_state.welcome_error = ""
    st.session_state.view = "app"


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def cached_geocode(query: str):
    return geocode_home(query)


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def cached_weather(area_ids: tuple[str, ...]):
    catalog = {a.id: a for a in load_areas()}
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
    st.session_state.intent = intent
    st.session_state.sort_by = "Trip" if intent == "where" else "Season curve"
    st.session_state.view = "app"
    st.rerun()


def _hero(area_count: int) -> None:
    st.markdown(
        f"""
        <div class="hero">
          <div class="eyebrow">Western climbing areas · {area_count} crags · 52 weeks</div>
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


def render_welcome(catalog) -> None:
    st.markdown(WELCOME_CSS, unsafe_allow_html=True)
    by_id = {area.id: area.name for area in catalog}
    spotlight = " · ".join(by_id[i] for i in SPOTLIGHT_IDS if i in by_id)
    _hero(len(catalog))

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


def render_app() -> None:
    st.markdown(APP_CSS, unsafe_allow_html=True)
    catalog = load_areas()
    intent = st.session_state.get("intent", "calendar")
    if "sort_by" not in st.session_state:
        st.session_state.sort_by = "Trip" if intent == "where" else "Season curve"

    title_col, place_col, filter_col = st.columns([5.4, 1.35, 1], vertical_alignment="bottom")
    with title_col:
        st.title("Where should I climb?" if intent == "where" else "Climbing Weather Calendar")
    with place_col:
        if st.button("Change place", type="tertiary", key="change_place"):
            st.session_state.welcome_query = st.session_state.get("home_query", "")
            st.session_state.welcome_example = None
            st.session_state.welcome_error = ""
            st.session_state.view = "welcome"
            st.rerun()
    with filter_col:
        with st.popover("Filters", icon=":material/tune:", width="stretch"):
            home_query = st.text_input(
                "Home",
                key="home_query",
                help="City, street address, or US ZIP code.",
            )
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
                "No areas match these filters. Raise the distance or add a climbing type.",
            ),
            width="stretch",
        )
        return

    with st.spinner("Loading weather (forecast + climate normals)…"):
        weeks, climates, series = cached_weather(tuple(a.id for a in areas))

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
                    "Group": RING_LABELS[area.ring],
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
    if st.session_state.view == "welcome":
        render_welcome(load_areas())
    else:
        render_app()


if __name__ == "__main__":
    main()
