"""US map for dropping a climbing-area pin."""

from __future__ import annotations

import folium

US_CENTER = (39.8, -98.6)


def click_move(
    lat: float | None,
    lon: float | None,
    clicked: dict | None,
) -> tuple[float, float] | None:
    """Return a new pin when the map click is not already the current pin."""
    if not clicked or "lat" not in clicked or "lng" not in clicked:
        return None
    new_lat = round(float(clicked["lat"]), 5)
    new_lon = round(float(clicked["lng"]), 5)
    if lat is not None and lon is not None:
        if abs(new_lat - float(lat)) <= 1e-4 and abs(new_lon - float(lon)) <= 1e-4:
            return None
    return new_lat, new_lon


def build_pin_map(
    lat: float | None,
    lon: float | None,
    *,
    center_lat: float = US_CENTER[0],
    center_lon: float = US_CENTER[1],
    zoom: int = 4,
) -> folium.Map:
    """OSM map. A pin is drawn only when lat and lon are set.

    No max bounds, so the visitor can pan to Alaska and Hawaii.
    """
    if lat is not None and lon is not None:
        center = [lat, lon]
        zoom_here = zoom
    else:
        center = [center_lat, center_lon]
        zoom_here = zoom
    canvas = folium.Map(location=center, zoom_start=zoom_here, tiles="OpenStreetMap")
    if lat is not None and lon is not None:
        folium.Marker([lat, lon], tooltip="Crag").add_to(canvas)
    return canvas


def render_pin_map(
    lat: float | None,
    lon: float | None,
    *,
    center_lat: float = US_CENTER[0],
    center_lon: float = US_CENTER[1],
    zoom: int = 4,
    height: int = 440,
    key: str = "area_pin_map",
) -> tuple[float, float] | None:
    """Draw the map and return a clicked pin, or None if the click did not move it."""
    import streamlit as st
    from streamlit_folium import st_folium

    canvas = build_pin_map(
        lat,
        lon,
        center_lat=center_lat,
        center_lon=center_lon,
        zoom=zoom,
    )
    # streamlit-folium still uses this flag to fill the dialog. Core Streamlit
    # widgets use width="stretch" instead.
    out = st_folium(
        canvas,
        height=height,
        returned_objects=["last_clicked"],
        key=key,
        use_container_width=True,
    )
    clicked = None if not out else out.get("last_clicked")
    return click_move(lat, lon, clicked)
