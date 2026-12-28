import { pyRound } from "./stats.js";

const BAND_PHRASE = {
  ideal: "ideal",
  cold: "cold",
  cool: "cool",
  warm: "warm",
  hot: "hot",
};

export function assessCoverage(nearby, visible, nearestMi, { place, maxDistance }) {
  if (nearby === 0 && nearestMi != null && nearestMi <= 250 && nearestMi > maxDistance) {
    return {
      kind: "distance",
      nearby,
      headline: `Nothing within ${maxDistance} miles of ${place}.`,
      detail: `The nearest area is ${pyRound(nearestMi)} miles away. Raise the distance to see it.`,
      show_chart: false,
      prompt_add: "quiet",
    };
  }
  if (nearby === 0) {
    let detail = "Add the crag you came for. Search for the place or drop a pin on the map.";
    if (nearestMi != null) detail += ` The nearest saved area is ${pyRound(nearestMi)} miles away.`;
    return {
      kind: "empty",
      nearby,
      headline: `No climbing areas near ${place} yet.`,
      detail,
      show_chart: false,
      prompt_add: "loud",
    };
  }
  if (nearby >= 4 && visible === 0) {
    return {
      kind: "filtered",
      nearby,
      headline: "Nothing matches these filters.",
      detail: "Change the climbing type or the area search. The areas are still on the list.",
      show_chart: false,
      prompt_add: "quiet",
    };
  }
  if (nearby >= 1 && nearby <= 3) {
    let detail = "Missing one? Add it. It takes a minute.";
    if (visible === 0) detail += " These filters hide the areas that are nearby.";
    return {
      kind: "sparse",
      nearby,
      headline: `Only a few areas near ${place}.`,
      detail,
      show_chart: visible > 0,
      prompt_add: "banner",
    };
  }
  return {
    kind: "ready",
    nearby,
    headline: "",
    detail: "",
    show_chart: true,
    prompt_add: "quiet",
  };
}

const BAND_TITLE = {
  ideal: "Ideal",
  cold: "Cold",
  cool: "Cool",
  warm: "Warm",
  hot: "Hot",
};

/** A plain-language reading of how far a week sits from an area's ideal. */
export function bandTitle(band) {
  return BAND_TITLE[band] || "—";
}

/**
 * "3° below ideal" / "4° above ideal", or "" when the high is on the ideal.
 * Whole degrees, because the forecast is not more precise than that.
 */
export function idealDelta(highF, tOptF) {
  if (highF == null || tOptF == null) return "";
  const delta = pyRound(Number(highF) - Number(tOptF));
  if (!Number.isFinite(delta) || delta === 0) return "";
  return `${Math.abs(delta)}° ${delta < 0 ? "below" : "above"} ideal`;
}

/**
 * The one-line reading of a week: "Cold · 7° below ideal", "2° above ideal",
 * or "Ideal" when the high sits on the sweet spot. The bar no longer repeats
 * the delta, so the status line is where it belongs.
 */
export function bandStatus(band, highF, tOptF) {
  const delta = idealDelta(highF, tOptF);
  if (band === "ideal") return delta || "Ideal";
  const title = bandTitle(band);
  return delta ? `${title} · ${delta}` : title;
}

export function weatherAnswer(name, highF, band, tOptF = null) {
  const phrase = BAND_PHRASE[band] || band;
  const delta = tOptF == null || band === "ideal" ? "" : idealDelta(highF, tOptF);
  const status = delta ? `${phrase}, ${delta}` : phrase;
  return `${name} · this week · ${pyRound(highF)}° high · ${status}`;
}

const SOURCE_LABEL = {
  climate: "Local climate",
  seasonal: "Seasonal outlook",
  forecast: "Forecast",
  synthetic: "Estimated",
};

/** Plain-language name for where an area's ideal high comes from. */
export function sourceLabel(source) {
  return SOURCE_LABEL[source] || "Estimated";
}
