import assert from "node:assert/strict";
import test from "node:test";

import { filterAreas, findOverlappingArea, haversineMiles, SAME_AREA_MILES } from "../js/areas.js";
import { assessCoverage, weatherAnswer } from "../js/coverage.js";
import { matchArea } from "../js/lookup.js";
import { pyRound } from "../js/stats.js";
import { cleanSaved, suggestionsFor } from "../js/suggestions.js";

const areas = [
  { id: "red-rocks", name: "Red Rocks", region: "Las Vegas", state: "NV", lat: 36.135, lon: -115.427, types: ["sport", "trad"] },
  { id: "indian-creek", name: "Indian Creek", region: "Utah", state: "UT", lat: 38.03, lon: -109.54, types: ["trad"] },
  { id: "queen-creek", name: "Queen Creek", region: "Arizona", state: "AZ", lat: 33.3, lon: -111.3, types: ["sport"] },
  { id: "joshua-tree", name: "Joshua Tree", region: "California", state: "CA", lat: 34.01, lon: -116.16, types: ["trad", "boulder"] },
  { id: "las-conchas", name: "Las Conchas", region: "Jemez, New Mexico", state: "NM", lat: 35.81509, lon: -106.532, types: ["sport"] },
  { id: "sandia-mountains", name: "Sandia Mountains", region: "Albuquerque", state: "NM", lat: 35.207, lon: -106.448, types: ["trad", "alpine"] },
  { id: "palomas-peak", name: "Palomas Peak", region: "Sandias", state: "NM", lat: 35.222, lon: -106.408, types: ["sport"] },
];

test("rounding matches Python half to even", () => {
  assert.equal(pyRound(68.5), 68);
  assert.equal(pyRound(69.5), 70);
  assert.equal(pyRound(12.5), 12);
});

test("a pin on Las Conchas is the same area and neighbors stay distinct", () => {
  const same = findOverlappingArea(areas, 35.81509, -106.532);
  assert.equal(same.area.id, "las-conchas");
  assert.equal(same.miles, 0);
  const half = findOverlappingArea(areas, 35.81509 + 0.5 / 69, -106.532);
  assert.equal(half.area.id, "las-conchas");
  assert.ok(half.miles > 0.4 && half.miles < SAME_AREA_MILES);
  assert.equal(findOverlappingArea(areas, 35.222, -106.408, { ignoreId: "palomas-peak" }), null);
  assert.ok(haversineMiles(35.207, -106.448, 35.222, -106.408) > 2);
  assert.equal(findOverlappingArea(areas, 35.81509, -106.532, { ignoreId: "las-conchas" }), null);
});

test("type and name filters", () => {
  const sport = filterAreas(areas, { types: ["sport"] });
  assert.ok(sport.every((area) => area.types.includes("sport")));
  assert.ok(sport.some((area) => area.id === "red-rocks"));
  assert.ok(!sport.some((area) => area.id === "joshua-tree"));
  const named = filterAreas(areas, { search: "jemez" });
  assert.deepEqual(named.map((area) => area.id), ["las-conchas"]);
  assert.equal(filterAreas(areas, { types: [] }).length, areas.length);
});

test("coverage prompts and the one-line answer", () => {
  const empty = assessCoverage(0, 0, 1100, { place: "Lexington", maxDistance: 400 });
  assert.equal(empty.kind, "empty");
  assert.equal(empty.prompt_add, "loud");
  assert.equal(empty.headline, "No climbing areas near Lexington yet.");
  assert.equal(
    empty.detail,
    "Add the crag you came for. Search for the place or drop a pin on the map. The nearest saved area is 1100 miles away.",
  );
  const distance = assessCoverage(0, 0, 80, { place: "Albuquerque", maxDistance: 50 });
  assert.equal(distance.kind, "distance");
  assert.equal(distance.headline, "Nothing within 50 miles of Albuquerque.");
  assert.equal(distance.detail, "The nearest area is 80 miles away. Raise the distance to see it.");
  const filtered = assessCoverage(12, 0, 12, { place: "Las Vegas", maxDistance: 200 });
  assert.equal(filtered.kind, "filtered");
  assert.equal(filtered.detail, "Change the climbing type or the area search. The areas are still on the list.");
  const sparse = assessCoverage(2, 2, 18, { place: "Las Vegas", maxDistance: 200 });
  assert.equal(sparse.prompt_add, "banner");
  assert.equal(sparse.show_chart, true);
  assert.equal(weatherAnswer("Red Rocks", 68.4, "right"), "Red Rocks · this week · 68° high · in the pocket");
  assert.equal(weatherAnswer("Red Rocks", 68.5, "cold"), "Red Rocks · this week · 68° high · cold");
});

test("dropdown order is near you, strong crags, cities, then weaker crags", () => {
  const near = { label: "Albuquerque, New Mexico", lat: 35.08, lon: -106.65 };
  const empty = suggestionsFor("", areas, { near });
  assert.equal(empty[0].kind, "near");
  assert.deepEqual(
    empty.slice(1).map((item) => item.area_id),
    ["red-rocks", "joshua-tree", "indian-creek"],
  );
  const places = [
    { name: "Paris", label: "Paris, France", lat: 48.8, lon: 2.3, region: "Ile-de-France, France", state: "FR" },
    { name: "Las Vegas", label: "Las Vegas, Nevada, United States", lat: 36.17, lon: -115.14, region: "Nevada, United States", state: "US" },
    { name: "Red Rocks", label: "Red Rocks, Nevada, United States", lat: 39.81, lon: -114.4, region: "Nevada, United States", state: "US" },
  ];
  const typed = suggestionsFor("red", areas, { near, places });
  assert.deepEqual(typed.map((item) => `${item.kind}:${item.label}`), [
    "crag:Red Rocks",
    "place:Las Vegas, Nevada",
    "place:Paris, France",
  ]);
  assert.equal(matchArea(areas, "creek"), null);
  const creek = suggestionsFor("creek", areas, {});
  assert.deepEqual(creek.map((item) => item.area_id), ["indian-creek", "queen-creek"]);
});

test("saved places need a label, coordinates, and a crag id", () => {
  assert.equal(cleanSaved(null), null);
  assert.equal(cleanSaved({ kind: "crag", label: "Red Rocks", lat: 1, lon: 2 }), null);
  const saved = cleanSaved({ kind: "place", label: "Las Vegas", lat: "36.1", lon: "-115.1", query: "vegas" });
  assert.equal(saved.label, "Las Vegas");
  assert.equal(saved.lat, 36.1);
  assert.equal(saved.query, "vegas");
});
