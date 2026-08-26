from __future__ import annotations

import streamlit as st

from src.areas import (
    CLIMBING_TYPES,
    DEFAULT_HOME,
    RING_LABELS,
    attach_distances,
    filter_areas,
    geocode_home,
    load_areas,
)
from src.calendar import DEFAULT_PALETTE, build_heatmap, empty_figure, source_legend
from src.scoring import next_week_abs_index, optimal_plus_distance, score_weeks
from src.weather import load_weekly_for_areas, week_starts

st.set_page_config(
    page_title="Climbing Weather Calendar",
    page_icon="🧗",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
      .stApp { background-color: #0f172a; }
      .block-container { padding-top: 1.2rem; }
      h1, h2, h3, p, label, .stMarkdown { color: #e5e7eb; }
      div[data-testid="stCaptionContainer"] { color: #94a3b8; }
    </style>
    """,
    unsafe_allow_html=True,
)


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


def main() -> None:
    catalog = load_areas()

    with st.sidebar:
        st.header("Filters")
        home_query = st.text_input("Home", value=DEFAULT_HOME)
        max_distance = st.slider("Max distance (miles)", 50, 1500, 400, 25)
        default_types = ["sport", "trad", "boulder"]
        types = st.multiselect("Climbing type", CLIMBING_TYPES, default=default_types)
        search = st.text_input("Search areas")
        sort_by = st.radio(
            "Sort",
            ["Closest to optimal", "Optimal + distance", "Nearest", "Name"],
            index=0,
        )
        st.caption(
            "Closest to optimal ranks by next week only. "
            "Optimal + distance uses next week, plus 0.5σ of penalty at the max-distance slider."
        )

    lat, lon, home_label = cached_geocode(home_query)
    areas = attach_distances(catalog, lat, lon)
    areas = filter_areas(
        areas,
        types=types,
        max_distance_mi=float(max_distance),
        search=search,
    )

    st.title("Climbing Weather Calendar")
    n = len(areas)
    st.caption(
        f"From **{home_label}** · {n} {'area' if n == 1 else 'areas'} within {max_distance} mi · "
        "52 weeks starting this week"
    )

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

    if sort_by == "Closest to optimal":
        areas = sorted(areas, key=lambda a: (next_week_abs_index(scored[a.id]), a.name))
    elif sort_by == "Optimal + distance":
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
    elif sort_by == "Nearest":
        areas = sorted(areas, key=lambda a: (a.distance_mi or 1e9, a.name))
    else:
        areas = sorted(areas, key=lambda a: a.name)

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


if __name__ == "__main__":
    main()
