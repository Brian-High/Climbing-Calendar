import { pyRound } from "./stats.js";

const BAND_PHRASE = {
  right: "in the pocket",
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

export function weatherAnswer(name, highF, band) {
  const phrase = BAND_PHRASE[band] || band;
  return `${name} · this week · ${pyRound(highF)}° high · ${phrase}`;
}

const BAND_TITLE = {
  right: "In the pocket",
  cold: "Cold",
  cool: "A bit cold",
  warm: "A bit warm",
  hot: "Hot",
};

/** A plain-language reading of how far a week sits from an area's ideal. */
export function bandTitle(band) {
  return BAND_TITLE[band] || "—";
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


