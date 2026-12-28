import assert from "node:assert/strict";
import test from "node:test";

import { project, unproject } from "../js/map.js";
import { US_MAP } from "../js/usmap.js";

test("the pin map outline covers the lower 48", () => {
  const names = US_MAP.states.map((state) => state.n);
  assert.ok(names.includes("New Mexico"));
  assert.ok(names.includes("California"));
  assert.ok(names.includes("Maine"));
  assert.ok(!names.includes("Alaska"));
  assert.ok(!names.includes("Hawaii"));
  assert.ok(names.length >= 45);
  for (const state of US_MAP.states) {
    assert.match(state.d, /^[MLZ0-9.,-]+$/);
    assert.match(state.d, /^M/);
    assert.match(state.d, /Z$/);
  }
});

test("the projection puts known cities inside the drawing", () => {
  const [viewX, viewY, width, height] = US_MAP.viewBox;
  const cities = [
    ["Albuquerque", 35.0844, -106.6504],
    ["Seattle", 47.6062, -122.3321],
    ["Miami", 25.7617, -80.1918],
    ["Red Rocks", 36.135, -115.427],
    ["Hueco Tanks", 31.92, -106.04],
  ];
  for (const [name, lat, lon] of cities) {
    const [x, y] = project(lat, lon);
    assert.ok(x > viewX && x < viewX + width, `${name} x ${x}`);
    assert.ok(y > viewY && y < viewY + height, `${name} y ${y}`);
  }
});

test("clicking the map converts back to the pin's coordinates", () => {
  for (const [lat, lon] of [[35.0844, -106.6504], [36.135, -115.427], [38.03, -109.54]]) {
    const [x, y] = project(lat, lon);
    const [backLat, backLon] = unproject(x, y);
    assert.ok(Math.abs(backLat - lat) < 1e-6, `${backLat} != ${lat}`);
    assert.ok(Math.abs(backLon - lon) < 1e-6, `${backLon} != ${lon}`);
  }
});
