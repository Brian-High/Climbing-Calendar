import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const css = readFileSync(new URL("../styles.css", import.meta.url), "utf8");
const tableJs = readFileSync(new URL("../js/table.js", import.meta.url), "utf8");

test("portrait area columns stay a uniform compact width", () => {
  assert.match(css, /\.cc-ptable \{[^}]*table-layout:\s*fixed/);
  assert.match(css, /\.cc-ptable col\.cc-parea-col \{ width: 33px; \}/);
  assert.match(css, /\.cc-ptable td \{ width: 33px; min-width: 33px; max-width: 33px; \}/);
  assert.match(tableJs, /const PORTRAIT_AREA_COL = 33;/);
  assert.match(tableJs, /class: "cc-parea-col"/);
});

test("about nine portrait area columns fit a 390px phone", () => {
  const week = 48;
  const area = 33;
  const appPad = 16 * 2;
  const wrapPad = 6 * 2;
  const available = 390 - appPad - wrapPad;
  assert.equal(week + area * 9, 345);
  assert.ok(week + area * 9 <= available);
  assert.match(tableJs, /const PORTRAIT_WEEK_COL = 48;/);
  assert.match(css, /\.cc-ptable col\.cc-pweek-col \{ width: 48px; \}/);
  assert.match(tableJs, /areas\.length > 9/);
});

test("portrait area titles rotate and clamp without mid-word breaks", () => {
  assert.match(css, /transform:\s*rotate\(-30deg\)/);
  assert.match(css, /-webkit-line-clamp:\s*2/);
  assert.match(css, /overflow-wrap:\s*normal/);
  assert.match(css, /word-break:\s*normal/);
  assert.match(css, /\.cc-pscroll \{[^}]*padding:\s*6px 42px 0 0/);
  assert.match(tableJs, /class: "cc-parea"/);
  assert.doesNotMatch(css, /\.cc-ptable thead th \{[^}]*overflow-wrap:\s*anywhere/);
});

test("portrait week column stays slim and keeps padding against the current-week marker", () => {
  assert.match(css, /\.cc-ptable \.cc-pweek \{[^}]*width:\s*48px/);
  assert.match(css, /\.cc-ptable \.cc-pweek \{[^}]*padding:\s*0 5px 0 1px/);
  assert.match(css, /\.cc-ptable thead th\.cc-pweek \{[^}]*z-index:\s*5/);
  assert.match(css, /\.cc-ptable thead th\.cc-pweek \{[^}]*box-shadow:\s*1px 0 0 #111827/);
  assert.doesNotMatch(css, /\.cc-ptable thead th\.cc-pweek \{[^}]*box-shadow:\s*8px 0 0/);
  assert.match(tableJs, /const PORTRAIT_WEEK_COL = 48;/);
});

test("portrait calendar rows are slightly thinner than 16px", () => {
  assert.match(css, /\.cc-pcell \{ height: 13px;/);
  assert.match(css, /\.cc-ptable \.cc-pweek \{[^}]*line-height:\s*13px/);
});

test("portrait calendar scrolls with the page instead of an inner vertical box", () => {
  assert.doesNotMatch(css, /\.cc-pscroll \{[^}]*max-height:/);
  assert.match(css, /\.cc-pscroll \{[^}]*overflow-x:\s*auto/);
  assert.match(css, /\.cc-pscroll \{[^}]*overflow-y:\s*hidden/);
});
