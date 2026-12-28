const DAY_MS = 86400000;

export function parseISO(iso) {
  const [year, month, day] = iso.slice(0, 10).split("-").map(Number);
  return Date.UTC(year, month - 1, day);
}

export function formatISO(ms) {
  const date = new Date(ms);
  const year = date.getUTCFullYear();
  const month = String(date.getUTCMonth() + 1).padStart(2, "0");
  const day = String(date.getUTCDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

export function addDays(iso, days) {
  return formatISO(parseISO(iso) + days * DAY_MS);
}

export function daysBetween(later, earlier) {
  return Math.round((parseISO(later) - parseISO(earlier)) / DAY_MS);
}

/** Monday is 0, matching `date.weekday()`. */
export function weekdayMon0(iso) {
  return (new Date(parseISO(iso)).getUTCDay() + 6) % 7;
}

export function todayISO() {
  const now = new Date();
  const year = now.getFullYear();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

export function weekStarts(today = todayISO(), count = 52) {
  const monday = addDays(today, -weekdayMon0(today));
  return Array.from({ length: count }, (_, index) => addDays(monday, index * 7));
}

/** Day-of-year index 0–364. Leap day 366 shares the last slot with Dec 31. */
export function doyIndex(iso) {
  const year = Number(iso.slice(0, 4));
  const start = Date.UTC(year, 0, 1);
  const yday = Math.round((parseISO(iso) - start) / DAY_MS) + 1;
  return Math.min(yday, 365) - 1;
}

/** Month for a 1-based day-of-year, on the non-leap year 2025. */
export function monthFromDoy(doy) {
  return new Date(Date.UTC(2025, 0, 1) + (doy - 1) * DAY_MS).getUTCMonth() + 1;
}

export const MONTH_NAMES = [
  "Jan", "Feb", "Mar", "Apr", "May", "Jun",
  "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
];

export function formatDay(iso) {
  const date = new Date(parseISO(iso));
  return `${MONTH_NAMES[date.getUTCMonth()]} ${date.getUTCDate()}`;
}

export function formatFullDay(iso) {
  const date = new Date(parseISO(iso));
  return `${MONTH_NAMES[date.getUTCMonth()]} ${date.getUTCDate()}, ${date.getUTCFullYear()}`;
}

/** "Dec 28, 2026 – Dec 20, 2027" for the first week and the last day it covers. */
export function formatRange(startISO, endISO) {
  return `${formatFullDay(startISO)} – ${formatFullDay(endISO)}`;
}

export function monthName(iso) {
  return MONTH_NAMES[new Date(parseISO(iso)).getUTCMonth()];
}
