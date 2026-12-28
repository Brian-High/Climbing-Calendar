import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const appJs = readFileSync(new URL("../app.js", import.meta.url), "utf8");
const css = readFileSync(new URL("../styles.css", import.meta.url), "utf8");

function block(source, selector) {
  const start = source.indexOf(selector);
  assert.ok(start >= 0, `missing ${selector}`);
  return source.slice(start, source.indexOf("}", start));
}

test("the distance slider walks the log ladder instead of raw miles", () => {
  assert.match(appJs, /import \{[^}]*DISTANCE_STOPS[^}]*\} from "\.\/js\/distance\.js"/s);
  assert.match(appJs, /max: String\(DISTANCE_STOPS\.length - 1\)/);
  assert.match(appJs, /step: "1"/);
  assert.match(appJs, /milesForPosition\(slider\.value\)/);
  assert.doesNotMatch(appJs, /min: "50", max: "1500", step: "25"/);
});

test("the slider carries a real label, value text, and a live output", () => {
  assert.match(appJs, /"aria-label": "Maximum distance in miles"/);
  assert.match(appJs, /"aria-valuetext": formatMiles\(state\.maxDistance\)/);
  assert.match(appJs, /slider\.setAttribute\("aria-valuetext", formatMiles\(miles\)\)/);
  assert.match(appJs, /el\("output", \{ id: "distance-out", for: "distance" \}/);
  assert.match(appJs, /output\.firstChild\.textContent = String\(miles\)/);
});

test("the distance control is a full-width row with its own track", () => {
  const distance = block(css, ".distance {");
  assert.match(distance, /display:\s*flex/);
  assert.match(distance, /flex-direction:\s*column/);
  assert.match(css, /\.distance-head \{[^}]*justify-content:\s*space-between/);
  assert.match(css, /\.distance-track \{[^}]*--thumb:\s*24px/);
  assert.match(css, /\.distance-ends \{[^}]*justify-content:\s*space-between/);
});

test("the slider thumb is big and easy to grab, and larger on phones", () => {
  const thumb = block(css, '.distance-track input[type="range"]::-webkit-slider-thumb');
  assert.match(thumb, /width:\s*var\(--thumb\)/);
  assert.match(thumb, /height:\s*var\(--thumb\)/);
  assert.match(thumb, /border-radius:\s*50%/);
  assert.match(css, /::-moz-range-thumb \{[^}]*width:\s*var\(--thumb\)/s);
  const mobile = css.slice(css.indexOf("@media (max-width: 720px)"));
  assert.match(mobile, /\.distance-track \{ --thumb: 30px; height: 40px; \}/);
  assert.match(mobile, /\.distance \{ flex: 1 1 100%; width: 100%;/);
});

test("the filters summary reports when a filter is narrowing the list", () => {
  assert.match(appJs, /function paintFilterBadge\(\)/);
  assert.match(appJs, /badge\.hidden = narrowed\.length === 0/);
  assert.match(appJs, /paintFilterBadge\(\);/);
  assert.match(css, /\.filters-badge \{/);
});

test("the filters panel is a labelled sheet with a close target", () => {
  assert.match(appJs, /el\("div", \{ class: "panel-wrap" \}/);
  assert.match(appJs, /class: "panel-title", text: "Filters"/);
  assert.match(appJs, /class: "icon-btn panel-close", "aria-label": "Close filters"/);
  assert.match(appJs, /sheet\.querySelector\("\.panel-close"\)\.addEventListener\("click", close\)/);
  assert.match(appJs, /if \(event\.key === "Escape"\) close\(\)/);
  /* The scrim click must only fire for the wrap itself, not its children. */
  assert.match(appJs, /if \(event\.target === event\.currentTarget\) close\(\)/);
});
