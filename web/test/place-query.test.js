import assert from "node:assert/strict";
import test from "node:test";

import { PLACE_FORMAT_HINT, parsePlaceQuery, placeErrorMessage, stateAbbr } from "../js/places.js";

const CITY_QUERIES = [
  "Albuquerque, NM 87122",
  "Albuquerque, NM",
  "Albuquerque NM",
  "Albuquerque",
  "Albuquerque, NM 87122 ",
  " Albuquerque, NM 87122",
  "Albuquerque, NM 87122,",
  "Albuquerque, NM,",
  "  Albuquerque  NM  ",
  "Albuquerque,, NM, 87122",
];

test("every spelling of Albuquerque parses to the same city", () => {
  for (const query of CITY_QUERIES) {
    const parsed = parsePlaceQuery(query);
    assert.equal(parsed.city, "Albuquerque", `city for ${JSON.stringify(query)}`);
    if (parsed.zip || /\bN\.?M\.?\b/i.test(query)) {
      assert.equal(parsed.state, "NM", `state for ${JSON.stringify(query)}`);
    }
  }
  assert.equal(parsePlaceQuery("Albuquerque, NM 87122").zip, "87122");
  assert.equal(parsePlaceQuery("87122").zip, "87122");
  assert.equal(parsePlaceQuery("Albuquerque").zip, "");
});

test("the ZIP is the first lookup, then the spelled-out city and state", () => {
  const { candidates } = parsePlaceQuery("Albuquerque, NM 87122");
  assert.deepEqual(candidates, [
    { kind: "zip", value: "87122" },
    { kind: "place", value: "Albuquerque, New Mexico" },
    { kind: "place", value: "Albuquerque, NM" },
    { kind: "place", value: "Albuquerque" },
  ]);
});

test("a bare city still offers the city as typed", () => {
  const { candidates } = parsePlaceQuery("Red River Gorge");
  assert.deepEqual(candidates, [{ kind: "place", value: "Red River Gorge" }]);
});

test("city names that end in a state abbreviation are not truncated", () => {
  assert.equal(parsePlaceQuery("Truth or Consequences, NM").city, "Truth or Consequences");
  assert.equal(parsePlaceQuery("Las Vegas, NV 89101").city, "Las Vegas");
  assert.equal(parsePlaceQuery("Las Vegas, NV 89101").zip, "89101");
  assert.equal(parsePlaceQuery("Moab UT").city, "Moab");
  assert.equal(parsePlaceQuery("Washington").city, "Washington");
  assert.equal(parsePlaceQuery("Washington").state, "");
});

test("ZIP+4 and full state names are understood", () => {
  assert.equal(parsePlaceQuery("Albuquerque, NM 87122-1234").zip, "87122");
  assert.equal(parsePlaceQuery("Albuquerque, New Mexico 87122").state, "NM");
  assert.equal(parsePlaceQuery("Albuquerque, new mexico").stateName, "New Mexico");
  assert.equal(stateAbbr("N.M."), "NM");
  assert.equal(stateAbbr("nm"), "NM");
  assert.equal(stateAbbr("New Mexico"), "NM");
  assert.equal(stateAbbr("Nowhere"), "");
});

test("blank input parses to nothing so the app can ask for a place", () => {
  for (const query of ["", "   ", ",", " , "]) {
    const parsed = parsePlaceQuery(query);
    assert.equal(parsed.text, "");
    assert.deepEqual(parsed.candidates, []);
  }
});

test("the miss message is friendlier and names formats that work", () => {
  const message = placeErrorMessage("Nowhereville, ZZ");
  assert.match(message, /No place matched/);
  assert.match(message, /Nowhereville, ZZ/);
  assert.ok(message.includes(PLACE_FORMAT_HINT), "hint is part of the message");
  assert.match(PLACE_FORMAT_HINT, /Albuquerque, NM/);
  assert.match(PLACE_FORMAT_HINT, /87122/);
  assert.doesNotMatch(message, /"[^"]*"\."/);
});

test("a failed lookup is reported as a lookup failure, not a bad place", () => {
  const message = placeErrorMessage("Albuquerque, NM 87122", { offline: true });
  assert.match(message, /did not answer/);
  assert.ok(message.includes(PLACE_FORMAT_HINT));
});
