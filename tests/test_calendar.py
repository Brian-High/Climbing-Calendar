from __future__ import annotations

import re
import unittest
from datetime import date, timedelta
from pathlib import Path

from src.areas import Area
from src.calendar import (
    YELLOW_GREEN,
    build_heatmap,
    build_mobile_portrait_table,
    build_mobile_table,
    scale_color,
)
from src.scoring import ScoredWeek
from src.weather import WeekWeather


def _area(name: str = "Test <Crag>") -> Area:
    return Area(
        id="test",
        name=name,
        ring=1,
        region="Test",
        state="NM",
        lat=35.0,
        lon=-106.0,
        elevation_m=1600,
        types=["sport"],
        peak_months=[4, 5, 10],
        style_offset_f=0.0,
        rain_sensitive=False,
        distance_mi=12.0,
    )


def _scored(weeks: list[date]) -> list[ScoredWeek]:
    out = []
    for i, start in enumerate(weeks):
        week = WeekWeather(
            week_start=start,
            high_f=50.0 + i,
            low_f=30.0,
            precip_in=0.1,
            source="forecast" if i < 2 else "climate",
        )
        out.append(
            ScoredWeek(
                week=week,
                score=0.5,
                temp_index=-2 + 4 * i / max(1, len(weeks) - 1),
                band="cool",
                t_opt_f=60.0,
                sigma_f=16.0,
            )
        )
    return out


class ColorTests(unittest.TestCase):
    def test_scale_matches_palette_stops(self):
        for pos, color in YELLOW_GREEN:
            self.assertEqual(scale_color(-2 + 4 * pos), color)

    def test_scale_clips_outside_range(self):
        self.assertEqual(scale_color(-9), YELLOW_GREEN[0][1])
        self.assertEqual(scale_color(9), YELLOW_GREEN[-1][1])


class MobileTableTests(unittest.TestCase):
    def setUp(self):
        monday = date(2026, 12, 14)
        self.weeks = [monday + timedelta(weeks=i) for i in range(12)]
        self.area = _area()
        self.scored = {self.area.id: _scored(self.weeks)}

    def test_short_range_fits_without_minimum_width(self):
        out = build_mobile_table([self.area], self.scored, self.weeks)
        self.assertIn("min-width:0px", out)
        self.assertIn("position:sticky", out)
        self.assertEqual(out.count('class="cc-cell"'), 12)

    def test_long_range_keeps_readable_columns(self):
        weeks = [self.weeks[0] + timedelta(weeks=i) for i in range(52)]
        out = build_mobile_table([self.area], {self.area.id: _scored(weeks)}, weeks)
        self.assertIn(f"min-width:{124 + 20 * 52}px", out)

    def test_names_are_escaped_and_cells_have_details(self):
        out = build_mobile_table([self.area], self.scored, self.weeks)
        self.assertIn("Test &lt;Crag&gt;", out)
        self.assertNotIn("Test <Crag>", out)
        self.assertIn("High 50°F", out)
        self.assertIn("Week of Dec 14", out)

    def test_red_start_line_only_for_current_week(self):
        self.assertIn("cc-start", build_mobile_table([self.area], self.scored, self.weeks))
        self.assertNotIn(
            'class="cc-start"',
            build_mobile_table([self.area], self.scored, self.weeks, mark_next_week=False),
        )


class HeatmapWindowTests(unittest.TestCase):
    def test_marker_can_be_hidden_for_later_windows(self):
        monday = date(2026, 12, 14)
        weeks = [monday + timedelta(weeks=i) for i in range(12)]
        area = _area("Test Crag")
        scored = {area.id: _scored(weeks)}
        self.assertEqual(len(build_heatmap([area], scored, weeks).layout.shapes), 1)
        self.assertEqual(
            len(build_heatmap([area], scored, weeks, mark_next_week=False).layout.shapes),
            0,
        )


class MobilePortraitTableTests(unittest.TestCase):
    def setUp(self):
        monday = date(2026, 12, 14)
        self.weeks = [monday + timedelta(weeks=i) for i in range(12)]
        self.areas = [_area("Test <Crag>"), _area("Second Crag")]
        self.areas[1].id = "second"
        self.scored = {a.id: _scored(self.weeks) for a in self.areas}

    def test_weeks_are_rows_and_areas_are_columns(self):
        out = build_mobile_portrait_table(self.areas, self.scored, self.weeks)
        self.assertEqual(out.count('<th class="cc-pweek">'), 13)  # header corner + one per week
        self.assertEqual(out.count('class="cc-pcell"'), 12 * 2)
        self.assertIn("Dec 14", out)
        self.assertIn("Dec 21", out)
        # Two area columns, each at least 56px wide, plus the 70px week column.
        self.assertIn(f"min-width:{70 + 56 * 2}px", out)
        header = out.split("<thead>")[1].split("</thead>")[0]
        self.assertIn("Second Crag", header)

    def test_names_are_escaped_and_cells_keep_details(self):
        out = build_mobile_portrait_table(self.areas, self.scored, self.weeks)
        self.assertIn("Test &lt;Crag&gt;", out)
        self.assertNotIn("Test <Crag>", out)
        self.assertIn("High 50°F", out)
        self.assertIn("week of Dec 14", out)
        # Every portrait cell tooltip matches the landscape cell for the same area and week.
        both = build_mobile_table(self.areas, self.scored, self.weeks)
        land = both.split('<div class="cc-land">')[1].split('<div class="cc-port">')[0]
        cell_tips = lambda h: [t for t in re.findall(r'<td[^>]* title="([^"]*)"', h) if t != 'Data source']  # skip the landscape source strip
        self.assertEqual(sorted(cell_tips(out)), sorted(cell_tips(land)))
        self.assertEqual(len(cell_tips(out)), 24)

    def test_source_dots_follow_each_week(self):
        out = build_mobile_portrait_table(self.areas, self.scored, self.weeks)
        self.assertEqual(out.count('class="cc-pdot"'), 12)
        self.assertIn('background:#f59e0b" title="Data source"', out)
        self.assertIn('background:#64748b" title="Data source"', out)

    def test_red_start_marker_only_for_current_week(self):
        self.assertIn(
            'class="cc-pstart"',
            build_mobile_portrait_table(self.areas, self.scored, self.weeks),
        )
        self.assertNotIn(
            'class="cc-pstart"',
            build_mobile_portrait_table(
                self.areas, self.scored, self.weeks, mark_next_week=False
            ),
        )

    def test_portrait_cells_are_compact(self):
        out = build_mobile_table(self.areas, self.scored, self.weeks)
        self.assertIn(".cc-pcell{height:16px", out)
        self.assertIn("font-size:10px;line-height:1", out)
        self.assertIn(".cc-pdot{display:inline-block;width:6px;height:6px", out)

    def test_mobile_table_includes_both_orientations(self):
        out = build_mobile_table(self.areas, self.scored, self.weeks)
        self.assertIn('class="cc-land"', out)
        self.assertIn('class="cc-port"', out)
        self.assertIn("@media (orientation: portrait)", out)
        self.assertIn('class="cc-ptable"', out)
        # The landscape cells are unchanged.
        self.assertEqual(out.count('class="cc-cell"'), 12 * 2)


class AppSortAndRangeTests(unittest.TestCase):
    def setUp(self):
        self.source = Path(__file__).resolve().parents[1].joinpath("app.py").read_text()

    def test_sort_options_and_default(self):
        self.assertIn('SORT_OPTIONS = ["Temperature", "Trip", "Near", "A–Z"]', self.source)
        self.assertIn('DEFAULT_SORT = "Temperature"', self.source)
        self.assertNotIn('sort_by == "Closest"', self.source)
        self.assertNotIn("Season curve", self.source)
        self.assertNotIn("season_curve_key", self.source)
        self.assertNotIn('sort_by = "Near"', self.source)
        self.assertEqual(self.source.count("st.session_state.sort_by = DEFAULT_SORT"), 4)

    def test_week_range_controls_removed(self):
        for name in ("_render_range_controls", "_shift_range", "range_nav", "RANGE_PRESETS"):
            self.assertNotIn(name, self.source)


if __name__ == "__main__":
    unittest.main()
