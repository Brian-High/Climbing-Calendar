export const YELLOW_GREEN = [
  [0, "#1e4a8c"],
  [0.14, "#2f74c4"],
  [0.28, "#4ade80"],
  [0.5, "#16a34a"],
  [0.62, "#86efac"],
  [0.74, "#d4e05c"],
  [0.88, "#d4a090"],
  [1, "#b85a45"],
];

export const SOURCE_COLORS = { 2: "#f59e0b", 1: "#38bdf8", 0: "#64748b" };

export const BAND_COLOR = {
  cold: "#60a5fa",
  cool: "#7dd3fc",
  right: "#4ade80",
  warm: "#d4e05c",
  hot: "#e7a08c",
};

export const SOURCE_ORDER = { forecast: 2, seasonal: 1, climate: 0, synthetic: 0 };

function hexToRgb(value) {
  const hex = value.slice(1);
  return [0, 2, 4].map((index) => Number.parseInt(hex.slice(index, index + 2), 16));
}

export function scaleColor(value, zmin = -2, zmax = 2, scale = YELLOW_GREEN) {
  const t = (Math.max(zmin, Math.min(zmax, Number(value))) - zmin) / (zmax - zmin);
  for (let index = 0; index < scale.length - 1; index += 1) {
    const [p0, c0] = scale[index];
    const [p1, c1] = scale[index + 1];
    if (t <= p1) {
      const f = p1 === p0 ? 0 : (t - p0) / (p1 - p0);
      const left = hexToRgb(c0);
      const right = hexToRgb(c1);
      const channels = left.map((channel, slot) => Math.round(channel + (right[slot] - channel) * f));
      return `#${channels.map((channel) => channel.toString(16).padStart(2, "0")).join("")}`;
    }
  }
  return scale[scale.length - 1][1];
}

export function sourceRow(series) {
  if (!series.length) return [];
  const count = series[0].length;
  const values = [];
  for (let column = 0; column < count; column += 1) {
    const counts = new Map();
    for (const row of series) {
      const source = row[column].week.source;
      counts.set(source, (counts.get(source) || 0) + 1);
    }
    let best = null;
    let bestCount = -1;
    for (const [source, hits] of counts) {
      if (hits > bestCount) {
        best = source;
        bestCount = hits;
      }
    }
    values.push(SOURCE_ORDER[best] ?? 0);
  }
  return values;
}
