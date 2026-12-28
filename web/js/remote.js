import { cityLabel } from "./suggestions.js";
import { parsePlaceQuery } from "./places.js";
import { climateFromDaily } from "./weather.js";

const ZIP_RE = /^(\d{5})(?:-\d{4})?$/;
const CLIMATE_YEARS = 15;

function timeoutSignal(ms) {
  if (typeof AbortSignal !== "undefined" && typeof AbortSignal.timeout === "function") {
    return AbortSignal.timeout(ms);
  }
  const controller = new AbortController();
  setTimeout(() => controller.abort(), ms);
  return controller.signal;
}

async function getJSON(url, ms) {
  const response = await fetch(url, { signal: timeoutSignal(ms) });
  if (!response.ok) {
    const error = new Error(`HTTP ${response.status}`);
    error.status = response.status;
    throw error;
  }
  const payload = await response.json();
  if (payload && payload.error) throw new Error(String(payload.reason || "request failed"));
  return payload;
}

export async function searchPlaces(query, count = 5) {
  const text = String(query || "").trim();
  if (!text) return [];
  const url = new URL("https://geocoding-api.open-meteo.com/v1/search");
  url.searchParams.set("name", text);
  url.searchParams.set("count", String(count));
  url.searchParams.set("language", "en");
  url.searchParams.set("format", "json");
  const payload = await getJSON(url, 15000);
  return (payload.results || []).map((row) => {
    const admin = row.admin1 || "";
    const country = row.country || "";
    const name = row.name || text;
    const region = [admin, country].filter(Boolean).join(", ");
    const label = [name, admin, country].filter(Boolean).join(", ");
    const elevation = row.elevation == null ? null : Math.round(Number(row.elevation));
    return {
      name,
      label,
      lat: Number(row.latitude),
      lon: Number(row.longitude),
      elevation_m: Number.isFinite(elevation) ? elevation : null,
      region,
      state: row.country_code || "",
    };
  });
}

export async function geocodeZip(query) {
  const match = ZIP_RE.exec(String(query || "").trim());
  if (!match) return null;
  const zip = match[1];
  let payload;
  try {
    payload = await getJSON(`https://api.zippopotam.us/us/${zip}`, 12000);
  } catch (error) {
    if (error.status === 404) return null;
    throw error;
  }
  const place = (payload.places || [])[0];
  if (!place) return null;
  const city = place["place name"] || zip;
  const state = place["state abbreviation"] || "";
  return [Number(place.latitude), Number(place.longitude), `${city}, ${state} ${zip}`.trim()];
}

export function labelFromReverse(payload) {
  const hit = payload && payload.results && payload.results[0];
  if (!hit || !hit.name) return null;
  const name = String(hit.name).trim();
  if (!name) return null;
  const admin = String(hit.admin1 || "").trim();
  if (String(hit.country_code || "").toUpperCase() === "US") {
    return [name, admin].filter(Boolean).join(", ");
  }
  const country = String(hit.country || "").trim();
  return [name, admin, country].filter(Boolean).join(", ");
}

export async function reverseGeocode(lat, lon) {
  const url = new URL("https://geocoding-api.open-meteo.com/v1/reverse");
  url.searchParams.set("latitude", String(Math.round(lat * 100) / 100));
  url.searchParams.set("longitude", String(Math.round(lon * 100) / 100));
  url.searchParams.set("language", "en");
  try {
    const payload = await getJSON(url, 2500);
    return labelFromReverse(payload);
  } catch {
    return null;
  }
}

function packDaily(daily) {
  const days = [];
  const times = daily.time || [];
  const highs = daily.temperature_2m_max || [];
  const lows = daily.temperature_2m_min || [];
  const precips = daily.precipitation_sum || [];
  for (let index = 0; index < times.length; index += 1) {
    if (highs[index] == null) continue;
    days.push({
      date: times[index],
      high: highs[index],
      low: lows[index] == null ? highs[index] - 20 : lows[index],
      precip: precips[index] || 0,
    });
  }
  return days;
}

export async function fetchForecast(lat, lon) {
  const url = new URL("https://api.open-meteo.com/v1/forecast");
  url.searchParams.set("latitude", String(lat));
  url.searchParams.set("longitude", String(lon));
  url.searchParams.set("daily", "temperature_2m_max,temperature_2m_min,precipitation_sum");
  url.searchParams.set("forecast_days", "16");
  url.searchParams.set("temperature_unit", "fahrenheit");
  url.searchParams.set("precipitation_unit", "inch");
  url.searchParams.set("timezone", "auto");
  const payload = await getJSON(url, 20000);
  return packDaily(payload.daily || {});
}

function packSeasonal(block, kind) {
  const times = block.time || [];
  const anomalies = block.temperature_2m_anomaly || times.map(() => null);
  const precips = block.precipitation_mean || times.map(() => null);
  const rows = [];
  for (let index = 0; index < times.length; index += 1) {
    if (anomalies[index] == null && precips[index] == null) continue;
    rows.push({
      date: String(times[index]).slice(0, 10),
      kind,
      anomaly: anomalies[index],
      precip: precips[index],
    });
  }
  return rows;
}

export async function fetchSeasonal(lat, lon) {
  const url = new URL("https://seasonal-api.open-meteo.com/v1/seasonal");
  url.searchParams.set("latitude", String(lat));
  url.searchParams.set("longitude", String(lon));
  url.searchParams.set("weekly", "temperature_2m_anomaly,precipitation_mean");
  url.searchParams.set("monthly", "temperature_2m_anomaly,precipitation_mean");
  url.searchParams.set("forecast_days", "210");
  url.searchParams.set("temperature_unit", "fahrenheit");
  url.searchParams.set("precipitation_unit", "inch");
  const payload = await getJSON(url, 45000);
  return packSeasonal(payload.weekly || {}, "weekly").concat(packSeasonal(payload.monthly || {}, "monthly"));
}

async function fetchArchive(lat, lon, elevation) {
  const endYear = new Date().getFullYear() - 1;
  const startYear = endYear - (CLIMATE_YEARS - 1);
  const url = new URL("https://archive-api.open-meteo.com/v1/archive");
  url.searchParams.set("latitude", String(lat));
  url.searchParams.set("longitude", String(lon));
  url.searchParams.set("start_date", `${startYear}-01-01`);
  url.searchParams.set("end_date", `${endYear}-12-31`);
  url.searchParams.set("daily", "temperature_2m_max,temperature_2m_min,precipitation_sum");
  url.searchParams.set("temperature_unit", "fahrenheit");
  url.searchParams.set("precipitation_unit", "inch");
  url.searchParams.set("timezone", "auto");
  if (elevation != null) url.searchParams.set("elevation", String(elevation));
  const payload = await getJSON(url, 60000);
  return payload.daily;
}

export async function fetchCityClimate(area) {
  try {
    const daily = await fetchArchive(area.lat, area.lon, area.elevation_m);
    return climateFromDaily(area, daily);
  } catch {
    if (area.elevation_m == null) throw new Error("climate failed");
    const daily = await fetchArchive(area.lat, area.lon, null);
    return climateFromDaily(area, daily);
  }
}

export async function lookupHits(query) {
  const parsed = parsePlaceQuery(query);
  if (!parsed.text) return { places: [], zipHit: null, parsed, failed: false };

  let failed = false;
  /* ZIP first: it is the most precise part of "Albuquerque, NM 87122", and
     Zippopotam answers where the city geocoder cannot. */
  if (parsed.zip) {
    let zipHit = null;
    try {
      zipHit = await geocodeZip(parsed.zip);
    } catch {
      zipHit = null;
      failed = true;
    }
    if (zipHit) {
      const places = parsed.city ? (await safePlaces(`${parsed.city}, ${parsed.stateName || parsed.state}`, 3)).hits : [];
      return { places, zipHit, parsed, failed: false };
    }
  }

  const seen = new Set();
  const places = [];
  for (const candidate of parsed.candidates) {
    if (candidate.kind === "zip") continue;
    if (candidate.value.length < 3 || /^\d+$/.test(candidate.value)) continue;
    const found = await safePlaces(candidate.value, 5);
    if (found.failed) failed = true;
    for (const hit of found.hits) {
      const key = `${hit.name}|${hit.lat.toFixed(3)}|${hit.lon.toFixed(3)}`;
      if (seen.has(key)) continue;
      seen.add(key);
      places.push(hit);
    }
    if (places.length) break;
  }
  return { places, zipHit: null, parsed, failed: failed && !places.length };
}

async function safePlaces(text, count) {
  try {
    return { hits: await searchPlaces(text, count), failed: false };
  } catch {
    return { hits: [], failed: true };
  }
}

export { cityLabel };
