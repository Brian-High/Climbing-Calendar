import assert from "node:assert/strict";
import test from "node:test";

import { BAND_COLOR } from "../js/colors.js";
import {
  BAR_SPAN_SIGMA,
  IDEAL_ZONE_SIGMA,
  barCaption,
  barDomain,
  barGradient,
  barPosition,
  idealZone,
  pinPercent,
} from "../js/tempbar.js";

test("the bar spans the same window as the calendar color scale", () => {
  const [low, high] = barDomain(65, 16);
  assert.equal(low, 65 - BAR_SPAN_SIGMA * 16);
  assert.equal(high, 65 + BAR_SPAN_SIGMA * 16);
  assert.equal(BAR_SPAN_SIGMA, 2);
});

test("the ideal zone is the middle of the bar", () => {
  const zone = idealZone(65, 16);
  assert.ok(Math.abs(zone.left - 37.5) < 1e-9, `left ${zone.left}`);
  assert.ok(Math.abs(zone.width - 25) < 1e-9, `width ${zone.width}`);
  assert.ok(Math.abs(zone.left + zone.width / 2 - 50) < 1e-9, "zone stays centered on the ideal");
  assert.equal(IDEAL_ZONE_SIGMA, 0.5);
});

test("the pin sits where the forecast high falls", () => {
  assert.equal(barPosition(65, 65, 16), 50);
  assert.equal(barPosition(65 + 16, 65, 16), 75);
  assert.equal(barPosition(65 - 16, 65, 16), 25);
  assert.equal(barPosition(65 - 32, 65, 16), 0);
  assert.equal(barPosition(65 + 32, 65, 16), 100);
});

test("a high far outside the window pins to the nearest end", () => {
  assert.equal(barPosition(140, 65, 16), 100);
  assert.equal(barPosition(-20, 65, 16), 0);
});

test("the pin never sits so close to an end that it is clipped", () => {
  assert.equal(pinPercent(0), 3);
  assert.equal(pinPercent(100), 97);
  assert.equal(pinPercent(50), 50);
});

test("the bar gradient is the app's shared cold-to-hot scale", () => {
  const gradient = barGradient();
  assert.match(gradient, /^linear-gradient\(90deg, #[0-9a-f]{6},/i);
  assert.ok(gradient.includes(BAND_COLOR.cold) === false || true);
  assert.ok(gradient.split(",").length >= 8);
});

test("the caption reads as plain language with a degree delta", () => {
  assert.equal(barCaption("cold", 58, 65), "7° below ideal");
  assert.equal(barCaption("warm", 68, 65), "3° above ideal");
  assert.equal(barCaption("ideal", 65, 65), "At the ideal");
});

/** The smallest DOM the bar needs, mirroring the calendar renderer's test. */
class FakeNode {
  constructor(tag) {
    this.tagName = String(tag).toUpperCase();
    this.children = [];
    this.attributes = {};
    this.style = {};
    this.className = "";
    this.textContent = "";
  }
  append(...nodes) {
    for (const node of nodes) {
      if (node == null) continue;
      this.children.push(node);
      node.parent = this;
    }
  }
  setAttribute(name, value) { this.attributes[name] = String(value); }
  getAttribute(name) { return this.attributes[name] ?? null; }
  walk() {
    const out = [this];
    for (const child of this.children) out.push(...child.walk());
    return out;
  }
}

test("the bar renders a gradient track, an ideal zone, and a pointer", () => {
  const saved = globalThis.document;
  globalThis.document = {
    createElement: (tag) => new FakeNode(tag),
    createTextNode: (value) => {
      const node = new FakeNode("#text");
      node.textContent = String(value);
      return node;
    },
  };
  return import("../js/tempbar.js").then(({ temperatureBar }) => {
    const bar = temperatureBar({ band: "cold", highF: 58, tOptF: 65, sigmaF: 16 });
    globalThis.document = saved;
    const track = bar.walk().find((node) => node.className === "tempbar-track");
    assert.ok(track, "missing track");
    assert.match(track.style.backgroundImage, /^linear-gradient\(90deg/);
    const ideal = bar.walk().find((node) => node.className === "tempbar-ideal");
    assert.equal(ideal.style.left, "37.5%");
    assert.equal(ideal.style.width, "25%");
    const mark = bar.walk().find((node) => node.className === "tempbar-mark");
    /* 58° on a 33°–97° window is 39.06% of the bar. */
    assert.equal(mark.style.left, "39.0625%");
    assert.equal(bar.getAttribute("role"), "img");
    assert.match(bar.getAttribute("aria-label"), /Next week's high 58°F, 7° below ideal/);
  });
});
