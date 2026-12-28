import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import { haversineMiles } from "../js/areas.js";
import { scaleColor } from "../js/colors.js";
import { scoreWeeks } from "../js/scoring.js";
import { seasonTarget, weeklySeries } from "../js/weather.js";

const fixture = JSON.parse(readFileSync(new URL("./fixtures/parity.json", import.meta.url), "utf8"));

function close(actual, expected, epsilon = 1e-6) {
  assert.ok(Math.abs(actual - expected) <= epsilon, `${actual} != ${expected}`);
}

test("one scored week matches score_weeks", () => {
  const score = fixture.score;
  const [scored] = scoreWeeks(
    { t_opt_f: score.t_opt_f, sigma_f: score.sigma_f },
    [{
      week_start: score.week_start,
      high_f: score.high_f,
      low_f: score.low_f,
      precip_in: score.precip_in,
      source: score.source,
    }],
  );
  close(scored.score, score.expected.score, 1e-12);
  close(scored.temp_index, score.expected.temp_index, 1e-12);
  assert.equal(scored.band, score.expected.band);
  assert.equal(scored.t_opt_f, score.expected.t_opt_f);
  assert.equal(scored.sigma_f, score.expected.sigma_f);
});

test("season target matches Python", () => {
  const spec = fixture.season_target;
  const highs = Array.from({ length: 365 }, (_, index) => 50 + (index % 10));
  const [tOpt, sigma] = seasonTarget({
    peak_months: spec.peak_months,
    style_offset_f: spec.style_offset_f,
  }, highs);
  close(tOpt, spec.expected_t_opt_f);
  close(sigma, spec.expected_sigma_f);
});

test("week blend matches weekly_series", () => {
  const blend = fixture.blend;
  const profile = {
    t_opt_f: 70,
    sigma_f: 12,
    doy_high: Array(365).fill(blend.doy_high),
    doy_low: Array(365).fill(blend.doy_low),
    doy_precip: Array(365).fill(blend.doy_precip),
    source: "climate",
  };
  const series = weeklySeries(profile, blend.weeks, blend.forecast, blend.seasonal);
  assert.equal(series.length, blend.expected.length);
  series.forEach((week, index) => {
    const expected = blend.expected[index];
    assert.equal(week.week_start, expected.week_start);
    assert.equal(week.source, expected.source);
    close(week.high_f, expected.high_f);
    close(week.low_f, expected.low_f);
    close(week.precip_in, expected.precip_in);
  });
});

test("scale color matches the Python palette stops", () => {
  assert.equal(scaleColor(0), "#16a34a");
  assert.equal(scaleColor(fixture.scale_color.index), fixture.scale_color.hex);
});

test("haversine matches the Python miles", () => {
  const spec = fixture.haversine;
  close(haversineMiles(spec.lat1, spec.lon1, spec.lat2, spec.lon2), spec.miles, 1e-9);
});
