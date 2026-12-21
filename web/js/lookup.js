export const FEATURED_AREAS = [
  ["red-rocks", "Red Rocks"],
  ["joshua-tree", "Joshua Tree"],
  ["yosemite-valley", "Yosemite"],
  ["hueco-tanks", "Hueco"],
  ["indian-creek", "Indian Creek"],
  ["smith-rock", "Smith Rock"],
];

const NON_ALNUM = /[^a-z0-9]+/g;

export function normalize(text) {
  const cleaned = String(text || "").toLowerCase().replace(NON_ALNUM, " ");
  const tokens = [];
  for (const token of cleaned.split(/\s+/)) {
    if (!token) continue;
    let word = token;
    if (word.length > 3 && word.endsWith("s") && !word.endsWith("ss")) word = word.slice(0, -1);
    tokens.push(word);
  }
  return tokens.join(" ");
}

function tokenScore(name, query) {
  const queryTokens = query.split(" ").filter(Boolean);
  if (!queryTokens.length || queryTokens.some((token) => token.length < 3)) return null;
  const nameTokens = new Set(name.split(" ").filter(Boolean));
  if (queryTokens.every((token) => nameTokens.has(token))) return 60 + queryTokens.length;
  return null;
}

function strictScore(name, areaId, query) {
  if (query === name || query === areaId) return 100;
  if (query.length >= 4 && (name.startsWith(query) || areaId.startsWith(query))) return 80;
  if (name.length >= 4 && query.startsWith(name)) return 70;
  return tokenScore(name, query);
}

export function listScore(name, areaId, query) {
  if (query === name || query === areaId) return 100;
  if ((name.startsWith(query) || areaId.startsWith(query)) && query.length >= 2) {
    return query.length >= 4 ? 80 : 75;
  }
  if (name.length >= 4 && query.startsWith(name)) return 70;
  return tokenScore(name, query);
}

export function matchArea(areas, query) {
  const normalized = normalize(query);
  if (!normalized) return null;
  let best = null;
  let bestScore = 0;
  let tied = false;
  for (const area of areas) {
    const score = strictScore(normalize(area.name), normalize(area.id), normalized);
    if (score == null) continue;
    if (!best || score > bestScore) {
      best = area;
      bestScore = score;
      tied = false;
    } else if (score === bestScore) {
      tied = true;
    }
  }
  return tied ? null : best;
}

export function rankedAreas(areas, query) {
  const normalized = normalize(query);
  if (!normalized) return [];
  const scored = [];
  for (const area of areas) {
    const score = listScore(normalize(area.name), normalize(area.id), normalized);
    if (score == null) continue;
    scored.push({ area, score, key: area.name.toLowerCase() });
  }
  scored.sort((a, b) => b.score - a.score || (a.key < b.key ? -1 : a.key > b.key ? 1 : 0));
  return scored.map(({ area, score }) => ({ area, score }));
}
