import { YELLOW_GREEN } from "./colors.js";
import { bandTitle, idealDelta } from "./coverage.js";
import { el } from "./dom.js";
import { pyRound } from "./stats.js";

/**
 * The bar covers the same window as the calendar's color scale: the area's
 * ideal high plus or minus two band widths (σ, floored at 16°F). One σ is a
 * quarter of the bar, so the green "ideal" stretch is the middle half.
 */
export const BAR_SPAN_SIGMA = 2;
export const IDEAL_ZONE_SIGMA = 0.5;

function sigmaFor(sigmaF) {
  const value = Number(sigmaF);
  return Math.max(Number.isFinite(value) ? value : 0, 1);
}

export function barDomain(tOptF, sigmaF) {
  const sigma = sigmaFor(sigmaF);
  const center = Number(tOptF) || 0;
  return [center - BAR_SPAN_SIGMA * sigma, center + BAR_SPAN_SIGMA * sigma];
}

/** Where the forecast high sits on the bar, 0–100, clamped to the ends. */
export function barPosition(highF, tOptF, sigmaF) {
  const [low, high] = barDomain(tOptF, sigmaF);
  const span = high - low;
  if (!(span > 0)) return 50;
  const t = (Number(highF) - low) / span;
  return Math.max(0, Math.min(1, t)) * 100;
}

/** The ideal zone as left/width percentages, so it can be marked on the bar. */
export function idealZone(tOptF, sigmaF) {
  const [low, high] = barDomain(tOptF, sigmaF);
  const span = high - low;
  const sigma = sigmaFor(sigmaF);
  const left = ((Number(tOptF) - IDEAL_ZONE_SIGMA * sigma) - low) / span;
  const width = (2 * IDEAL_ZONE_SIGMA * sigma) / span;
  return { left: Math.max(0, left) * 100, width: Math.min(1, width) * 100 };
}

/** The cold-to-hot gradient, using the app's shared color scale. */
export function barGradient() {
  return `linear-gradient(90deg, ${YELLOW_GREEN.map(([, color]) => color).join(",")})`;
}

/** "9° below ideal", or "At the ideal" when the high lands on it. */
export function barCaption(band, highF, tOptF) {
  return idealDelta(highF, tOptF) || (band === "ideal" ? "At the ideal" : bandTitle(band));
}

/** Keep the pointer a little off the rounded ends so it is never clipped. */
export function pinPercent(position) {
  return Math.max(3, Math.min(97, position));
}

/**
 * The area's cold-to-hot window, its ideal stretch outlined, and a pointer
 * where next week's high lands. The ideal zone is always centered, so its
 * temperature can be labelled under the middle of the bar.
 */
export function temperatureBar({ band, highF, tOptF, sigmaF }) {
  const [low, high] = barDomain(tOptF, sigmaF);
  const position = barPosition(highF, tOptF, sigmaF);
  const zone = idealZone(tOptF, sigmaF);
  const caption = barCaption(band, highF, tOptF);
  const label = `Next week's high ${pyRound(highF)}°F, ${caption.toLowerCase()}. Ideal ${pyRound(tOptF)}°F.`;

  const ideal = el("div", { class: "tempbar-ideal" });
  ideal.style.left = `${zone.left}%`;
  ideal.style.width = `${zone.width}%`;
  const mark = el("div", { class: "tempbar-mark" });
  mark.style.left = `${pinPercent(position)}%`;
  const track = el("div", { class: "tempbar-track", "aria-hidden": "true" }, [ideal, mark]);
  track.style.backgroundImage = barGradient();

  const middle = el("span", { class: "tempbar-ideal-label", text: `Ideal ${pyRound(tOptF)}°` });
  return el("div", { class: "tempbar", role: "img", "aria-label": label }, [
    track,
    el("div", { class: "tempbar-ends", "aria-hidden": "true" }, [
      el("span", { class: "tempbar-end", text: `${pyRound(low)}°` }),
      middle,
      el("span", { class: "tempbar-end", text: `${pyRound(high)}°` }),
    ]),
  ]);
}
