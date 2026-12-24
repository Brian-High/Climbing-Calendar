import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const css = readFileSync(new URL("../styles.css", import.meta.url), "utf8");
const tableJs = readFileSync(new URL("../js/table.js", import.meta.url), "utf8");

test("portrait area columns stay a uniform compact width", () => {
  assert.match(css, /\.cc-ptable \{[^}]*table-layout:\s*fixed/);
  assert.match(css, /\.cc-ptable col\.cc-parea-col \{ width: 50px; \}/);
  assert.match(css, /\.cc-ptable td \{ width: 50px; min-width: 50px; max-width: 50px; \}/);
  assert.match(tableJs, /const PORTRAIT_AREA_COL = 50;/);
  assert.match(tableJs, /class: "cc-parea-col"/);
});

test("portrait area titles rotate and clamp without mid-word breaks", () => {
  assert.match(css, /transform:\s*rotate\(-30deg\)/);
  assert.match(css, /-webkit-line-clamp:\s*2/);
  assert.match(css, /overflow-wrap:\s*normal/);
  assert.match(css, /word-break:\s*normal/);
  assert.match(tableJs, /class: "cc-parea"/);
  assert.doesNotMatch(css, /\.cc-ptable thead th \{[^}]*overflow-wrap:\s*anywhere/);
});

test("portrait week column keeps padding against the current-week marker", () => {
  assert.match(css, /\.cc-ptable \.cc-pweek \{[^}]*padding:\s*0 10px 0 4px/);
  assert.match(css, /\.cc-ptable thead th\.cc-pweek \{[^}]*z-index:\s*5/);
  assert.match(tableJs, /const PORTRAIT_WEEK_COL = 78;/);
});

test("portrait calendar scrolls with the page instead of an inner vertical box", () => {
  assert.doesNotMatch(css, /\.cc-pscroll \{[^}]*max-height:/);
  assert.match(css, /\.cc-pscroll \{[^}]*overflow-x:\s*auto/);
  assert.match(css, /\.cc-pscroll \{[^}]*overflow-y:\s*hidden/);
});
