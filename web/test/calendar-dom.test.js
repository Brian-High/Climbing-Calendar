import assert from "node:assert/strict";
import test from "node:test";

import { buildCalendar } from "../js/calendar.js";

/** The smallest DOM the calendar needs, so the renderer can be tested without a browser. */
class FakeNode {
  constructor(tag) {
    this.tagName = String(tag).toUpperCase();
    this.children = [];
    this.attributes = {};
    this.style = {};
    this.dataset = {};
    this.listeners = {};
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

  setAttribute(name, value) {
    this.attributes[name] = String(value);
  }

  getAttribute(name) {
    return this.attributes[name] ?? null;
  }

  addEventListener(type, handler) {
    (this.listeners[type] ||= []).push(handler);
  }

  walk() {
    const out = [this];
    for (const child of this.children) out.push(...child.walk());
    return out;
  }

  find(predicate) {
    return this.walk().filter(predicate);
  }
}

globalThis.document = {
  createElement: (tag) => new FakeNode(tag),
  createTextNode: (value) => {
    const node = new FakeNode("#text");
    node.textContent = String(value);
    return node;
  },
};

const weeks = Array.from({ length: 52 }, (_, index) => {
  const month = String(Math.min(12, 1 + Math.floor(index / 4.34))).padStart(2, "0");
  const day = String(1 + ((index * 7) % 28)).padStart(2, "0");
  return `2026-${month}-${day}`;
});

const area = { id: "hueco-tanks", name: "Hueco Tanks", region: "El Paso", types: ["boulder"], distance_mi: 222 };
const scored = {
  "hueco-tanks": weeks.map((week, index) => ({
    week: { week_start: week, high_f: 60 + (index % 30), low_f: 40, precip_in: 0.1, source: index < 2 ? "forecast" : "climate" },
    score: 0.9,
    temp_index: ((index % 9) - 4) / 2,
    band: "ideal",
    t_opt_f: 55,
    sigma_f: 16,
  })),
};

test("the calendar renders a portrait and a landscape grid from plain elements", () => {
  const root = buildCalendar([area], scored, weeks, () => {});
  const tables = root.find((node) => node.tagName === "TABLE");
  assert.equal(tables.length, 2);
  assert.ok(tables.some((table) => table.className === "cc-ptable"));
  assert.ok(tables.some((table) => table.className === "cc-table"));
  assert.equal(root.find((node) => node.tagName === "CANVAS").length, 0);
  assert.equal(root.find((node) => node.tagName === "SVG").length, 0);
});

test("the portrait grid has 52 week rows and one cell per area and week", () => {
  const root = buildCalendar([area], scored, weeks, () => {});
  const portrait = root.find((node) => node.className === "cc-ptable")[0];
  const rows = portrait.find((node) => node.tagName === "TR").filter((node) => node.parent && node.parent.tagName === "TBODY");
  assert.equal(rows.length, 52);
  const cells = portrait.find((node) => node.className === "cc-pcell");
  assert.equal(cells.length, 52);
});

test("the landscape grid keeps areas as rows and weeks as columns", () => {
  const root = buildCalendar([area], scored, weeks, () => {});
  const landscape = root.find((node) => node.className === "cc-table")[0];
  const body = landscape.find((node) => node.tagName === "TBODY")[0];
  const areaRow = body.children.find((row) => row.children.some((cell) => cell.className === "cc-name"));
  const coloured = areaRow.children.filter((cell) => cell.tagName === "TD");
  assert.equal(coloured.length, 52);
});

test("every cell carries a tooltip and is reachable by keyboard", () => {
  const root = buildCalendar([area], scored, weeks, () => {});
  const cells = root.find((node) => node.tagName === "TD" && node.attributes.role === "gridcell");
  assert.equal(cells.length, 104);
  for (const cell of cells) {
    assert.match(cell.title, /Hueco Tanks · week of/);
    assert.equal(cell.tabIndex, 0);
    assert.ok(cell.listeners.focus.length > 0);
    assert.ok(cell.listeners.click.length > 0);
  }
});

test("tapping a cell reports its tip", () => {
  const tips = [];
  const root = buildCalendar([area], scored, weeks, (tip) => tips.push(tip));
  const cell = root.find((node) => node.tagName === "TD" && node.attributes.role === "gridcell")[0];
  cell.listeners.click[0]();
  assert.equal(tips.length, 1);
  assert.match(tips[0], /High \d+°F/);
});

test("cell colors come from the shared cold-to-hot scale", () => {
  const root = buildCalendar([area], scored, weeks, () => {});
  const colors = root.find((node) => node.className === "cc-pcell").map((node) => node.style.background);
  assert.ok(colors.every((color) => /^#[0-9a-f]{6}$/i.test(color)));
  assert.ok(new Set(colors).size > 2);
});
