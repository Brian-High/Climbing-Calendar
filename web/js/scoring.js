export const TEMP_INDEX_CLIP = 2.5;
export const MIN_BAND_F = 16;

export function effectiveSigma(sigmaF) {
  return Math.max(sigmaF, MIN_BAND_F);
}

export function seasonBand(index) {
  if (index <= -1) return "cold";
  if (index < -0.5) return "cool";
  if (index <= 0.5) return "right";
  if (index <= 1) return "warm";
  return "hot";
}

export function gaussianScore(tempF, tOptF, sigmaF) {
  return Math.exp(-0.5 * ((tempF - tOptF) / sigmaF) ** 2);
}

export function tempIndex(tempF, tOptF, sigmaF) {
  const raw = (tempF - tOptF) / Math.max(sigmaF, 1e-6);
  return Math.max(-TEMP_INDEX_CLIP, Math.min(TEMP_INDEX_CLIP, raw));
}

export function scoreWeeks(climate, weeks) {
  const bandF = effectiveSigma(climate.sigma_f);
  return weeks.map((week) => {
    const index = tempIndex(week.high_f, climate.t_opt_f, bandF);
    return {
      week,
      score: gaussianScore(week.high_f, climate.t_opt_f, bandF),
      temp_index: index,
      band: seasonBand(index),
      t_opt_f: climate.t_opt_f,
      sigma_f: bandF,
    };
  });
}

export function nextWeekAbsIndex(scored) {
  if (!scored.length) return 99;
  const index = scored.length > 1 ? 1 : 0;
  return Math.abs(scored[index].temp_index);
}

export function optimalPlusDistance(absIndex, distanceMi, refMiles = 400, distanceWeightSigma = 0.5) {
  const dist = distanceMi == null ? 0 : Math.max(distanceMi, 0);
  const ref = Math.max(refMiles, 1);
  return absIndex + distanceWeightSigma * (dist / ref);
}
