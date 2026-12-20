from __future__ import annotations

import html
from datetime import date, timedelta
from itertools import pairwise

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


# Time-range presets for the calendar, in weeks. The full year is 52 weeks.
RANGE_PRESETS: dict[str, int] = {
    "8 weeks": 8,
    "12 weeks": 12,
    "6 months": 26,
    "Full year": 52,
}
DEFAULT_RANGE = "12 weeks"
FULL_YEAR_WEEKS = 52


def preset_weeks(label: str | None) -> int:
    return RANGE_PRESETS.get(label or "", RANGE_PRESETS[DEFAULT_RANGE])


def clamp_offset(offset: int, span: int, total: int) -> int:
    """Keep a window of span weeks inside total weeks."""
    return max(0, min(int(offset), max(0, total - span)))


def page_step(span: int) -> int:
    """Move by most of the window, keeping one week of overlap for context."""
    return max(1, span - 1) if span < FULL_YEAR_WEEKS else span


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
    mark_next_week: bool = True,
) -> go.Figure:
    """Build the calendar heatmap.

    mark_next_week draws the red line at the left edge, which only makes
    sense when the window starts at the current week.
    """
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
    if mark_next_week:
        fig.add_vline(
            x=-0.5,
            line_width=2,
            line_color="#f43f5e",
            row=1,
            col=1,
        )
    return fig


SOURCE_COLORS = {2.0: "#f59e0b", 1.0: "#38bdf8", 0.0: "#64748b"}


def _hex_to_rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    r, g, b = (int(value[i : i + 2], 16) for i in (0, 2, 4))
    return r, g, b


def scale_color(value: float, zmin: float = -2, zmax: float = 2, scale=None) -> str:
    """Color for a temperature index, matching the Plotly colorscale."""
    scale = scale or YELLOW_GREEN
    t = (max(zmin, min(zmax, float(value))) - zmin) / (zmax - zmin)
    for (p0, c0), (p1, c1) in pairwise(scale):
        if t <= p1:
            f = 0.0 if p1 == p0 else (t - p0) / (p1 - p0)
            a, b = _hex_to_rgb(c0), _hex_to_rgb(c1)
            return "#" + "".join(f"{round(x + (y - x) * f):02x}" for x, y in zip(a, b))
    return scale[-1][1]


def _cell_tip(area: Area, cell: ScoredWeek) -> str:
    """Details for one cell, matching the Plotly hover text."""
    w = cell.week
    vs = "colder" if cell.temp_index < 0 else "warmer"
    miles = f"{area.distance_mi:.0f} mi" if area.distance_mi is not None else ""
    return (
        f"{area.name} · week of {_fmt(w.week_start)}\n"
        f"High {w.high_f:.0f}°F  Low {w.low_f:.0f}°F\n"
        f"Precip {w.precip_in:.2f} in\n"
        f"{cell.band.title()} · {abs(cell.temp_index):.1f}σ {vs} than {cell.t_opt_f:.0f}°F optimal"
        + (f"\n{miles}" if miles else "")
    )


def build_mobile_table(
    areas: list[Area],
    scored: dict[str, list[ScoredWeek]],
    weeks: list[date],
    mark_next_week: bool = True,
) -> str:
    """Phone calendar as an HTML table.

    The area-name column stays pinned while the weeks scroll sideways, and the
    week columns keep a readable width at any range. Tap or hover a cell for
    the same details as the Plotly tooltip.
    """
    n = len(weeks)
    min_width = 124 + 20 * n if n > 12 else 0
    parts = [
        "<style>",
        (
            ".cc-wrap{background:#111827;border-radius:10px;padding:10px 6px 8px;"
            "font-family:Outfit,Inter,system-ui,sans-serif;color:#e5e7eb;margin-bottom:0.5rem}"
        ),
        ".cc-title{font-size:14px;font-weight:600;color:#f8fafc;padding:0 4px 6px}",
        ".cc-scroll{overflow-x:auto;-webkit-overflow-scrolling:touch}",
        (
            f".cc-table{{border-collapse:separate;border-spacing:0;width:100%;min-width:{min_width}px;"
            "table-layout:fixed;font-size:11px}"
        ),
        ".cc-table th,.cc-table td{padding:0;font-weight:400}",
        (
            ".cc-table .cc-name{position:sticky;left:0;z-index:2;background:#111827;width:124px;"
            "min-width:124px;max-width:124px;text-align:right;padding-right:6px;color:#e5e7eb;"
            "font-size:11px;line-height:1.1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}"
        ),
        (
            ".cc-table thead th{color:#e5e7eb;font-size:11px;text-align:left;padding:2px 0 2px 2px;"
            "white-space:nowrap;overflow:visible}"
        ),
        ".cc-table thead th:last-child{overflow:hidden}",
        ".cc-table thead th.cc-name{z-index:3}",
        ".cc-table thead tr.cc-dates th{color:#cbd5e1;font-size:10px;text-align:center;padding:0 0 3px;overflow:hidden}",
        ".cc-cell{height:24px;border-bottom:1.5px solid #111827}",
        ".cc-start .cc-cell{border-left:2px solid #f43f5e}",
        ".cc-src{height:9px}",
        (
            ".cc-legend{display:flex;align-items:center;gap:6px;justify-content:center;"
            "font-size:10px;color:#cbd5e1;margin-top:8px}"
        ),
        ".cc-bar{height:9px;width:55%;border-radius:99px;background:linear-gradient(90deg,"
        + ",".join(c for _p, c in YELLOW_GREEN)
        + ")}",
        ".cc-keys{display:flex;gap:10px;justify-content:center;font-size:10px;color:#94a3b8;margin-top:4px}",
        ".cc-dot{display:inline-block;width:8px;height:8px;border-radius:2px;margin-right:3px}",
        "</style>",
        '<div class="cc-wrap">',
    ]
    parts.extend(_orientation_style())
    if weeks:
        end = _fmt(weeks[-1] + timedelta(days=6))
        parts.append(
            f'<div class="cc-title">Week of {html.escape(_fmt(weeks[0]))} → {html.escape(end)}</div>'
        )
    # Landscape keeps areas as rows and weeks as columns.
    parts.append('<div class="cc-land"><div class="cc-scroll"><table class="cc-table">')
    parts.append('<colgroup><col style="width:124px">' + "<col>" * n + "</colgroup>")

    months = dict(_month_changes(weeks))
    parts.append('<thead><tr><th class="cc-name"></th>')
    for i in range(n):
        label = months.get(i)
        parts.append(f"<th>{'<b>' + html.escape(label) + '</b>' if label else ''}</th>")
    parts.append('</tr><tr class="cc-dates"><th class="cc-name"></th>')
    # Day numbers only; the month row above carries the month names.
    ticks = [str(w.day) for w in weeks]
    step = 2 if n > 8 else 1
    for i in range(n):
        parts.append(f"<th>{html.escape(ticks[i]) if i % step == 0 else ''}</th>")
    parts.append("</tr></thead><tbody>")

    start_class = ' class="cc-start"' if mark_next_week else ""
    for area in areas:
        parts.append(f'<tr><th class="cc-name" title="{html.escape(area.name)}">{html.escape(area.name)}</th>')
        for cell in scored[area.id]:
            tip = _cell_tip(area, cell)
            color = scale_color(cell.temp_index)
            parts.append(
                f'<td{start_class} title="{html.escape(tip)}">'
                f'<div class="cc-cell" style="background:{color}"></div></td>'
            )
            start_class = ""
        parts.append("</tr>")

    if areas and n:
        sources = _source_row([scored[a.id] for a in areas])
        parts.append('<tr><th class="cc-name"></th>')
        for v in sources:
            parts.append(
                f'<td title="Data source"><div class="cc-src" style="background:{SOURCE_COLORS.get(v, "#64748b")}"></div></td>'
            )
        parts.append("</tr>")
    parts.append("</tbody></table></div>")
    if n > 12:
        parts.append('<div class="cc-hint">Swipe sideways to see every week.</div>')
    parts.append("</div>")
    # Portrait flips the axes: weeks run down the rows, areas across the columns.
    parts.append(build_mobile_portrait_table(areas, scored, weeks, mark_next_week))
    parts.append(
        '<div class="cc-legend"><span>cold</span><span class="cc-bar"></span><span>hot</span></div>'
    )
    parts.append(
        '<div class="cc-keys">'
        '<span><span class="cc-dot" style="background:#f59e0b"></span>16-day forecast</span>'
        '<span><span class="cc-dot" style="background:#38bdf8"></span>seasonal</span>'
        '<span><span class="cc-dot" style="background:#64748b"></span>climate normal</span>'
        "</div></div>"
    )
    return "".join(parts)


# Portrait phones: the week column is narrow and each area column stays wide
# enough for its name to wrap into a few short lines and for easy tapping.
PORTRAIT_WEEK_COL = 70
PORTRAIT_AREA_MIN = 56


def _orientation_style() -> list[str]:
    """Show the flipped table on phones held upright, the wide one sideways."""
    return [
        "<style>",
        ".cc-port{display:none}",
        "@media (orientation: portrait){.cc-land{display:none}.cc-port{display:block}}",
        ".cc-hint{font-size:10px;color:#94a3b8;text-align:center;margin-top:4px}",
        # Scrolling inside this box (instead of the page) keeps the sticky area
        # header working; short ranges still fit without an inner scrollbar.
        (
            ".cc-pscroll{overflow:auto;-webkit-overflow-scrolling:touch;"
            "max-height:calc(100vh - 110px);max-height:calc(100svh - 110px)}"
        ),
        (
            ".cc-ptable{border-collapse:separate;border-spacing:0;width:100%;"
            "table-layout:fixed;font-size:11px}"
        ),
        ".cc-ptable th,.cc-ptable td{padding:0;font-weight:400}",
        (
            f".cc-ptable .cc-pweek{{position:sticky;left:0;z-index:2;background:#111827;"
            f"width:{PORTRAIT_WEEK_COL}px;min-width:{PORTRAIT_WEEK_COL}px;max-width:{PORTRAIT_WEEK_COL}px;"
            "text-align:right;padding-right:6px;color:#cbd5e1;font-size:11px;white-space:nowrap}"
        ),
        (
            ".cc-ptable thead th{position:sticky;top:0;z-index:3;background:#111827;"
            "color:#e5e7eb;font-size:10px;line-height:1.15;text-align:center;vertical-align:bottom;"
            "padding:2px 3px 5px;overflow-wrap:anywhere;hyphens:auto}"
        ),
        ".cc-ptable thead th.cc-pweek{z-index:4}",
        ".cc-pdot{display:inline-block;width:7px;height:7px;border-radius:2px;margin-right:4px}",
        ".cc-pcell{height:28px;border-bottom:1.5px solid #111827;border-right:1.5px solid #111827}",
        ".cc-pstart .cc-pweek{box-shadow:inset -3px 0 0 #f43f5e;color:#f8fafc;font-weight:600}",
        ".cc-pstart .cc-pcell{border-top:2px solid #f43f5e}",
        ".cc-pmonth .cc-pcell,.cc-pmonth .cc-pweek{border-top:1px solid #334155}",
        "</style>",
    ]


def build_mobile_portrait_table(
    areas: list[Area],
    scored: dict[str, list[ScoredWeek]],
    weeks: list[date],
    mark_next_week: bool = True,
) -> str:
    """Phone calendar flipped for portrait: weeks as rows, areas as columns.

    The week column (date plus a data-source dot) stays pinned on the left and
    the area names stay pinned at the top while the areas scroll sideways.
    Cells carry the same title details as the landscape table.
    """
    n_areas = len(areas)
    min_width = PORTRAIT_WEEK_COL + PORTRAIT_AREA_MIN * n_areas
    parts = ['<div class="cc-port"><div class="cc-pscroll">']
    parts.append(f'<table class="cc-ptable" style="min-width:{min_width}px">')
    parts.append(
        f'<colgroup><col style="width:{PORTRAIT_WEEK_COL}px">' + "<col>" * n_areas + "</colgroup>"
    )
    parts.append('<thead><tr><th class="cc-pweek"></th>')
    for area in areas:
        name = html.escape(area.name)
        parts.append(f'<th title="{name}">{name}</th>')
    parts.append("</tr></thead><tbody>")

    sources = _source_row([scored[a.id] for a in areas]) if areas and weeks else []
    months = dict(_month_changes(weeks))
    for j, week in enumerate(weeks):
        classes = []
        if j == 0 and mark_next_week:
            classes.append("cc-pstart")
        if j > 0 and j in months:
            classes.append("cc-pmonth")
        row_attr = f' class="{" ".join(classes)}"' if classes else ""
        label = html.escape(_fmt(week))
        dot = ""
        if sources:
            color = SOURCE_COLORS.get(sources[j], "#64748b")
            dot = f'<span class="cc-pdot" style="background:{color}" title="Data source"></span>'
        parts.append(f'<tr{row_attr}><th class="cc-pweek">{dot}{label}</th>')
        for area in areas:
            cell = scored[area.id][j]
            tip = html.escape(_cell_tip(area, cell))
            color = scale_color(cell.temp_index)
            parts.append(
                f'<td title="{tip}"><div class="cc-pcell" style="background:{color}"></div></td>'
            )
        parts.append("</tr>")
    parts.append("</tbody></table></div>")
    if n_areas > 5:
        parts.append('<div class="cc-hint">Swipe sideways to see every area.</div>')
    parts.append("</div>")
    return "".join(parts)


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
        (
            "Blue cold → green right → yellow-green → muted rust hot, centered on that area’s optimal. "
            "Color is temperature only. "
            "Bottom strip: amber = 16-day forecast, sky = seasonal, gray = climate normal."
            )
        )
