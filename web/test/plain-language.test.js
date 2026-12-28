import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import { bandStatus, bandTitle, idealDelta, sourceLabel, weatherAnswer } from "../js/coverage.js";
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
  assert.equal(bandTitle("ideal"), "Ideal");
  assert.equal(bandTitle("cool"), "Cool");
  assert.equal(bandTitle("warm"), "Warm");
  assert.equal(bandTitle("cold"), "Cold");
  assert.equal(bandTitle("hot"), "Hot");
  assert.equal(sourceLabel("climate"), "Local climate");
  assert.equal(sourceLabel("synthetic"), "Estimated");
  assert.equal(sourceLabel("nonsense"), "Estimated");
});

test("the page title and description drop the old wording", () => {
  const html = readFileSync(new URL("../index.html", import.meta.url), "utf8");
  assert.doesNotMatch(html, /in the pocket/i);
  assert.doesNotMatch(html, /rock right/i);
  assert.match(html, /when is the rock best/i);
});

test("neither the JS nor the stylesheet keeps the retired wording", () => {
  for (const body of [appJs, calendarJs, css]) {
    assert.doesNotMatch(body, /in the pocket/i);
    assert.doesNotMatch(body, /["'>]right["'<]/);
  }
  assert.match(appJs, /Green weeks are ideal/);
  assert.equal(weatherAnswer("Red Rocks", 68.4, "ideal"), "Red Rocks · this week · 68° high · ideal");
});

test("a status carries its distance from the ideal in whole degrees", () => {
  assert.equal(idealDelta(58, 65), "7° below ideal");
  assert.equal(idealDelta(68, 65), "3° above ideal");
  assert.equal(idealDelta(65, 65), "");
  assert.equal(bandStatus("cold", 58, 65), "Cold · 7° below ideal");
  assert.equal(bandStatus("ideal", 65, 65), "Ideal");
  assert.equal(bandStatus("ideal", 67, 65), "2° above ideal");
  assert.equal(bandStatus("warm", 68, 65), "Warm · 3° above ideal");
  assert.equal(
    weatherAnswer("Red Rocks", 58, "cold", 65),
    "Red Rocks · this week · 58° high · cold, 7° below ideal",
  );
  assert.equal(
    weatherAnswer("Red Rocks", 65, "ideal", 65),
    "Red Rocks · this week · 65° high · ideal",
  );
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

test("the mobile filters become a bottom sheet that cannot overflow the screen", () => {
  const mobile = css.slice(css.indexOf("@media (max-width: 720px)"));
  const start = mobile.indexOf(".filters .panel-wrap");
  const block = mobile.slice(start, mobile.indexOf("}", start));
  assert.match(block, /position:\s*fixed/);
  assert.match(block, /inset:\s*0/);
  assert.match(block, /flex-direction:\s*column/);
  assert.match(block, /justify-content:\s*flex-end/);
  assert.match(mobile, /\.filters:not\(\[open\]\) \.panel-wrap \{ display: none; \}/);
  const sheet = mobile.slice(mobile.indexOf(".filters .panel {"), mobile.indexOf("}", mobile.indexOf(".filters .panel {")));
  assert.match(sheet, /width:\s*100%/);
  assert.match(sheet, /border-radius:\s*var\(--r-xl\) var\(--r-xl\) 0 0/);
  assert.doesNotMatch(sheet, /position:\s*absolute/);
  assert.match(mobile, /\.panel-head \.icon-btn \{ width: 44px; height: 44px; \}/);
});

test("the Python legend copy says ideal, not right", () => {
  const calendarPy = readFileSync(new URL("../../src/calendar.py", import.meta.url), "utf8");
  const appPy = readFileSync(new URL("../../app.py", import.meta.url), "utf8");
  const coveragePy = readFileSync(new URL("../../src/coverage.py", import.meta.url), "utf8");
  for (const body of [calendarPy, appPy, coveragePy]) {
    assert.doesNotMatch(body, /in the pocket/i);
    assert.doesNotMatch(body, /rock right/i);
    assert.doesNotMatch(body, /green right/i);
  }
  assert.match(calendarPy, /Blue cold → green ideal/);
});
