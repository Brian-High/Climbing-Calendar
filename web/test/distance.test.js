import assert from "node:assert/strict";
import test from "node:test";

import {
  DEFAULT_DISTANCE,
  DISTANCE_MAX,
  DISTANCE_MIN,
  DISTANCE_STOPS,
  milesForPosition,
  positionForMiles,
  positionPercent,
} from "../js/distance.js";

test("the distance ladder keeps the existing 50–1500 mile range", () => {
  assert.equal(DISTANCE_MIN, 50);
  assert.equal(DISTANCE_MAX, 1500);
  assert.equal(DEFAULT_DISTANCE, 400);
  assert.ok(DISTANCE_STOPS.includes(DEFAULT_DISTANCE));
  for (let index = 1; index < DISTANCE_STOPS.length; index += 1) {
    assert.ok(DISTANCE_STOPS[index] > DISTANCE_STOPS[index - 1], "stops must climb");
  }
});

test("the ladder is a log scale: small absolute steps near, large ones far", () => {
  const steps = DISTANCE_STOPS.slice(1).map((stop, index) => stop - DISTANCE_STOPS[index]);
  for (let index = 1; index < steps.length; index += 1) {
    assert.ok(steps[index] >= steps[index - 1], `step ${steps[index]} shrinks below ${steps[index - 1]}`);
  }
  /* A stop under 100 miles is at most 25 miles wide; the top stop is 500. */
  assert.ok(steps[0] <= 25);
  assert.ok(steps[steps.length - 1] >= 500);
  /* Every jump is a similar *ratio*, which is what makes it log. */
  for (let index = 1; index < DISTANCE_STOPS.length; index += 1) {
    const ratio = DISTANCE_STOPS[index] / DISTANCE_STOPS[index - 1];
    assert.ok(ratio > 1.2 && ratio < 1.6, `${DISTANCE_STOPS[index - 1]} → ${DISTANCE_STOPS[index]} is ${ratio}`);
  }
  /* Every stop is a rounded number a person would say out loud. */
  for (const stop of DISTANCE_STOPS) assert.equal(stop % 25, 0, `${stop} is not a round step`);
});

test("positions and miles round-trip through the ladder", () => {
  DISTANCE_STOPS.forEach((stop, index) => {
    assert.equal(positionForMiles(stop), index);
    assert.equal(milesForPosition(index), stop);
  });
});

test("a mileage between stops snaps to the closest one", () => {
  assert.equal(milesForPosition(positionForMiles(340)), 300);
  assert.equal(milesForPosition(positionForMiles(370)), 400);
  assert.equal(milesForPosition(positionForMiles(10)), 50);
  assert.equal(milesForPosition(positionForMiles(5000)), 1500);
});

test("the slider clamps out-of-range positions instead of going undefined", () => {
  assert.equal(milesForPosition(-4), DISTANCE_MIN);
  assert.equal(milesForPosition(99), DISTANCE_MAX);
  assert.equal(milesForPosition(Number.NaN), DEFAULT_DISTANCE);
  assert.equal(positionForMiles("nope"), DISTANCE_STOPS.indexOf(DEFAULT_DISTANCE));
});

test("the track fill follows the thumb, not the raw mileage", () => {
  assert.equal(positionPercent(0), 0);
  assert.equal(positionPercent(DISTANCE_STOPS.length - 1), 100);
  const half = (DISTANCE_STOPS.length - 1) / 2;
  assert.ok(Math.abs(positionPercent(half) - 50) < 1e-9);
});
