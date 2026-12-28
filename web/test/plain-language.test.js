import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import { bandTitle, sourceLabel } from "../js/coverage.js";
import { addDays, formatRange, weekStarts } from "../js/dates.js";

const appJs = readFileSync(new URL("../app.js", import.meta.url), "utf8");
const calendarJs = readFileSync(new URL("../js/calendar.js", import.meta.url), "utf8");
const css = readFileSync(new URL("../styles.css", import.meta.url), "utf8");

test("the calendar title states a real date range instead of a backwards week pair", () => {
  const weeks = weekStarts("2026-12-28", 52);
  const end = addDays(weeks[weeks.length - 1], 6);
  assert.equal(formatRange(weeks[0], end), "Dec 28, 2026 – Dec 26, 2027");
  assert.match(calendarJs, /formatRange\(weeks\[0\], end\)/);
  assert.match(calendarJs, /cal-count/);
  assert.match(calendarJs, /weeks`/);
  assert.doesNotMatch(calendarJs, /Week of \$\{formatDay\(weeks\[0\]\)\} →/);
});

test("the date range carries years so it can never read backwards", () => {
  assert.equal(formatRange("2026-12-28", "2027-12-26"), "Dec 28, 2026 – Dec 26, 2027");
  assert.equal(formatRange("2027-01-04", "2027-12-31"), "Jan 4, 2027 – Dec 31, 2027");
});

test("area details use plain labels instead of the internal column names", () => {
  for (const label of ["Ideal high", "Next week vs ideal", "Ideal based on"]) {
    assert.ok(appJs.includes(label), `missing ${label}`);
  }
  for (const jargon of ["T_opt °F", "|σ| next week", "T_opt source", "|Σ| NEXT WEEK", "T_OPT"]) {
    assert.ok(!appJs.includes(jargon), `jargon still present: ${jargon}`);
  }
  assert.ok(!calendarJs.includes("σ"), "no sigma in the cell tooltip");
});

test("the ideal high carries its unit on the value, and miles are whole numbers", () => {
  assert.match(appJs, /\["Ideal high", `\$\{pyRound\(profile\.t_opt_f\)\}°F`/);
  assert.match(appJs, /`\$\{pyRound\(area\.distance_mi\)\} mi`/);
  assert.ok(!appJs.includes("pyFixed(profile.t_opt_f"));
});

test("bands and sources read as plain language", () => {
  assert.equal(bandTitle("right"), "In the pocket");
  assert.equal(bandTitle("cool"), "A bit cold");
  assert.equal(bandTitle("warm"), "A bit warm");
  assert.equal(bandTitle("cold"), "Cold");
  assert.equal(bandTitle("hot"), "Hot");
  assert.equal(sourceLabel("climate"), "Local climate");
  assert.equal(sourceLabel("synthetic"), "Estimated");
  assert.equal(sourceLabel("nonsense"), "Estimated");
});

test("the mobile header gives search its own full-width row", () => {
  const mobile = css.slice(css.indexOf("@media (max-width: 720px)"));
  assert.match(mobile, /\.site-head\s*\{[^}]*grid-template-areas/s);
  assert.match(mobile, /"find find"/);
  assert.match(mobile, /\.head-find\s*\{[^}]*grid-area:\s*find/s);
  assert.match(mobile, /\.head-find\s*\{[^}]*width:\s*100%/s);
});

test("the mobile submit button is a real circle that cannot be clipped", () => {
  const mobile = css.slice(css.indexOf("@media (max-width: 720px)"));
  const block = mobile.slice(mobile.indexOf(".head-find .combo-submit"), mobile.indexOf(".head-find .combo-submit-text"));
  assert.match(block, /border-radius:\s*50%/);
  assert.match(block, /width:\s*38px/);
  assert.match(block, /min-width:\s*38px/);
  assert.match(block, /min-height:\s*38px/);
  assert.match(block, /padding:\s*0/);
  assert.doesNotMatch(block, /width:\s*34px/);
});

test("the header placeholder fits the mobile field", () => {
  assert.match(appJs, /placeholder:\s*"Crag, city, or ZIP"/);
  assert.ok(!appJs.includes('placeholder: "Red Rocks or Las Vegas"'));
});

test("the mobile filters panel opens inside the viewport", () => {
  const mobile = css.slice(css.indexOf("@media (max-width: 720px)"));
  const start = mobile.indexOf(".filters .panel");
  const block = mobile.slice(start, mobile.indexOf("}", start));
  assert.match(block, /left:\s*0/);
  assert.doesNotMatch(block, /left:\s*auto/);
  assert.match(block, /max-width:\s*calc\(100vw/);
});
