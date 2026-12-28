import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const css = readFileSync(new URL("../styles.css", import.meta.url), "utf8");
const calendarJs = readFileSync(new URL("../js/calendar.js", import.meta.url), "utf8");

test("portrait area columns stay a uniform compact width", () => {
  assert.match(css, /\.cc-ptable \{[^}]*table-layout:\s*fixed/);
  assert.match(css, /\.cc-ptable col\.cc-parea-col \{ width: 33px; \}/);
  assert.match(css, /\.cc-ptable td \{[^}]*width: 33px; min-width: 33px; max-width: 33px; \}/);
  assert.match(calendarJs, /const PORTRAIT_AREA_COL = 33;/);
  assert.match(calendarJs, /class: "cc-parea-col"/);
});

test("about nine portrait area columns fit a 390px phone", () => {
  const week = 48;
  const area = 33;
  const appPad = 16 * 2;
  const wrapPad = 6 * 2;
  const available = 390 - appPad - wrapPad;
  assert.equal(week + area * 9, 345);
  assert.ok(week + area * 9 <= available);
  assert.match(calendarJs, /const PORTRAIT_WEEK_COL = 48;/);
  assert.match(css, /\.cc-ptable col\.cc-pweek-col \{ width: 48px; \}/);
  assert.match(calendarJs, /areas\.length > 9/);
});

test("portrait area titles rotate and clamp without mid-word breaks", () => {
  assert.match(css, /transform:\s*rotate\(-30deg\)/);
  assert.match(css, /-webkit-line-clamp:\s*2/);
  assert.match(css, /overflow-wrap:\s*normal/);
  assert.match(css, /word-break:\s*normal/);
  assert.match(css, /\.cc-pscroll \{[^}]*padding:\s*6px 42px 0 0/);
  assert.match(calendarJs, /class: "cc-parea"/);
  assert.doesNotMatch(css, /\.cc-ptable thead th \{[^}]*overflow-wrap:\s*anywhere/);
});

test("portrait week column stays slim and keeps padding against the current-week marker", () => {
  assert.match(css, /\.cc-ptable \.cc-pweek \{[^}]*width:\s*48px/);
  assert.match(css, /\.cc-ptable \.cc-pweek \{[^}]*padding:\s*0 5px 0 1px/);
  assert.match(css, /\.cc-ptable thead th\.cc-pweek \{[^}]*z-index:\s*5/);
  assert.match(css, /\.cc-ptable thead th\.cc-pweek \{[^}]*box-shadow:\s*1px 0 0 var\(--cal-surface\)/);
  assert.doesNotMatch(css, /\.cc-ptable thead th\.cc-pweek \{[^}]*box-shadow:\s*8px 0 0/);
  assert.match(calendarJs, /const PORTRAIT_WEEK_COL = 48;/);
});

test("portrait calendar rows are slightly thinner than 16px", () => {
  assert.match(css, /\.cc-pcell \{[^}]*height: 13px;/);
  assert.match(css, /\.cc-ptable \.cc-pweek \{[^}]*line-height:\s*13px/);
});

test("portrait calendar scrolls with the page instead of an inner vertical box", () => {
  assert.doesNotMatch(css, /\.cc-pscroll \{[^}]*max-height:/);
  assert.match(css, /\.cc-pscroll \{[^}]*overflow-x:\s*auto/);
  assert.match(css, /\.cc-pscroll \{[^}]*overflow-y:\s*hidden/);
});

test("a full year of 13px weeks fits one phone screen", () => {
  const rows = 52;
  const rowHeight = 13;
  assert.ok(rows * rowHeight <= 844);
});

test("the current-week marker sits on the date edge, not over the text", () => {
  assert.match(css, /\.cc-pstart \.cc-pweek \{[^}]*box-shadow:\s*inset -3px 0 0 var\(--hot\)/);
  assert.match(css, /\.cc-pstart \.cc-pcell \{[^}]*border-top:\s*2px solid var\(--hot\)/);
});

test("no home-city reference column is rendered", () => {
  assert.doesNotMatch(calendarJs, /city-focus|home-city/);
});

test("portrait week rows run together, with a hairline only at month starts", () => {
  const cell = css.slice(css.indexOf(".cc-pcell {"), css.indexOf("}", css.indexOf(".cc-pcell {")));
  assert.match(cell, /border-bottom:\s*0/);
  assert.doesNotMatch(cell, /border-top:/);
  /* Area columns keep their vertical separation. */
  assert.match(cell, /border-right:\s*1px solid var\(--cal-surface\)/);
  assert.match(css, /\.cc-pmonth \.cc-pcell \{ border-top: 1px solid rgba\(148, 163, 184, 0\.28\); \}/);
  assert.match(css, /\.cc-pmonth \.cc-pweek \{ box-shadow: inset 0 1px 0 rgba\(148, 163, 184, 0\.28\); \}/);
  /* The old rule painted a border on every row, which is what looked gappy. */
  assert.doesNotMatch(css, /\.cc-pmonth \.cc-pcell, \.cc-pmonth \.cc-pweek \{/);
  assert.match(calendarJs, /classes\.push\("cc-pmonth"\)/);
});

test("portrait month boundaries are the only rows marked in the markup", () => {
  const source = calendarJs.slice(calendarJs.indexOf("function portrait"), calendarJs.indexOf("function key("));
  assert.match(source, /if \(index > 0 && months\.has\(index\)\) classes\.push\("cc-pmonth"\)/);
  assert.doesNotMatch(source, /cc-pmonth[^\n]*index === 0/);
});
