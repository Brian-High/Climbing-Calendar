import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const css = readFileSync(new URL("../styles.css", import.meta.url), "utf8");
const calendarJs = readFileSync(new URL("../js/calendar.js", import.meta.url), "utf8");

function rules(selector) {
  const escaped = selector.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const blocks = [...css.matchAll(new RegExp(`(?:^|\\n)${escaped}\\s*\\{([^}]*)\\}`, "g"))].map((hit) => hit[1]);
  assert.ok(blocks.length, `missing rule for ${selector}`);
  return blocks.join("\n");
}

const rule = rules;

test("landscape keeps areas as rows with a sticky name column", () => {
  assert.match(calendarJs, /el\("table", \{ class: "cc-table" \}\)/);
  const name = rule(".cc-name");
  assert.match(name, /position:\s*sticky/);
  assert.match(name, /left:\s*0/);
  assert.match(name, /width:\s*132px/);
  assert.match(css, /\.cc-table \{[^}]*border-collapse:\s*separate/);
});

test("the sticky header corner is opaque so month labels cannot slide under it", () => {
  const corner = rule(".cc-table thead th.cc-name");
  assert.match(corner, /z-index:\s*4/);
  assert.match(corner, /background:\s*var\(--cal-surface\)/);
  assert.doesNotMatch(corner, /background:\s*transparent/);
});

test("the landscape grid hints at horizontal scrolling on narrow desktops", () => {
  assert.match(css, /\.cc-scroll \{[^}]*overflow-x:\s*auto/);
  assert.match(calendarJs, /Swipe sideways to see every week/);
});

test("desktop cells stay compact rows with rounded swatches", () => {
  const cell = rule(".cc-cell");
  assert.match(cell, /height:\s*14px/);
  assert.match(cell, /border-radius:/);
  assert.match(css, /\.cc-table tbody th\.cc-name \{ height: 17px; \}/);
});

test("every desktop week column is exactly the same width", () => {
  /* A fixed table layout plus a colgroup is the only way CSS guarantees the
     columns match: auto layout hands leftover space to the first column. */
  assert.match(css, /\.cc-table \{[^}]*table-layout:\s*fixed/);
  assert.match(css, /\.cc-table col\.cc-name-col \{ width: 132px; \}/);
  assert.match(css, /\.cc-table col\.cc-week-col \{ width: auto; \}/);
  assert.match(calendarJs, /el\("colgroup"\)/);
  assert.match(calendarJs, /el\("col", \{ class: "cc-name-col" \}\)/);
  assert.match(calendarJs, /el\("col", \{ class: "cc-week-col" \}\)/);
  assert.match(calendarJs, /table\.append\(cols, head, body\)/);
});

test("desktop cells have no per-cell border that could offset the columns", () => {
  const cell = rule(".cc-cell");
  assert.doesNotMatch(cell, /border-(bottom|left|right|top):/);
});

test("a month label that owns a single week is not padded out of its column", () => {
  /* The month row pads its label 4px to clear the column edge. A one-week
     month has no room for that, so its label would overhang the next column. */
  assert.match(css, /\.cc-table thead tr\.cc-months th span \{ padding-left: 4px; \}/);
  assert.match(css, /\.cc-table thead tr\.cc-months th\[colspan="1"\] span \{ padding-left: 0; \}/);
  assert.match(calendarJs, /el\("th", \{ colspan: block\.span, scope: "col" \}\)/);
});
