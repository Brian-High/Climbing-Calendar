import assert from "node:assert/strict";
import test from "node:test";

import { lookupHits } from "../js/remote.js";

const ALBUQUERQUE = {
  name: "Albuquerque",
  latitude: 35.08449,
  longitude: -106.65114,
  elevation: 1511,
  country_code: "US",
  admin1: "New Mexico",
  country: "United States",
};

const ZIP_PAYLOAD = {
  places: [{
    "place name": "Albuquerque",
    latitude: "35.1787",
    longitude: "-106.5102",
    state: "New Mexico",
    "state abbreviation": "NM",
  }],
};

function stubFetch(calls) {
  return async (url) => {
    const href = String(url);
    calls.push(href);
    if (href.includes("zippopotam.us")) {
      const zip = href.split("/").pop();
      if (zip !== "87122") return { ok: false, status: 404, json: async () => ({}) };
      return { ok: true, status: 200, json: async () => ZIP_PAYLOAD };
    }
    if (href.includes("geocoding-api.open-meteo.com")) {
      const name = new URL(href).searchParams.get("name") || "";
      /* The real geocoder only understands the spelled-out state. */
      if (/^albuquerque(, new mexico)?$/i.test(name)) {
        return { ok: true, status: 200, json: async () => ({ results: [ALBUQUERQUE] }) };
      }
      return { ok: true, status: 200, json: async () => ({ generationtime_ms: 0.06 }) };
    }
    throw new Error(`unexpected fetch ${href}`);
  };
}

const INPUTS = [
  "Albuquerque, NM 87122",
  "Albuquerque, NM",
  "Albuquerque NM",
  "Albuquerque",
  "87122",
  "Albuquerque, NM 87122 ",
  " Albuquerque, NM 87122",
  "Albuquerque, NM 87122,",
  "Albuquerque, NM,",
];

test("every Albuquerque spelling resolves to Albuquerque", async () => {
  const original = globalThis.fetch;
  try {
    for (const query of INPUTS) {
      const calls = [];
      globalThis.fetch = stubFetch(calls);
      const found = await lookupHits(query);
      const label = found.zipHit ? found.zipHit[2] : found.places[0] && found.places[0].label;
      assert.ok(label, `no hit for ${JSON.stringify(query)}`);
      assert.match(label, /Albuquerque/, `label for ${JSON.stringify(query)}`);
      assert.ok(!found.failed, `lookup reported a failure for ${JSON.stringify(query)}`);
    }
  } finally {
    globalThis.fetch = original;
  }
});

test("a ZIP is looked up directly instead of being sent to the city geocoder", async () => {
  const original = globalThis.fetch;
  try {
    const calls = [];
    globalThis.fetch = stubFetch(calls);
    const found = await lookupHits("Albuquerque, NM 87122");
    assert.deepEqual(found.zipHit.slice(0, 2), [35.1787, -106.5102]);
    assert.equal(found.zipHit[2], "Albuquerque, NM 87122");
    assert.ok(Array.isArray(found.places), "places is always an array for the suggestion list");
    const zipCall = calls.find((href) => href.includes("zippopotam"));
    assert.ok(zipCall, "asked Zippopotam for the ZIP");
    assert.match(zipCall, /\/87122$/);
    assert.ok(
      !calls.some((href) => href.includes("geocoding") && /87122/.test(new URL(href).searchParams.get("name"))),
      "the raw mixed query never reaches the city geocoder",
    );
  } finally {
    globalThis.fetch = original;
  }
});

test("a mixed query still finds the city when the ZIP service is down", async () => {
  const original = globalThis.fetch;
  try {
    globalThis.fetch = async (url) => {
      const href = String(url);
      if (href.includes("zippopotam")) throw new Error("network");
      const name = new URL(href).searchParams.get("name") || "";
      if (/^albuquerque, new mexico$/i.test(name)) {
        return { ok: true, status: 200, json: async () => ({ results: [ALBUQUERQUE] }) };
      }
      return { ok: true, status: 200, json: async () => ({}) };
    };
    const found = await lookupHits("Albuquerque, NM 87122");
    assert.equal(found.zipHit, null);
    assert.equal(found.places[0].name, "Albuquerque");
  } finally {
    globalThis.fetch = original;
  }
});

test("a genuine miss reports a failure only when the lookup itself failed", async () => {
  const original = globalThis.fetch;
  try {
    globalThis.fetch = async () => ({ ok: true, status: 200, json: async () => ({}) });
    const miss = await lookupHits("Nowhereville, ZZ");
    assert.deepEqual(miss.places, []);
    assert.equal(miss.failed, false);

    globalThis.fetch = async () => { throw new Error("offline"); };
    const offline = await lookupHits("Albuquerque");
    assert.equal(offline.failed, true);
  } finally {
    globalThis.fetch = original;
  }
});
