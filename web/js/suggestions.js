import { FEATURED_AREAS, normalize, rankedAreas } from "./lookup.js";

export const SUGGESTION_LIMIT = 8;
const ZIP_RE = /^(\d{5})(?:-\d{4})?$/;
const KINDS = new Set(["crag", "place", "zip", "near"]);

export function placeKindForQuery(query) {
  return ZIP_RE.test(String(query || "").trim()) ? "zip" : "place";
}

export function cityLabel(hit) {
  if ((hit.state || "").toUpperCase() === "US") {
    const admin = (hit.region || "").split(",")[0].trim();
    return [hit.name, admin].filter(Boolean).join(", ") || hit.label;
  }
  return hit.label;
}

function coords(lat, lon) {
  if (lat == null || lon == null || lat === "" || lon === "") return null;
  const latF = Number(lat);
  const lonF = Number(lon);
  if (!Number.isFinite(latF) || !Number.isFinite(lonF)) return null;
  if (latF < -90 || latF > 90 || lonF < -180 || lonF > 180) return null;
  return [latF, lonF];
}

export function cleanSaved(payload) {
  if (!payload || typeof payload !== "object") return null;
  if (!KINDS.has(payload.kind)) return null;
  const label = String(payload.label || "").trim();
  if (!label) return null;
  const pair = coords(payload.lat, payload.lon);
  if (!pair) return null;
  const areaId = String(payload.area_id || payload.areaId || "").trim();
  if (payload.kind === "crag" && !areaId) return null;
  return {
    kind: payload.kind,
    label,
    detail: String(payload.detail || ""),
    area_id: areaId,
    lat: pair[0],
    lon: pair[1],
    query: String(payload.query || label).trim() || label,
  };
}

function cragSuggestion(area) {
  const region = String(area.region || "").trim();
  return {
    kind: "crag",
    label: area.name,
    detail: region ? `Crag · ${region}` : "Crag",
    lat: area.lat,
    lon: area.lon,
    query: area.name,
    area_id: area.id,
  };
}

function nearSuggestion(near) {
  if (!near || typeof near !== "object") return null;
  const label = String(near.label || "").trim();
  const pair = coords(near.lat, near.lon);
  if (!label || !pair) return null;
  return {
    kind: "near",
    label,
    detail: "Near you",
    lat: pair[0],
    lon: pair[1],
    query: label,
    area_id: "",
  };
}

function matchesNear(queryNorm, label) {
  if (!queryNorm) return true;
  const labelNorm = normalize(label);
  const cityNorm = normalize(label.split(",")[0]);
  return labelNorm.startsWith(queryNorm) || cityNorm.startsWith(queryNorm);
}

export function suggestionsFor(query, areas, { near = null, places = [], zipHit = null, limit = SUGGESTION_LIMIT } = {}) {
  const text = String(query || "").trim().split(/\s+/).filter(Boolean).join(" ");
  const queryNorm = normalize(text);
  const byId = new Map(areas.map((area) => [area.id, area]));
  const items = [];
  const seen = new Set();

  function add(item) {
    if (!item || items.length >= limit) return false;
    const key = `${item.kind}\n${item.label.toLowerCase()}`;
    if (seen.has(key)) return true;
    seen.add(key);
    items.push(item);
    return true;
  }

  const nearItem = nearSuggestion(near);
  if (nearItem && matchesNear(queryNorm, nearItem.label)) add(nearItem);

  if (!queryNorm) {
    for (const [areaId] of FEATURED_AREAS) {
      const area = byId.get(areaId);
      if (!area) continue;
      if (!add(cragSuggestion(area))) break;
    }
    return items;
  }

  const ranked = rankedAreas(areas, text);
  const strong = ranked.filter((item) => item.score >= 75).map((item) => item.area);
  const weak = ranked.filter((item) => item.score < 75).map((item) => item.area);
  const strongNames = new Set(strong.map((area) => normalize(area.name)));
  for (const area of strong) {
    if (!add(cragSuggestion(area))) return items;
  }

  if (zipHit && zipHit.length >= 3) {
    const pair = coords(zipHit[0], zipHit[1]);
    const label = String(zipHit[2] || "").trim();
    if (pair && label) {
      if (!add({
        kind: "zip",
        label,
        detail: "ZIP",
        lat: pair[0],
        lon: pair[1],
        query: label,
        area_id: "",
      })) return items;
    }
  }

  const orderedPlaces = places.slice().sort(
    (a, b) => Number((a.state || "").toUpperCase() !== "US") - Number((b.state || "").toUpperCase() !== "US"),
  );
  for (const hit of orderedPlaces) {
    if (strongNames.has(normalize(hit.name))) continue;
    const label = cityLabel(hit);
    if (nearItem && label.toLowerCase() === nearItem.label.toLowerCase()) continue;
    if (!add({
      kind: "place",
      label,
      detail: "City",
      lat: hit.lat,
      lon: hit.lon,
      query: label,
      area_id: "",
    })) return items;
  }

  for (const area of weak) {
    if (!add(cragSuggestion(area))) break;
  }
  return items;
}
