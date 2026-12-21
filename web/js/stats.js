/** Round half to even, matching Python `round` and format `.0f`. */
export function pyRound(value) {
  if (!Number.isFinite(value)) return value;
  const sign = value < 0 ? -1 : 1;
  const x = Math.abs(value);
  const floor = Math.floor(x);
  const frac = x - floor;
  if (Math.abs(frac - 0.5) < 1e-9) {
    const even = floor % 2 === 0 ? floor : floor + 1;
    return sign * even;
  }
  return sign * Math.round(x);
}

/** `f"{value:.{digits}f}"`. */
export function pyFixed(value, digits) {
  const scale = 10 ** digits;
  const rounded = pyRound(value * scale) / scale;
  return rounded.toFixed(digits);
}

export function median(values) {
  if (!values.length || values.some((value) => !Number.isFinite(value))) return NaN;
  const sorted = values.slice().sort((a, b) => a - b);
  const mid = Math.floor(sorted.length / 2);
  if (sorted.length % 2) return sorted[mid];
  return (sorted[mid - 1] + sorted[mid]) / 2;
}

/** Population standard deviation. NaN values are ignored, matching `np.nanstd`. */
export function nanstd(values) {
  const finite = values.filter((value) => Number.isFinite(value));
  if (!finite.length) return NaN;
  const mean = finite.reduce((sum, value) => sum + value, 0) / finite.length;
  const variance = finite.reduce((sum, value) => sum + (value - mean) ** 2, 0) / finite.length;
  return Math.sqrt(variance);
}

export function mean(values) {
  if (!values.length) return NaN;
  return values.reduce((sum, value) => sum + value, 0) / values.length;
}

export function sum(values) {
  return values.reduce((total, value) => total + value, 0);
}

export function fillNans(values) {
  const known = [];
  values.forEach((value, index) => {
    if (Number.isFinite(value)) known.push([index, value]);
  });
  if (!known.length) return values.slice();
  return values.map((value, index) => {
    if (Number.isFinite(value)) return value;
    if (index <= known[0][0]) return known[0][1];
    const last = known[known.length - 1];
    if (index >= last[0]) return last[1];
    let right = 1;
    while (known[right][0] < index) right += 1;
    const [leftIndex, leftValue] = known[right - 1];
    const [rightIndex, rightValue] = known[right];
    const t = (index - leftIndex) / (rightIndex - leftIndex);
    return leftValue + t * (rightValue - leftValue);
  });
}
