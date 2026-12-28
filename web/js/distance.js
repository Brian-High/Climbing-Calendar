/**
 * The distance filter runs on a log-ish ladder instead of a linear 25-mile
 * grid: every stop is roughly 1.4–1.5× the one before it, so the slider
 * spends most of its travel under 200 miles where the choice actually
 * matters, and jumps in 200–500 mile steps out at the far end.
 *
 * The slider itself moves one stop per step, which keeps the thumb on a
 * rounded value and lets the keyboard walk the same ladder.
 */
export const DISTANCE_STOPS = [50, 75, 100, 150, 200, 300, 400, 500, 700, 1000, 1500];
export const DISTANCE_MIN = DISTANCE_STOPS[0];
export const DISTANCE_MAX = DISTANCE_STOPS[DISTANCE_STOPS.length - 1];
export const DEFAULT_DISTANCE = 400;

/** Nearest stop to a mileage, so a saved or hand-set value still lands on the ladder. */
export function positionForMiles(miles) {
  const value = Number(miles);
  if (!Number.isFinite(value)) return DISTANCE_STOPS.indexOf(DEFAULT_DISTANCE);
  let best = 0;
  let bestGap = Infinity;
  DISTANCE_STOPS.forEach((stop, index) => {
    const gap = Math.abs(stop - value);
    if (gap < bestGap) {
      best = index;
      bestGap = gap;
    }
  });
  return best;
}

/** Miles for a slider position, clamped to the ends of the ladder. */
export function milesForPosition(position) {
  const index = Math.round(Number(position));
  if (!Number.isFinite(index)) return DEFAULT_DISTANCE;
  return DISTANCE_STOPS[Math.max(0, Math.min(DISTANCE_STOPS.length - 1, index))];
}

/** 0–100, for painting the filled part of the track. */
export function positionPercent(position) {
  return (positionForMiles(milesForPosition(position)) / (DISTANCE_STOPS.length - 1)) * 100;
}

export function formatMiles(miles) {
  return `${pyInt(miles)} mi`;
}

function pyInt(value) {
  const number = Number(value);
  return Number.isFinite(number) ? String(Math.round(number)) : "—";
}
