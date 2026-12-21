import { pyRound } from "./stats.js";

export const DEFAULT_HOME = "Albuquerque, NM";
export const ALBUQUERQUE = { lat: 35.0844, lon: -106.6504, label: "Albuquerque, New Mexico" };
export const US_CENTER = { lat: 39.8, lon: -98.6 };
export const CLIMBING_TYPES = ["sport", "trad", "boulder", "alpine", "ice"];
export const SAME_AREA_MILES = 1;
export const EARTH_RADIUS_MILES = 3958.8;

const STYLE_OFFSET_F = { ice: -6, alpine: 3, boulder: -4 };

export function styleOffsetForTypes(types) {
  const selected = new Set((types || []).map((type) => String(type).toLowerCase()));
  for (const name of ["ice", "alpine", "boulder"]) {
    if (selected.has(name)) return STYLE_OFFSET_F[name];
  }
  return 0;
}

export function haversineMiles(lat1, lon1, lat2, lon2) {
  const p1 = (lat1 * Math.PI) / 180;
  const p2 = (lat2 * Math.PI) / 180;
  const dp = ((lat2 - lat1) * Math.PI) / 180;
  const dl = ((lon2 - lon1) * Math.PI) / 180;
  const a = Math.sin(dp / 2) ** 2 + Math.cos(p1) * Math.cos(p2) * Math.sin(dl / 2) ** 2;
  return 2 * EARTH_RADIUS_MILES * Math.asin(Math.sqrt(a));
}

export function findOverlappingArea(areas, lat, lon, options = {}) {
  const ignoreId = options.ignoreId || null;
  const withinMiles = options.withinMiles == null ? SAME_AREA_MILES : options.withinMiles;
  let closest = null;
  let closestMiles = null;
  for (const area of areas) {
    if (ignoreId && area.id === ignoreId) continue;
    const miles = haversineMiles(lat, lon, area.lat, area.lon);
    if (miles > withinMiles) continue;
    if (closestMiles == null || miles < closestMiles) {
      closest = area;
      closestMiles = miles;
    }
  }
  if (!closest) return null;
  return { area: closest, miles: closestMiles };
}

export function overlapMessage(name, miles) {
  const place = miles < 0.1 ? `on ${name}` : `${pyFixed1(miles)} miles from ${name}`;
  return `This pin is ${place}. That area is already saved. Move the pin if this is a different crag.`;
}

function pyFixed1(miles) {
  return (pyRound(miles * 10) / 10).toFixed(1);
}

export function attachDistances(areas, homeLat, homeLon) {
  return areas.map((area) => ({
    ...area,
    distance_mi: pyRound(haversineMiles(homeLat, homeLon, area.lat, area.lon) * 10) / 10,
  }));
}

export function filterAreas(areas, { types = null, maxDistanceMi = null, search = "" } = {}) {
  const selected = new Set((types || []).map((type) => String(type).toLowerCase()));
  const needle = String(search || "").trim().toLowerCase();
  return areas.filter((area) => {
    if (selected.size && ![...area.types].some((type) => selected.has(String(type).toLowerCase()))) {
      return false;
    }
    if (maxDistanceMi != null && area.distance_mi != null && area.distance_mi > maxDistanceMi) {
      return false;
    }
    if (needle) {
      const blob = `${area.name} ${area.region} ${area.state}`.toLowerCase();
      if (!blob.includes(needle)) return false;
    }
    return true;
  });
}

export function withFocus(areas, focus, pool) {
  if (!focus || areas.some((area) => area.id === focus.id)) return areas.slice();
  const match = pool.find((area) => area.id === focus.id);
  if (!match) return areas.slice();
  return [match, ...areas];
}
