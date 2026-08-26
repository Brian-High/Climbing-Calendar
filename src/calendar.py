from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from src.areas import Area
from src.scoring import ScoredWeek
from src.weather import WeekWeather

DEFAULT_PALETTE = "Yellow-green"

YELLOW_GREEN = [
    [0.00, "#1e4a8c"],
    [0.14, "#2f74c4"],
    [0.28, "#4ade80"],
    [0.50, "#16a34a"],
    [0.62, "#86efac"],
    [0.74, "#d4e05c"],
    [0.88, "#d4a090"],
    [1.00, "#b85a45"],
]


def _fmt(day: date) -> str:
    return f"{day.strftime('%b')} {day.day}"


def _week_tick(start: date, index: int) -> str:
    if index == 0 or start.day <= 7:
        return _fmt(start)
    return str(start.day)


def _month_changes(weeks: list[date]) -> list[tuple[int, str]]:
    marks = []
    last = None
    for i, w in enumerate(weeks):
        key = (w.year, w.month)
        if key != last:
            marks.append((i, w.strftime("%b")))
            last = key
    return marks


def _source_row(series: list[list[ScoredWeek]]) -> list[float]:
    order = {"forecast": 2.0, "seasonal": 1.0, "climate": 0.0, "synthetic": 0.0}
    n = len(series[0]) if series else 0
    values = []
    for col in range(n):
        counts: dict[str, int] = {}
        for row in series:
            src = row[col].week.source
            counts[src] = counts.get(src, 0) + 1
        src = max(counts, key=counts.get)
        values.append(order.get(src, 0.0))
    return values


def _z_and_colorbar(palette: str, scored: dict[str, list[ScoredWeek]], areas: list[Area], n_weeks: int):
    z = np.zeros((len(areas), n_weeks))
    for i, area in enumerate(areas):
        for j, cell in enumerate(scored[area.id]):
            z[i, j] = cell.temp_index
    scale = YELLOW_GREEN
    return z, scale, -2, 2, dict(
        title=dict(text="vs optimal"),
        len=0.72,
        y=0.58,
        tickvals=[-2, -1, 0, 1, 2],
        ticktext=["cold", "cool", "right", "warm", "hot"],
    )


def build_heatmap(
    areas: list[Area],
    scored: dict[str, list[ScoredWeek]],
    weeks: list[date],
    palette: str = DEFAULT_PALETTE,
) -> go.Figure:
    names = [a.name for a in areas]
    custom = []
    for area in areas:
        row_custom = []
        for cell in scored[area.id]:
            w = cell.week
            vs = "colder" if cell.temp_index < 0 else "warmer"
            row_custom.append(
                [
                    _fmt(w.week_start),
                    f"{w.high_f:.0f}",
                    f"{w.low_f:.0f}",
                    f"{w.precip_in:.2f}",
                    w.source,
                    f"{cell.t_opt_f:.0f}",
                    f"{cell.sigma_f:.0f}",
                    area.peak_month_label,
                    area.region,
                    f"{area.distance_mi:.0f}" if area.distance_mi is not None else "—",
                    f"{abs(cell.temp_index):.1f}σ {vs}",
                    cell.band.title(),
                ]
            )
        custom.append(row_custom)

    z, colorscale, zmin, zmax, colorbar = _z_and_colorbar(palette, scored, areas, len(weeks))
    x_labels = [_week_tick(w, i) for i, w in enumerate(weeks)]
    fig = make_subplots(
        rows=2,
        cols=1,
        row_heights=[0.94, 0.06],
        shared_xaxes=True,
        vertical_spacing=0.02,
    )

    heat_kwargs = dict(
        z=z,
        x=list(range(len(weeks))),
        y=names,
        colorscale=colorscale,
        zmin=zmin,
        zmax=zmax,
        customdata=custom,
        hovertemplate=(
            "<b>%{y}</b> · week of %{customdata[0]}<br>"
            "%{customdata[8]} · %{customdata[9]} mi<br>"
            "High %{customdata[1]}°F  Low %{customdata[2]}°F<br>"
            "Precip %{customdata[3]} in<br>"
            "%{customdata[11]} · %{customdata[10]} than %{customdata[5]}°F optimal<br>"
            "T_opt from typical %{customdata[7]} daytime highs<br>"
            "Source: %{customdata[4]}"
            "<extra></extra>"
        ),
        colorbar=colorbar,
        xgap=0,
        ygap=1.5,
    )
    heat_kwargs["zmid"] = 0
    fig.add_trace(go.Heatmap(**heat_kwargs), row=1, col=1)

    source_vals = _source_row([scored[a.id] for a in areas]) if areas else []
    fig.add_trace(
        go.Heatmap(
            z=[source_vals],
            x=list(range(len(weeks))),
            y=["source"],
            colorscale=[
                [0.0, "#64748b"],
                [0.5, "#38bdf8"],
                [1.0, "#f59e0b"],
            ],
            zmin=0,
            zmax=2,
            showscale=False,
            hovertemplate="Data source band<extra></extra>",
            xgap=0,
        ),
        row=2,
        col=1,
    )

    fig.update_xaxes(
        tickmode="array",
        tickvals=list(range(len(weeks))),
        ticktext=x_labels,
        tickangle=0,
        side="top",
        ticks="outside",
        tickfont=dict(size=10, color="#cbd5e1"),
        row=1,
        col=1,
    )
    fig.update_xaxes(visible=False, row=2, col=1)
    fig.update_yaxes(
        autorange="reversed",
        tickfont=dict(size=12, color="#e5e7eb"),
        ticksuffix="  ",
        row=1,
        col=1,
    )
    fig.update_yaxes(visible=False, row=2, col=1)

    annotations = []
    for idx, label in _month_changes(weeks):
        annotations.append(
            dict(
                x=idx,
                y=1.08,
                xref="x",
                yref="paper",
                text=f"<b>{label}</b>",
                showarrow=False,
                font=dict(size=12, color="#e5e7eb"),
                xanchor="left",
            )
        )

    monday = weeks[0] if weeks else date.today()
    end = _fmt(weeks[-1] + timedelta(days=6)) if weeks else ""
    fig.update_layout(
        title=dict(
            text=f"Climbing weather · week of {_fmt(monday)} → {end}",
            x=0.01,
            xanchor="left",
            font=dict(size=18, color="#f8fafc"),
        ),
        annotations=annotations,
        margin=dict(l=150, r=40, t=90, b=40),
        height=max(420, 90 + 28 * len(areas) + 50),
        plot_bgcolor="#111827",
        paper_bgcolor="#111827",
        font=dict(family="Inter, system-ui, sans-serif", color="#e5e7eb"),
    )
    fig.add_vline(
        x=-0.5,
        line_width=2,
        line_color="#f43f5e",
        row=1,
        col=1,
    )
    return fig


def empty_figure(message: str) -> go.Figure:
    fig = go.Figure()
    fig.add_annotation(
        text=message,
        xref="paper",
        yref="paper",
        x=0.5,
        y=0.5,
        showarrow=False,
        font=dict(size=16, color="#cbd5e1"),
    )
    fig.update_layout(
        xaxis=dict(visible=False),
        yaxis=dict(visible=False),
        height=360,
        paper_bgcolor="#111827",
        plot_bgcolor="#111827",
    )
    return fig


def source_legend(palette: str = DEFAULT_PALETTE) -> str:
    return (
        "Blue cold → green right → yellow-green → muted rust hot, centered on that area’s optimal. "
        "Color is temperature only. "
        "Bottom strip: amber = 16-day forecast, sky = seasonal, gray = climate normal."
    )
