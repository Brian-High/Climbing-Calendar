import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import { weatherAnswer } from "../js/coverage.js";

const appJs = readFileSync(new URL("../app.js", import.meta.url), "utf8");

test("city and ZIP searches keep the weather heading without a city-focus column", () => {
  assert.doesNotMatch(appJs, /id:\s*"city-focus"/);
  assert.doesNotMatch(appJs, /area\.id === "city-focus"/);
  assert.doesNotMatch(appJs, /rows = \[city, \.\.\.rows\]/);
  assert.match(appJs, /cityAnswer = weatherAnswer\(shortPlace\(home\.label\)/);
  assert.match(appJs, /answer\.textContent = cityAnswer/);
  assert.match(appJs, /buildCalendar\(displayRows, scored, weeks/);
  assert.match(appJs, /renderDetails\(displayRows, profiles, scored\)/);
  assert.equal(
    weatherAnswer("Albuquerque", 42.4, "cold"),
    "Albuquerque · this week · 42° high · cold",
  );
});

test("zero nearby crags still shows the city answer and hides an empty calendar", () => {
  assert.match(appJs, /document\.querySelector\("#results"\)\.hidden = !showCrags && !state\.cityBlock/);
  assert.match(appJs, /const displayRows = showCrags \? rows : \[\]/);
  assert.match(appJs, /if \(!showCrags && !state\.cityBlock\) return;/);
  assert.match(appJs, /table\.hidden = true/);
  assert.match(appJs, /details\.hidden = true/);
});
