/* Turns whatever someone typed into an ordered list of lookups.
   "Albuquerque, NM 87122" should not be sent to a city geocoder verbatim:
   the ZIP is the most precise part of it, and the state name has to be
   spelled out for the Open-Meteo geocoder. */

const STATE_NAMES = {
  AL: "Alabama", AK: "Alaska", AZ: "Arizona", AR: "Arkansas", CA: "California",
  CO: "Colorado", CT: "Connecticut", DE: "Delaware", DC: "District of Columbia",
  FL: "Florida", GA: "Georgia", HI: "Hawaii", ID: "Idaho", IL: "Illinois",
  IN: "Indiana", IA: "Iowa", KS: "Kansas", KY: "Kentucky", LA: "Louisiana",
  ME: "Maine", MD: "Maryland", MA: "Massachusetts", MI: "Michigan", MN: "Minnesota",
  MS: "Mississippi", MO: "Missouri", MT: "Montana", NE: "Nebraska", NV: "Nevada",
  NH: "New Hampshire", NJ: "New Jersey", NM: "New Mexico", NY: "New York",
  NC: "North Carolina", ND: "North Dakota", OH: "Ohio", OK: "Oklahoma", OR: "Oregon",
  PA: "Pennsylvania", RI: "Rhode Island", SC: "South Carolina", SD: "South Dakota",
  TN: "Tennessee", TX: "Texas", UT: "Utah", VT: "Vermont", VA: "Virginia",
  WA: "Washington", WV: "West Virginia", WI: "Wisconsin", WY: "Wyoming",
  PR: "Puerto Rico", VI: "Virgin Islands", GU: "Guam",
};

const ABBR_BY_NAME = new Map(Object.entries(STATE_NAMES).map(([abbr, name]) => [name.toLowerCase(), abbr]));
const ZIP_TOKEN = /(?:^|[\s,])(\d{5})(?:-\d{4})?(?=$|[\s,])/;

export const PLACE_FORMAT_HINT = "Try “Albuquerque, NM”, a ZIP like “87122”, or a crag like “Red Rocks”.";

export function stateAbbr(value) {
  const text = String(value || "").trim().replace(/\./g, "").toUpperCase();
  if (STATE_NAMES[text]) return text;
  return ABBR_BY_NAME.get(text.toLowerCase()) || "";
}

function tidy(raw) {
  return String(raw || "")
    .replace(/[\u2018\u2019]/g, "'")
    .replace(/\s+/g, " ")
    .trim()
    .replace(/^[\s,]+/, "")
    .replace(/[\s,]+$/, "");
}

function pushUnique(list, item) {
  if (!item || !item.value) return;
  const key = `${item.kind}:${item.value.toLowerCase()}`;
  if (list.some((candidate) => `${candidate.kind}:${candidate.value.toLowerCase()}` === key)) return;
  list.push(item);
}

/* Returns { text, zip, city, state, stateName, candidates }.
   `candidates` is ordered most-specific first: ZIP, then "City, State",
   then "City, ST", then the bare city, then the input as typed. */
export function parsePlaceQuery(raw) {
  const text = tidy(raw);
  const parsed = { text, zip: "", city: "", state: "", stateName: "", candidates: [] };
  if (!text) return parsed;

  let rest = text;
  const zipMatch = ZIP_TOKEN.exec(rest);
  if (zipMatch) {
    parsed.zip = zipMatch[1];
    rest = tidy(`${rest.slice(0, zipMatch.index)} ${rest.slice(zipMatch.index + zipMatch[0].length)}`);
  }

  const parts = rest.split(",").map((part) => part.trim()).filter(Boolean);
  let state = "";
  if (parts.length > 1) {
    const tail = stateAbbr(parts[parts.length - 1]);
    if (tail) {
      state = tail;
      parts.pop();
    }
  }
  let city = parts.join(", ").trim();

  if (!state && !parsed.zip) {
    const words = city.split(" ").filter(Boolean);
    if (words.length > 1) {
      const tail = stateAbbr(words[words.length - 1]);
      if (tail && tail.length === 2 && words[words.length - 1].replace(/\./g, "").length === 2) {
        state = tail;
        words.pop();
        city = words.join(" ");
      }
    }
  }

  parsed.city = city;
  parsed.state = state;
  parsed.stateName = state ? STATE_NAMES[state] : "";

  if (parsed.zip) pushUnique(parsed.candidates, { kind: "zip", value: parsed.zip });
  if (city) {
    if (state) {
      pushUnique(parsed.candidates, { kind: "place", value: `${city}, ${STATE_NAMES[state]}` });
      pushUnique(parsed.candidates, { kind: "place", value: `${city}, ${state}` });
    }
    pushUnique(parsed.candidates, { kind: "place", value: city });
  }
  if (!city || /^\d+$/.test(city)) pushUnique(parsed.candidates, { kind: "place", value: text });
  return parsed;
}

/* The label to show for a resolved ZIP: keep the city the ZIP API returns. */
export function zipLabel(city, state, zip) {
  return [city, [state, zip].filter(Boolean).join(" ")].filter(Boolean).join(", ").trim();
}

export function placeErrorMessage(query, { offline = false } = {}) {
  const shown = String(query || "").replace(/\s+/g, " ").trim();
  const head = offline
    ? `Could not look up “${shown}” — the place search did not answer.`
    : `No place matched “${shown}”.`;
  return `${head} ${PLACE_FORMAT_HINT}`;
}
