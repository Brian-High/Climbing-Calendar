import assert from "node:assert/strict";
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import test from "node:test";

const WEB = new URL("..", import.meta.url).pathname;

const TEXT_EXT = new Set([".html", ".js", ".css", ".json", ".md", ".txt", ".yml", ".svg"]);

function walk(dir) {
  const out = [];
  for (const name of readdirSync(dir)) {
    if (name === "node_modules" || name.startsWith(".")) continue;
    const path = join(dir, name);
    const info = statSync(path);
    if (info.isDirectory()) out.push(...walk(path));
    else if (TEXT_EXT.has(name.slice(name.lastIndexOf(".")))) out.push(path);
  }
  return out;
}

function isVendor(path) {
  return relative(WEB, path).startsWith("vendor/");
}

test("the web app has no Plotly anywhere", () => {
  const self = "test/no-plotly.test.js";
  const offenders = [];
  for (const path of walk(WEB)) {
    const rel = relative(WEB, path);
    if (isVendor(path) || rel === self) continue;
    const body = readFileSync(path, "utf8");
    if (/plotly/i.test(body)) offenders.push(rel);
  }
  assert.deepEqual(offenders, []);
});

test("the page loads no chart library or map library from a CDN", () => {
  const html = readFileSync(join(WEB, "index.html"), "utf8");
  const remoteScripts = [...html.matchAll(/<script[^>]*src="([^"]+)"/g)].map((hit) => hit[1]);
  assert.deepEqual(remoteScripts.filter((src) => /^https?:/.test(src)), []);
  const remoteStyles = [...html.matchAll(/<link[^>]*rel="stylesheet"[^>]*href="([^"]+)"/g)].map((hit) => hit[1]);
  assert.deepEqual(remoteStyles.filter((href) => /^https?:/.test(href) && !/fonts\.googleapis\.com/.test(href)), []);
  assert.doesNotMatch(html, /leaflet/i);
  assert.doesNotMatch(html, /unpkg|cdn\.jsdelivr|cdnjs/i);
});

test("the calendar is drawn with plain DOM, not a canvas or chart library", () => {
  const calendar = readFileSync(join(WEB, "js", "calendar.js"), "utf8");
  assert.doesNotMatch(calendar, /<canvas|getContext|Chart\(|d3\.|echarts|highcharts/i);
  assert.match(calendar, /document\.createElement|el\("table"/);
  const app = readFileSync(join(WEB, "app.js"), "utf8");
  assert.doesNotMatch(app, /plotly|Plotly/);
});

test("the pin map is a local SVG module, not a tile service", () => {
  const map = readFileSync(join(WEB, "js", "map.js"), "utf8");
  assert.doesNotMatch(map, /tileLayer|openstreetmap|leaflet/i);
  assert.match(map, /US_MAP/);
  const usmap = readFileSync(join(WEB, "js", "usmap.js"), "utf8");
  assert.match(usmap, /export const US_MAP/);
});

test("the page stays a static file with no build step", () => {
  const pkg = JSON.parse(readFileSync(join(WEB, "package.json"), "utf8"));
  assert.equal(pkg.private, true);
  assert.equal(pkg.type, "module");
  assert.equal(pkg.scripts, undefined);
  const html = readFileSync(join(WEB, "index.html"), "utf8");
  assert.match(html, /<script type="module" src="app\.js">/);
});

test("one design-token stylesheet drives the theme", () => {
  const css = readFileSync(join(WEB, "styles.css"), "utf8");
  assert.match(css, /:root \{/);
  for (const token of ["--accent", "--bg", "--surface", "--ink-0", "--font-ui", "--font-display", "--fs-hero", "--r-lg"]) {
    assert.match(css, new RegExp(`${token}:`), `missing ${token}`);
  }
  assert.match(css, /--font-ui:\s*"Inter"/);
  assert.match(css, /--font-display:\s*"Instrument Serif"/);
  assert.doesNotMatch(css, /Fraunces|Outfit/);
});

test("the layout has real breakpoints for a phone and a wide desktop", () => {
  const css = readFileSync(join(WEB, "styles.css"), "utf8");
  assert.match(css, /@media \(max-width: 720px\)/);
  assert.match(css, /@media \(max-width: 1080px\)/);
  assert.match(css, /@media \(orientation: portrait\)/);
  assert.match(css, /@media \(prefers-reduced-motion: reduce\)/);
});
