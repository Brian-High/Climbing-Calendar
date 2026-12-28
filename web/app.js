import { ALBUQUERQUE, CLIMBING_TYPES, attachDistances, filterAreas, overlapMessage, findOverlappingArea, styleOffsetForTypes, US_CENTER, withFocus } from "./js/areas.js";
import { bandDot, buildCalendar } from "./js/calendar.js";
import { BAND_COLOR, scaleColor, YELLOW_GREEN } from "./js/colors.js";
import { assessCoverage, bandStatus, sourceLabel, weatherAnswer } from "./js/coverage.js";
import { MONTH_NAMES, formatDay, todayISO, weekStarts } from "./js/dates.js";
import { DEFAULT_DISTANCE, DISTANCE_MAX, DISTANCE_MIN, DISTANCE_STOPS, formatMiles, milesForPosition, positionForMiles, positionPercent } from "./js/distance.js";
import { clear, el } from "./js/dom.js";
import { brandMark, icon } from "./js/icons.js";
import { FEATURED_AREAS, matchArea } from "./js/lookup.js";
import { createPinMap } from "./js/map.js";
import { placeErrorMessage } from "./js/places.js";
import { fetchCityClimate, fetchForecast, fetchSeasonal, lookupHits, reverseGeocode } from "./js/remote.js";
import { nextWeekAbsIndex, optimalPlusDistance, scoreWeeks } from "./js/scoring.js";
import { pyRound } from "./js/stats.js";
import { suggestionsFor, cityLabel, cleanSaved } from "./js/suggestions.js";
import { temperatureBar } from "./js/tempbar.js";
import { profileForArea, syntheticClimate, weeklySeries } from "./js/weather.js";

const LOCATION_KEY = "cwc-location";
const HIDDEN_KEY = "cwc-hidden";
const CATALOG_KEY = "cwc-catalog";
const CITY_KEY = "cwc-city-weather";
const SORTS = ["Temperature", "Trip", "Near", "A–Z"];
const ISSUE_URL = "https://github.com/Brian-High/Climbing-Calendar/issues/new";
const SORT_HELP = "Temperature ranks areas by how close next week’s temperature is to each area’s ideal. Trip uses next week’s temperature, plus 0.5σ of penalty at the max-distance slider. Near orders areas by drive distance, closest first. A–Z orders areas alphabetically.";

const COMFORT = [
  ["Match the climbing type", null],
  ["Cooler than a typical in-season day", -4],
  ["A typical in-season day", 0],
  ["Warmer than a typical in-season day", 3],
  ["Much colder", -6],
];
const SEASONS = {
  Shoulder: [3, 4, 5, 9, 10, 11],
  Spring: [3, 4, 5, 6],
  Summer: [6, 7, 8, 9],
  Fall: [9, 10, 11],
  Winter: [11, 12, 1, 2, 3],
  "All year": [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12],
};

const state = {
  areas: [],
  weather: {},
  weatherMissing: false,
  view: "welcome",
  home: null,
  focusId: null,
  near: null,
  sort: "Temperature",
  maxDistance: DEFAULT_DISTANCE,
  types: ["sport", "trad", "boulder"],
  search: "",
  catalog: "merged",
  hidden: new Set(),
  error: "",
  askHere: false,
  applied: false,
  hereToken: 0,
  cityToken: 0,
  cityBlock: null,
  cityWarning: false,
  loadingCity: false,
};

function readJSON(key) {
  try {
    return JSON.parse(localStorage.getItem(key) || "null");
  } catch {
    return null;
  }
}

function shortPlace(label) {
  const cleaned = String(label || "").split("(")[0].trim();
  return cleaned.split(",")[0].trim() || cleaned || "here";
}

function remember(place) {
  const payload = {
    kind: place.kind,
    label: place.label,
    detail: place.detail || "",
    area_id: place.area_id || "",
    lat: place.lat,
    lon: place.lon,
    query: place.query || place.label,
  };
  const next = JSON.stringify(payload);
  if (localStorage.getItem(LOCATION_KEY) !== next) localStorage.setItem(LOCATION_KEY, next);
}

function showError() {
  const node = document.querySelector("#form-error");
  if (!node) return;
  node.hidden = !state.error;
  node.textContent = state.error || "";
}

function scaleMeter() {
  const bar = el("span", { class: "scale-bar" });
  bar.style.background = `linear-gradient(90deg, ${YELLOW_GREEN.map(([, color]) => color).join(",")})`;
  return el("div", { class: "scale", "aria-hidden": "true" }, [
    el("div", { class: "scale-track" }, [
      el("span", { class: "scale-end", text: "cold" }),
      bar,
      el("span", { class: "scale-end", text: "hot" }),
    ]),
    el("div", { class: "scale-ticks" }, [el("span", { text: "ideal" })]),
  ]);
}

/* --------------------------------------------------------------------------
   Header
   -------------------------------------------------------------------------- */

function mountHeader({ search = false, onAdd = null } = {}) {
  const head = el("header", { class: "site-head" });
  const brand = el("a", { class: "brand", href: "#", "aria-label": "Climbing Calendar home" }, [
    brandMark(26),
    el("span", { class: "brand-text", text: "Climbing Calendar" }),
  ]);
  brand.addEventListener("click", (event) => {
    event.preventDefault();
    changePlace();
  });
  head.append(brand, el("span", { class: "brand-sub", text: "Western US" }), el("span", { class: "head-spacer" }));

  const actions = el("div", { class: "head-actions" });
  if (search) {
    const find = el("div", { id: "head-find", class: "head-find" });
    actions.append(find);
    mountCombo(find, {
      placeholder: "Crag, city, or ZIP",
      button: "Show",
      icon: "search",
      labelledBy: "Crag, city, or ZIP",
      compact: true,
    });
  }
  head.append(actions);
  if (onAdd) {
    const add = el("button", { type: "button", class: "btn btn-primary head-add", "aria-label": "Add a climbing area" }, [icon("plus", 16), el("span", { class: "head-add-text", text: "Add area" })]);
    add.addEventListener("click", onAdd);
    head.append(add);
  }
  return head;
}

/* --------------------------------------------------------------------------
   Combo search
   -------------------------------------------------------------------------- */

function mountCombo(parent, { label, placeholder, button, labelledBy, icon: iconName = "search", compact = false }) {
  const input = el("input", {
    type: "text",
    autocomplete: "off",
    spellcheck: "false",
    role: "combobox",
    "aria-autocomplete": "list",
    "aria-expanded": "false",
    placeholder,
    id: parent.id === "find" ? "find-input" : parent.id === "head-find" ? "head-input" : "place-input",
  });
  if (!label) input.setAttribute("aria-label", labelledBy || "Crag, city, or ZIP");
  const list = el("ul", { class: "combo-list", role: "listbox" });
  const show = el("button", { type: "button", class: "btn btn-primary combo-submit", "aria-label": button }, [el("span", { class: "combo-submit-text", text: button }), icon("arrow", 16, "combo-submit-icon")]);
  const row = el("div", { class: "combo" });
  if (iconName) row.append(icon(iconName, compact ? 16 : 18, "combo-icon"));
  row.append(input, show, list);
  let items = [];
  let highlight = 0;
  let synced = false;
  let timer = 0;
  let request = 0;

  function openList(open) {
    row.classList.toggle("is-open", open);
    input.setAttribute("aria-expanded", open && items.length ? "true" : "false");
  }

  function paintList() {
    list.replaceChildren();
    items.forEach((item, index) => {
      const choice = el("button", { type: "button", role: "option" });
      choice.setAttribute("aria-selected", index === highlight ? "true" : "false");
      choice.append(el("span", { text: item.label }), el("span", { class: "detail", text: item.detail }));
      choice.addEventListener("mousedown", (event) => {
        event.preventDefault();
        pick(item);
      });
      list.append(el("li", {}, [choice]));
    });
    openList(true);
  }

  async function refresh() {
    const value = input.value;
    const id = ++request;
    const near = state.near;
    const sameNear = near && value.trim().toLowerCase() === near.label.toLowerCase();
    let places = [];
    let zipHit = null;
    if (!sameNear && value.trim()) {
      try {
        const found = await lookupHits(value);
        if (id !== request || input.value !== value) return;
        places = found.places;
        zipHit = found.zipHit;
      } catch {
        places = [];
        zipHit = null;
      }
    }
    if (id !== request || input.value !== value) return;
    items = suggestionsFor(value, state.areas, { near, places, zipHit });
    highlight = 0;
    synced = true;
    paintList();
  }

  function pick(item) {
    if (!item) {
      openQuery(input.value);
      return;
    }
    if (item.kind === "crag") {
      const area = state.areas.find((candidate) => candidate.id === item.area_id);
      if (area) {
        openCrag(area);
        return;
      }
    }
    openPlace({
      kind: item.kind === "zip" || item.kind === "near" ? item.kind : "place",
      label: item.label,
      lat: item.lat,
      lon: item.lon,
      query: item.query || item.label,
      detail: item.detail,
      elevation_m: null,
    });
  }

  function schedule() {
    synced = false;
    window.clearTimeout(timer);
    timer = window.setTimeout(() => { refresh(); }, 270);
  }

  input.addEventListener("input", schedule);
  input.addEventListener("focus", () => { if (!synced) refresh(); });
  input.addEventListener("blur", () => { window.setTimeout(() => openList(false), 120); });
  input.addEventListener("keydown", (event) => {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      if (!items.length) return;
      highlight = (highlight + (event.key === "ArrowDown" ? 1 : items.length - 1)) % items.length;
      paintList();
    } else if (event.key === "Escape") {
      input.blur();
    } else if (event.key === "Enter") {
      event.preventDefault();
      if (synced && items.length) pick(items[highlight]);
      else openQuery(input.value);
    }
  });
  show.addEventListener("click", () => openQuery(input.value));
  if (label) parent.append(el("label", { class: "field-label", for: input.id, text: label }), row);
  else parent.append(row);
}

/* --------------------------------------------------------------------------
   Welcome
   -------------------------------------------------------------------------- */

function previewCard() {
  const weeks = weekStarts(todayISO(), 52);
  const rows = el("div", { class: "preview-rows" });
  const picks = FEATURED_AREAS.map(([areaId]) => state.areas.find((area) => area.id === areaId)).filter(Boolean).slice(0, 3);
  for (const area of picks) {
    const block = state.weather[area.id];
    const profile = profileForArea(area, block);
    const scored = scoreWeeks(profile, weeklySeries(profile, weeks, block && block.forecast, block && block.seasonal));
    const strip = el("div", { class: "strip", "aria-hidden": "true" });
    scored.forEach((cell, index) => {
      const piece = el("span");
      piece.style.background = scaleColor(cell.temp_index);
      if (index === 0) piece.className = "is-now";
      strip.append(piece);
    });
    const best = bestWindow(scored, 4);
    rows.append(el("div", { class: "preview-row" }, [
      el("div", { class: "preview-row-head" }, [
        el("span", { class: "preview-name", text: area.name }),
        el("span", { class: "preview-best", text: best ? `best ${best}` : "year at a glance" }),
      ]),
      strip,
    ]));
  }
  return el("div", { class: "preview" }, [
    el("div", { class: "preview-head" }, [
      el("span", { class: "preview-title", text: "The year, at a glance" }),
      el("span", { class: "preview-sub", text: "52 weeks" }),
    ]),
    rows,
    el("div", { class: "preview-foot" }, [
      el("span", { text: "Every crag, scored against its own ideal." }),
      scaleMeter(),
    ]),
  ]);
}

function bestWindow(scored, width) {
  let best = null;
  let bestValue = Infinity;
  for (let start = 0; start + width <= scored.length; start += 1) {
    let total = 0;
    for (let offset = 0; offset < width; offset += 1) total += Math.abs(scored[start + offset].temp_index);
    if (total < bestValue) {
      bestValue = total;
      best = start;
    }
  }
  if (best == null) return "";
  const first = formatDay(scored[best].week.week_start);
  const last = formatDay(scored[Math.min(best + width - 1, scored.length - 1)].week.week_start);
  return `${first} – ${last}`;
}

function showWelcome() {
  state.view = "welcome";
  const root = document.querySelector("#app");
  const pills = el("div", { class: "chips" });
  for (const [areaId, label] of FEATURED_AREAS) {
    const area = state.areas.find((item) => item.id === areaId);
    if (!area) continue;
    const button = el("button", { type: "button", class: "chip", text: label });
    button.addEventListener("click", () => openCrag(area));
    pills.append(button);
  }
  const browse = el("button", { type: "button", class: "link-btn" }, [icon("calendar", 16), el("span", { text: "Browse the New Mexico calendar" })]);
  browse.addEventListener("click", () => openPlace({
    kind: "place",
    label: ALBUQUERQUE.label,
    lat: ALBUQUERQUE.lat,
    lon: ALBUQUERQUE.lon,
    query: "Albuquerque, NM",
    detail: "City",
    elevation_m: null,
  }));
  const add = el("button", { type: "button", class: "link-btn" }, [icon("pin", 16), el("span", { text: "Add a climbing area" })]);
  add.addEventListener("click", () => openDialog(US_CENTER.lat, US_CENTER.lon, 4));
  const find = el("div", { id: "find", class: "search-card" });
  const heroCopy = el("div", { class: "hero" }, [
    el("p", { class: "eyebrow", text: "Climbing weather · Western US" }),
    el("h1", {}, [document.createTextNode("When is the "), el("em", { text: "rock" }), document.createTextNode(" best?")]),
    el("p", { class: "lede", text: "A year of climbing weather for Western crags and the cities you drive from. Green weeks are ideal. Blue is cold, rust is hot." }),
    find,
    el("p", { id: "here-caption", class: "hint", text: "Allow location to open the calendar on your city.", hidden: !state.askHere }),
    el("div", { id: "form-error", class: "form-error", role: "alert", hidden: !state.error, text: state.error || "" }),
    el("p", { class: "chips-label", text: "Or start from a crag" }),
    pills,
    el("div", { class: "welcome-links" }, [browse, add]),
  ]);

  root.replaceChildren(
    mountHeader(),
    el("main", { class: "wrap" }, [
      state.weatherMissing ? el("p", { class: "warn", text: "Catalog weather has not been published yet. Showing a typical year." }) : el("span"),
      el("div", { class: "hero-grid" }, [heroCopy, previewCard()]),
    ]),
  );
  mountCombo(find, {
    label: "Crag, city, or ZIP",
    placeholder: "Albuquerque, NM or 87122",
    button: "Show the weather",
  });
}

/* --------------------------------------------------------------------------
   App shell
   -------------------------------------------------------------------------- */

function showApp() {
  state.view = "app";
  const root = document.querySelector("#app");
  const title = el("h1", { id: "title" });
  const placeCopy = el("div", { class: "place-copy" }, [
    el("p", { class: "eyebrow", id: "kicker", text: "Climbing weather" }),
    title,
    el("p", { id: "caption", class: "caption" }),
  ]);

  const filters = filtersPanel();

  const sortBar = el("div", { class: "seg", id: "sort-bar", title: SORT_HELP, role: "group", "aria-label": "Sort areas" }, [
    el("span", { class: "seg-label", text: "Sort" }),
  ]);
  for (const name of SORTS) {
    sortBar.append(el("button", { type: "button", "data-sort": name, text: name }));
  }
  sortBar.addEventListener("click", (event) => {
    const button = event.target.closest("button");
    if (!button) return;
    state.sort = button.dataset.sort;
    paint();
  });

  const distance = distanceControl();

  root.replaceChildren(
    mountHeader({
      search: true,
      onAdd: () => {
        const home = state.home || ALBUQUERQUE;
        openDialog(home.lat, home.lon, 5);
      },
    }),
    el("main", { class: "app-wrap" }, [
      state.weatherMissing ? el("p", { class: "warn", text: "Catalog weather has not been published yet. Showing a typical year." }) : el("span"),
      el("div", { class: "place-bar" }, [
        placeCopy,
        el("div", { class: "place-actions" }, [filters]),
      ]),
      el("div", { class: "control-bar" }, [sortBar, distance]),
      el("div", { id: "form-error", class: "form-error", role: "alert", hidden: true }),
      el("div", { id: "coverage" }),
      el("div", { id: "results" }, [
        el("div", { id: "picks" }),
        el("h2", { id: "answer", class: "answer" }),
        el("div", { id: "table" }),
        el("p", { id: "cell-detail", class: "cell-detail", "aria-live": "polite" }),
        el("div", { class: "results-foot" }, [
          el("button", { type: "button", class: "btn btn-ghost", id: "area-details" }, [icon("layers", 16), el("span", { text: "Area details" })]),
          el("p", {
            class: "hint",
            text: "Tap any week for high, low, rain, and how far it sits from ideal.",
          }),
        ]),
        el("div", { id: "detail-table", hidden: true }),
      ]),
    ]),
  );
  document.querySelector("#area-details").addEventListener("click", openDetails);
  paint();
}

/**
 * The distance filter: a full-width row with a log-scale slider on its own
 * line, a large thumb, and the value spelled out at the end.
 */
function distanceControl() {
  const slider = el("input", {
    type: "range",
    min: "0",
    max: String(DISTANCE_STOPS.length - 1),
    step: "1",
    value: String(positionForMiles(state.maxDistance)),
    id: "distance",
    "aria-label": "Maximum distance in miles",
    "aria-valuetext": formatMiles(state.maxDistance),
  });
  const fill = el("span", { class: "distance-fill" });
  const output = el("output", { id: "distance-out", for: "distance" }, [
    document.createTextNode(String(state.maxDistance)),
    el("span", { text: " mi" }),
  ]);
  const paintFill = () => {
    fill.style.setProperty("--p", String(positionPercent(Number(slider.value)) / 100));
  };
  slider.addEventListener("input", () => {
    const miles = milesForPosition(slider.value);
    state.maxDistance = miles;
    slider.setAttribute("aria-valuetext", formatMiles(miles));
    output.firstChild.textContent = String(miles);
    paintFill();
    paint();
  });
  const track = el("div", { class: "distance-track" }, [fill, slider]);
  paintFill();
  return el("label", { class: "distance" }, [
    el("div", { class: "distance-head" }, [
      el("span", { class: "distance-label", text: "Within" }),
      output,
    ]),
    track,
    el("div", { class: "distance-ends", "aria-hidden": "true" }, [
      el("span", { text: `${DISTANCE_MIN} mi` }),
      el("span", { text: `${DISTANCE_MAX} mi` }),
    ]),
  ]);
}

function filtersPanel() {
  const home = el("input", { type: "text", class: "text-input", id: "home-filter", value: state.home ? state.home.label : "", placeholder: "Crag, city, or ZIP" });
  home.addEventListener("change", () => openQuery(home.value));
  const search = el("input", { type: "search", class: "text-input", id: "area-search", value: state.search, placeholder: "Jemez, Red Rocks…" });
  search.addEventListener("input", () => {
    state.search = search.value;
    paint();
  });
  const types = el("div", { class: "checks" });
  for (const type of CLIMBING_TYPES) {
    const input = el("input", { type: "checkbox", value: type });
    if (state.types.includes(type)) input.checked = true;
    types.append(el("label", {}, [input, document.createTextNode(type)]));
  }
  types.addEventListener("change", () => {
    state.types = [...types.querySelectorAll("input:checked")].map((input) => input.value);
    paint();
  });
  const panel = el("div", { class: "panel" }, [
    el("div", { class: "panel-field" }, [
      el("label", { for: "home-filter", text: "Home" }),
      home,
      el("p", { class: "hint", text: "Crag, city, or US ZIP code." }),
    ]),
    el("div", { class: "panel-field" }, [
      el("p", { class: "panel-legend", text: "Climbing type" }),
      types,
    ]),
    el("div", { class: "panel-field" }, [
      el("label", { for: "area-search", text: "Search areas" }),
      search,
    ]),
  ]);
  const badge = el("span", { class: "filters-badge", id: "filters-badge", hidden: true });
  const sheet = el("details", { class: "filters", id: "filters" }, [
    el("summary", {}, [icon("sliders", 16), el("span", { text: "Filters" }), badge]),
    el("div", { class: "panel-wrap" }, [
      el("div", { class: "panel" }, [
        el("div", { class: "panel-head" }, [
          el("p", { class: "panel-title", text: "Filters" }),
          el("button", { type: "button", class: "icon-btn panel-close", "aria-label": "Close filters" }, [icon("close", 16)]),
        ]),
        panel,
      ]),
    ]),
  ]);
  const close = () => {
    sheet.open = false;
    sheet.classList.remove("is-open");
    sheet.querySelector("summary").focus();
  };
  sheet.querySelector(".panel-close").addEventListener("click", close);
  /* The panel-wrap doubles as the scrim on phones: a click that lands on it
     rather than on the sheet body dismisses the sheet. */
  sheet.querySelector(".panel-wrap").addEventListener("click", (event) => {
    if (event.target === event.currentTarget) close();
  });
  sheet.addEventListener("toggle", () => {
    sheet.classList.toggle("is-open", sheet.open);
    if (sheet.open) document.addEventListener("keydown", onFiltersKey);
    else document.removeEventListener("keydown", onFiltersKey);
  });
  function onFiltersKey(event) {
    if (event.key === "Escape") close();
  }
  return sheet;
}

/** Count the filters that are narrowing the list, so the closed button can say so. */
function paintFilterBadge() {
  const badge = document.querySelector("#filters-badge");
  if (!badge) return;
  const narrowed = [];
  if (state.search.trim()) narrowed.push("search");
  if (state.types.length && state.types.length < CLIMBING_TYPES.length) narrowed.push("types");
  badge.hidden = narrowed.length === 0;
  badge.textContent = narrowed.length ? String(narrowed.length) : "";
  badge.title = narrowed.length ? `${narrowed.join(" and ")} narrowed` : "";
}

function changePlace() {
  const label = state.home ? state.home.label : "";
  state.applied = true;
  state.askHere = false;
  state.hereToken += 1;
  state.error = "";
  showWelcome();
  const input = document.querySelector("#place-input");
  if (input) {
    input.value = label;
    if (window.matchMedia("(max-width: 720px)").matches) input.focus();
  }
}

async function openQuery(raw) {
  const query = String(raw || "").replace(/\s+/g, " ").trim().replace(/^[\s,]+|[\s,]+$/g, "");
  state.error = "";
  showError();
  if (!query) {
    state.error = "Enter a crag, a city, or a ZIP code.";
    showError();
    return;
  }
  const area = matchArea(state.areas, query);
  if (area) {
    openCrag(area);
    return;
  }
  let found = { places: [], zipHit: null, failed: false };
  try {
    found = await lookupHits(query);
  } catch {
    found = { places: [], zipHit: null, failed: true };
  }
  if (found.zipHit) {
    openPlace({
      kind: "zip",
      label: found.zipHit[2],
      lat: found.zipHit[0],
      lon: found.zipHit[1],
      query: found.zipHit[2],
      detail: "ZIP",
      elevation_m: null,
    });
    return;
  }
  if (found.places.length) {
    const hit = found.places[0];
    const label = cityLabel(hit);
    openPlace({
      kind: "place",
      label,
      lat: hit.lat,
      lon: hit.lon,
      query: label,
      detail: "City",
      elevation_m: hit.elevation_m,
    });
    return;
  }
  state.error = placeErrorMessage(query, { offline: found.failed });
  showError();
}

function openCrag(area, { rememberPlace = true } = {}) {
  state.hereToken += 1;
  state.cityToken += 1;
  state.cityBlock = null;
  state.cityWarning = false;
  state.loadingCity = false;
  state.focusId = area.id;
  state.home = {
    kind: "crag",
    label: area.name,
    detail: area.region ? `Crag · ${area.region}` : "Crag",
    area_id: area.id,
    lat: area.lat,
    lon: area.lon,
    query: area.name,
  };
  state.sort = "Temperature";
  state.error = "";
  state.applied = true;
  if (rememberPlace) remember(state.home);
  showApp();
}

function openPlace(place, { rememberPlace = true } = {}) {
  state.hereToken += 1;
  state.focusId = null;
  state.home = {
    kind: place.kind || "place",
    label: place.label,
    detail: place.detail || "City",
    area_id: "",
    lat: place.lat,
    lon: place.lon,
    query: place.query || place.label,
    elevation_m: place.elevation_m ?? null,
  };
  state.sort = "Temperature";
  state.error = "";
  state.applied = true;
  state.cityBlock = null;
  if (rememberPlace) remember(state.home);
  showApp();
  loadCity(state.home);
}

function cityKey(lat, lon) {
  return `${Number(lat).toFixed(2)},${Number(lon).toFixed(2)}`;
}

function readCityCache() {
  try {
    return JSON.parse(sessionStorage.getItem(CITY_KEY) || "{}");
  } catch {
    return {};
  }
}

async function loadCity(place) {
  const key = cityKey(place.lat, place.lon);
  const token = ++state.cityToken;
  const cache = readCityCache();
  let block = cache[key];
  let warned = false;
  if (!block) {
    state.loadingCity = true;
    paint();
    const draft = {
      lat: place.lat,
      lon: place.lon,
      elevation_m: place.elevation_m ?? null,
      peak_months: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12],
      style_offset_f: 0,
    };
    const [forecast, seasonal, climate] = await Promise.all([
      fetchForecast(place.lat, place.lon).catch(() => []),
      fetchSeasonal(place.lat, place.lon).catch(() => []),
      fetchCityClimate(draft).catch(() => null),
    ]);
    if (token !== state.cityToken) return;
    const profile = climate || syntheticClimate(draft);
    warned = !climate;
    block = { forecast, seasonal, climate: profile };
    cache[key] = block;
    const keys = Object.keys(cache);
    while (keys.length > 6) delete cache[keys.shift()];
    try {
      sessionStorage.setItem(CITY_KEY, JSON.stringify(cache));
    } catch {
      /* The table still works for this page view. */
    }
  }
  if (token !== state.cityToken) return;
  state.cityBlock = block;
  state.cityWarning = warned;
  state.loadingCity = false;
  paint();
}

function paint() {
  if (state.view !== "app" || !state.home) return;
  const title = document.querySelector("#title");
  if (!title) return;
  const focus = state.focusId ? state.areas.find((area) => area.id === state.focusId) : null;
  const placeName = focus ? focus.name : shortPlace(state.home.label);
  const kicker = document.querySelector("#kicker");
  if (kicker) kicker.textContent = focus ? "Climbing weather · crag" : "Climbing weather · city";
  title.replaceChildren();
  if (focus) {
    title.append(document.createTextNode(focus.name));
  } else {
    title.append(document.createTextNode("Near "), el("span", { class: "accent", text: placeName }));
  }
  const home = state.home;
  const distanced = attachDistances(state.areas, home.lat, home.lon);
  const listed = distanced.filter((area) => state.catalog !== "mine" && !state.hidden.has(area.id));
  const nearby = listed.filter((area) => area.distance_mi != null && area.distance_mi <= state.maxDistance);
  let visible = filterAreas(nearby, { types: state.types, search: state.search });
  const focusArea = focus ? distanced.find((area) => area.id === focus.id) : null;
  if (state.catalog !== "mine") visible = withFocus(visible, focusArea, distanced);
  const distances = listed.map((area) => area.distance_mi).filter((miles) => miles != null);
  const nearest = distances.length ? Math.min(...distances) : null;
  const coverage = assessCoverage(nearby.length, visible.length, nearest, {
    place: placeName,
    maxDistance: state.maxDistance,
  });
  const typeLabel = state.types.length ? state.types.join(", ") : "all types";
  const noun = nearby.length === 1 ? "area" : "areas";
  let caption = `From ${home.label} · ${nearby.length} ${noun} within ${state.maxDistance} mi · ${typeLabel}`;
  if (state.loadingCity) caption += " · Loading weather for this place…";
  document.querySelector("#caption").textContent = caption;

  const coverageMount = document.querySelector("#coverage");
  coverageMount.replaceChildren();
  if (state.cityWarning) {
    coverageMount.append(el("p", { class: "warn", text: "Live weather did not load. Showing a typical year for this place." }));
  }
  renderCoverage(coverage, coverageMount);

  const weeks = weekStarts(todayISO(), 52);
  const scored = {};
  const profiles = {};
  for (const area of visible) {
    const block = state.weather[area.id];
    const profile = profileForArea(area, block);
    profiles[area.id] = profile;
    scored[area.id] = scoreWeeks(profile, weeklySeries(profile, weeks, block && block.forecast, block && block.seasonal));
  }
  let rows = visible.slice();
  if (state.sort === "Temperature") {
    rows.sort((a, b) => nextWeekAbsIndex(scored[a.id]) - nextWeekAbsIndex(scored[b.id]) || (a.name < b.name ? -1 : 1));
  } else if (state.sort === "Trip") {
    const rank = (area) => optimalPlusDistance(nextWeekAbsIndex(scored[area.id]), area.distance_mi, state.maxDistance, 0.5);
    rows.sort((a, b) => rank(a) - rank(b) || (a.name < b.name ? -1 : 1));
  } else if (state.sort === "Near") {
    rows.sort((a, b) => (a.distance_mi ?? 1e9) - (b.distance_mi ?? 1e9) || (a.name < b.name ? -1 : 1));
  } else {
    rows.sort((a, b) => (a.name < b.name ? -1 : a.name > b.name ? 1 : 0));
  }
  if (focusArea && rows.some((area) => area.id === focusArea.id)) {
    rows = [focusArea, ...rows.filter((area) => area.id !== focusArea.id)];
  }
  let cityAnswer = "";
  let cityBand = null;
  let cityOpt = null;
  if (!focus && state.cityBlock) {
    const cityScored = scoreWeeks(
      state.cityBlock.climate,
      weeklySeries(state.cityBlock.climate, weeks, state.cityBlock.forecast, state.cityBlock.seasonal),
    );
    if (cityScored.length) {
      cityAnswer = weatherAnswer(shortPlace(home.label), cityScored[0].week.high_f, cityScored[0].band, cityScored[0].t_opt_f);
      cityBand = cityScored[0].band;
      cityOpt = cityScored[0].t_opt_f;
    }
  }

  const showCrags = coverage.show_chart;
  document.querySelector("#sort-bar").hidden = !showCrags;
  paintFilterBadge();
  document.querySelector("#results").hidden = !showCrags && !state.cityBlock;
  for (const button of document.querySelectorAll("#sort-bar button")) {
    button.setAttribute("aria-pressed", button.dataset.sort === state.sort ? "true" : "false");
  }
  if (!showCrags && !state.cityBlock) return;
  const displayRows = showCrags ? rows : [];

  const pickLabel = state.sort === "Trip" ? "Best next week, drive included" : state.sort === "Near" ? "Closest areas" : "Best next week";
  renderPicks(displayRows, scored, showCrags && state.sort !== "A–Z" ? pickLabel : "");
  const answer = document.querySelector("#answer");
  let answerBand = null;
  if (focusArea && scored[focusArea.id]) {
    const week = scored[focusArea.id][0];
    answer.textContent = weatherAnswer(focusArea.name, week.week.high_f, week.band, week.t_opt_f);
    answerBand = week.band;
  } else {
    answer.textContent = cityAnswer;
    answerBand = cityBand;
  }
  answer.style.setProperty("--band", BAND_COLOR[answerBand] || "var(--accent)");
  const table = document.querySelector("#table");
  const details = document.querySelector("#area-details");
  const foot = document.querySelector(".results-foot");
  const cellDetail = document.querySelector("#cell-detail");
  if (foot) foot.hidden = !displayRows.length;
  if (displayRows.length) {
    table.hidden = false;
    if (details) details.hidden = false;
    if (cellDetail) cellDetail.hidden = false;
    table.replaceChildren(buildCalendar(displayRows, scored, weeks, (tip) => {
      if (cellDetail) cellDetail.textContent = tip;
    }));
    renderDetails(displayRows, profiles, scored);
  } else {
    table.replaceChildren();
    table.hidden = true;
    if (details) details.hidden = true;
    const detailBody = document.querySelector("#detail-table");
    if (detailBody) clear(detailBody);
    if (cellDetail) {
      cellDetail.textContent = "";
      cellDetail.hidden = true;
    }
  }
}

function renderCoverage(coverage, mount) {
  const open = () => {
    const home = state.home || ALBUQUERQUE;
    openDialog(home.lat, home.lon, 5);
  };
  if (coverage.prompt_add === "loud") {
    const button = el("button", { type: "button", class: "btn btn-primary" }, [icon("plus", 16), el("span", { text: "Add a climbing area" })]);
    button.addEventListener("click", open);
    mount.append(el("div", { class: "prompt is-loud" }, [
      el("div", { class: "prompt-copy" }, [
        el("h2", { text: coverage.headline }),
        el("p", { text: coverage.detail }),
      ]),
      button,
    ]));
    return;
  }
  if (coverage.prompt_add === "banner") {
    const button = el("button", { type: "button", class: "btn btn-ghost" }, [icon("plus", 16), el("span", { text: "Add a climbing area" })]);
    button.addEventListener("click", open);
    mount.append(el("div", { class: "prompt" }, [
      el("div", { class: "prompt-copy" }, [el("p", { text: `${coverage.headline} ${coverage.detail}` })]),
      button,
    ]));
    return;
  }
  if (coverage.headline) mount.append(el("p", { class: "info", text: `${coverage.headline} ${coverage.detail}` }));
}

function renderPicks(rows, scored, label) {
  const mount = document.querySelector("#picks");
  mount.replaceChildren();
  if (!label) return;
  const ranked = rows.slice(0, 3);
  if (!ranked.length) return;
  const sample = scored[ranked[0].id];
  const index = sample.length > 1 ? 1 : 0;
  mount.append(el("div", { class: "picks-head" }, [
    el("p", { class: "picks-label", text: label }),
    el("span", { class: "picks-date", text: `week of ${formatDay(sample[index].week.week_start)}` }),
  ]));
  const grid = el("div", { class: "picks" });
  ranked.forEach((area, position) => {
    const week = scored[area.id][index];
    const miles = area.distance_mi == null ? "—" : `${pyRound(area.distance_mi)} mi`;
    const status = bandStatus(week.band, week.week.high_f, week.t_opt_f);
    const card = el("button", { type: "button", class: "pick", "aria-label": `Open ${area.name}` }, [
      el("div", { class: "pick-top" }, [
        el("span", { class: "pick-index", text: String(position + 1).padStart(2, "0") }),
        el("span", { class: "pick-name", text: area.name }),
      ]),
      el("div", { class: "pick-now" }, [
        bandDot(week.band),
        el("span", { class: "band", text: status }),
        el("span", { text: `· ${pyRound(week.week.high_f)}° high` }),
        el("span", { text: `· ${miles}` }),
      ]),
      temperatureBar({ band: week.band, highF: week.week.high_f, tOptF: week.t_opt_f, sigmaF: week.sigma_f }),
      el("div", { class: "pick-meta" }, [
        el("span", { text: area.region || area.state || "" }),
        el("span", { text: area.types.join(", ") }),
      ]),
    ]);
    card.addEventListener("click", () => {
      const full = state.areas.find((candidate) => candidate.id === area.id);
      if (full) openCrag(full);
    });
    grid.append(card);
  });
  mount.append(grid);
}

function renderDetails(rows, profiles, scored) {
  const mount = document.querySelector("#detail-table");
  if (!mount) return;
  const columns = ["Area", "Region", "Miles", "Types", "Season", "Ideal high", "Next week vs ideal", "Ideal based on"];
  const head = el("thead", {}, [el("tr", {}, columns.map((name) => el("th", { scope: "col", text: name })))]);
  const body = el("tbody");
  for (const area of rows) {
    const profile = profiles[area.id];
    const week = scored[area.id] && scored[area.id].length > 1 ? scored[area.id][1] : scored[area.id] && scored[area.id][0];
    const fit = week ? bandStatus(week.band, week.week.high_f, week.t_opt_f) : "—";
    const values = [
      ["Area", area.name, "cell-name"],
      ["Region", area.region || area.state || "", ""],
      ["Miles", area.distance_mi == null ? "—" : `${pyRound(area.distance_mi)} mi`, "num"],
      ["Types", area.types.join(", "), "types"],
      ["Season", (area.peak_months || []).map((month) => MONTH_NAMES[month - 1]).join(", "), ""],
      ["Ideal high", `${pyRound(profile.t_opt_f)}°F`, "num"],
      ["Next week vs ideal", fit, "fit"],
      ["Ideal based on", sourceLabel(profile.source), ""],
    ];
    body.append(el("tr", {}, values.map(([label, value, className]) => el("td", { "data-label": label, class: className, text: String(value) }))));
  }
  mount.replaceChildren(el("table", { class: "detail-table" }, [head, body]));
}

/* --------------------------------------------------------------------------
   Area details sheet
   -------------------------------------------------------------------------- */

let sheetNode = null;

function openDetails() {
  closeSheet();
  const body = el("div", { class: "sheet-body" });
  const rendered = document.querySelector("#detail-table");
  if (rendered && rendered.firstChild) {
    body.append(...[...rendered.childNodes].map((node) => node.cloneNode(true)));
  } else {
    body.append(el("p", { class: "hint", text: "Add a nearby area to see its season and ideal high." }));
  }
  const close = el("button", { type: "button", class: "icon-btn", "aria-label": "Close area details" }, [icon("close", 16)]);
  close.addEventListener("click", closeSheet);
  sheetNode = el("div", { class: "sheet", role: "dialog", "aria-modal": "true", "aria-labelledby": "sheet-title" }, [
    el("div", { class: "sheet-panel" }, [
      el("div", { class: "sheet-head" }, [
        el("div", {}, [
          el("h2", { id: "sheet-title", text: "Area details" }),
          el("p", { text: "Distance, season, ideal high, and where each area’s target comes from." }),
        ]),
        close,
      ]),
      body,
    ]),
  ]);
  sheetNode.addEventListener("click", (event) => {
    if (event.target === sheetNode) closeSheet();
  });
  document.body.append(sheetNode);
  document.addEventListener("keydown", onSheetKey);
  document.body.style.overflow = "hidden";
}

function onSheetKey(event) {
  if (event.key === "Escape") closeSheet();
}

function closeSheet() {
  document.removeEventListener("keydown", onSheetKey);
  if (sheetNode) sheetNode.remove();
  sheetNode = null;
  document.body.style.overflow = "";
}

/* --------------------------------------------------------------------------
   Add-area dialog
   -------------------------------------------------------------------------- */

let dialogNode = null;

function openDialog(lat, lon, zoom) {
  if (dialogNode) closeDialog();
  const name = el("input", { type: "text", class: "text-input", id: "crag-name", placeholder: "Area name" });
  const typeBox = el("div", { class: "checks" });
  for (const type of CLIMBING_TYPES) {
    const input = el("input", { type: "checkbox", value: type });
    if (type === "sport") input.checked = true;
    typeBox.append(el("label", {}, [input, document.createTextNode(type)]));
  }
  const monthBox = el("div", { class: "checks" });
  MONTH_NAMES.forEach((month, index) => {
    const input = el("input", { type: "checkbox", value: String(index + 1) });
    monthBox.append(el("label", {}, [input, document.createTextNode(month)]));
  });
  const presets = el("div", { class: "pills" });
  for (const [label, months] of Object.entries(SEASONS)) {
    const button = el("button", { type: "button", class: "pill", text: label });
    button.addEventListener("click", () => {
      const chosen = new Set(months);
      for (const input of monthBox.querySelectorAll("input")) input.checked = chosen.has(Number(input.value));
    });
    presets.append(button);
  }
  const comfort = el("select", { class: "text-input", id: "comfort" });
  for (const [label] of COMFORT) comfort.append(el("option", { value: label, text: label }));
  const catalog = el("select", { class: "text-input", id: "catalog" });
  catalog.append(el("option", { value: "merged", text: "Built-in list plus mine" }));
  catalog.append(el("option", { value: "mine", text: "Only areas I add" }));
  catalog.value = state.catalog;
  catalog.addEventListener("change", () => {
    state.catalog = catalog.value;
    localStorage.setItem(CATALOG_KEY, state.catalog);
    paint();
  });
  const hide = el("div", { class: "hide-list" });
  for (const area of state.areas) {
    const input = el("input", { type: "checkbox", value: area.id });
    input.checked = state.hidden.has(area.id);
    hide.append(el("label", {}, [input, document.createTextNode(area.name)]));
  }
  hide.addEventListener("change", () => {
    state.hidden = new Set([...hide.querySelectorAll("input:checked")].map((input) => input.value));
    localStorage.setItem(HIDDEN_KEY, JSON.stringify([...state.hidden]));
    paint();
  });
  const search = el("input", { type: "search", class: "text-input", id: "place-search", placeholder: "Fontainebleau, or Red River Gorge" });
  const matches = el("ul", { class: "match-list" });
  const overlap = el("p", { class: "form-error", hidden: true, role: "alert" });
  const formError = el("p", { class: "form-error", hidden: true, role: "alert" });
  let pin = null;
  let meta = { region: "", elevation_m: null, state: "" };

  const pinMap = createPinMap({
    lat,
    lon,
    onPick: (nextLat, nextLon) => setPin(nextLat, nextLon),
  });
  const mapNode = el("div", { class: "map-frame", id: "pin-map" }, [pinMap.node]);

  function selectedTypes() {
    return [...typeBox.querySelectorAll("input:checked")].map((input) => input.value);
  }
  function selectedMonths() {
    return [...monthBox.querySelectorAll("input:checked")].map((input) => Number(input.value));
  }
  function showOverlap() {
    overlap.hidden = true;
    if (!pin) return null;
    const hit = findOverlappingArea(state.areas, pin[0], pin[1]);
    if (!hit) return null;
    overlap.hidden = false;
    overlap.textContent = overlapMessage(hit.area.name, hit.miles);
    return hit;
  }
  function setPin(nextLat, nextLon) {
    const rounded = [Math.round(nextLat * 1e5) / 1e5, Math.round(nextLon * 1e5) / 1e5];
    if (pin && Math.abs(pin[0] - rounded[0]) <= 1e-4 && Math.abs(pin[1] - rounded[1]) <= 1e-4) return;
    pin = rounded;
    showOverlap();
  }

  const searchButton = el("button", { type: "button", class: "btn btn-ghost", text: "Search" });
  searchButton.addEventListener("click", async () => {
    matches.replaceChildren();
    let hits = [];
    try {
      hits = (await lookupHits(search.value)).places;
    } catch {
      hits = [];
    }
    if (!hits.length) {
      matches.append(el("li", { text: "No matches. Try a town, park, or crag name." }));
      return;
    }
    for (const hit of hits) {
      const use = el("button", { type: "button", class: "btn btn-quiet", text: `Use ${hit.label}` });
      use.addEventListener("click", () => {
        if (!name.value.trim()) name.value = hit.name;
        meta = { region: hit.region, elevation_m: hit.elevation_m, state: hit.state };
        setPin(hit.lat, hit.lon);
        pinMap.setPin(hit.lat, hit.lon);
      });
      matches.append(el("li", {}, [el("span", { text: hit.label }), use]));
    }
  });
  const save = el("button", { type: "button", class: "btn btn-primary", text: "Propose this crag" });
  save.addEventListener("click", () => {
    const errors = [];
    const cragName = name.value.trim();
    const types = selectedTypes();
    const months = selectedMonths();
    if (!cragName) errors.push("Give the area a name.");
    if (!types.length) errors.push("Choose at least one climbing type.");
    if (!months.length) errors.push("Mark at least one in-season month. Shoulder is the usual rock season.");
    if (!pin || (pin[0] === 0 && pin[1] === 0)) errors.push("Search for the place or tap the map to drop a pin.");
    const clash = pin ? showOverlap() : null;
    if (clash) errors.push(overlap.textContent);
    if (errors.length) {
      formError.hidden = false;
      formError.textContent = errors.join(" ");
      return;
    }
    const choice = comfort.value;
    const mapped = COMFORT.find(([label]) => label === choice);
    const offset = mapped && mapped[1] != null ? mapped[1] : styleOffsetForTypes(types);
    const monthText = `${months.map((month) => MONTH_NAMES[month - 1]).join(", ")} (${months.join(", ")})`;
    const notes = [
      `style_offset_f: ${offset}`,
      `region: ${meta.region || ""}`,
      `elevation_m: ${meta.elevation_m ?? ""}`,
      `country_code: ${meta.state || ""}`,
    ].join("\n");
    const params = new URLSearchParams({
      template: "new_crag.yml",
      title: `Add crag: ${cragName}`,
      name: cragName,
      latitude: pin[0].toFixed(5),
      longitude: pin[1].toFixed(5),
      types: types.join(", "),
      months: monthText,
      comfort: `${choice} (${offset}°F)`,
      notes,
    });
    const url = `${ISSUE_URL}?${params}`;
    const opened = window.open(url, "_blank", "noopener");
    link.hidden = false;
    link.replaceChildren(document.createTextNode("If the issue did not open, "), el("a", { class: "issue-link", href: url, target: "_blank", rel: "noopener", text: "propose the crag on GitHub" }), document.createTextNode("."));
    if (opened) formError.hidden = true;
  });
  const link = el("p", { class: "hint", hidden: true });
  const close = el("button", { type: "button", class: "icon-btn", "aria-label": "Close" }, [icon("close", 16)]);
  close.addEventListener("click", closeDialog);

  dialogNode = el("div", { class: "backdrop", role: "dialog", "aria-modal": "true", "aria-labelledby": "dialog-title" }, [
    el("div", { class: "dialog" }, [
      el("div", { class: "dialog-head" }, [
        el("div", {}, [
          el("h2", { id: "dialog-title", text: "Add a climbing area" }),
          el("p", { text: "Search a place or tap the map to drop a pin. Name the crag and mark the months it is in season. Green weeks are highs near the usual high in those months." }),
        ]),
        close,
      ]),
      el("div", { class: "dialog-section" }, [
        el("h3", { text: "Place" }),
        el("div", { class: "field-row" }, [search, searchButton]),
        matches,
        mapNode,
        overlap,
      ]),
      el("div", { class: "dialog-section" }, [
        el("h3", { text: "The crag" }),
        el("label", { class: "field-label", for: "crag-name", text: "Name" }),
        name,
        el("p", { class: "field-label", text: "Climbing type" }),
        typeBox,
        el("p", { class: "field-label", text: "In-season months" }),
        presets,
        monthBox,
        el("label", { class: "field-label", for: "comfort", text: "Comfort" }),
        comfort,
        formError,
        save,
        link,
        el("p", { class: "hint", text: "This opens a GitHub issue. The crag joins the shared list once it is added to the catalog. Nothing is saved on a server for this browser." }),
      ]),
      el("div", { class: "dialog-section" }, [
        el("h3", { text: "This computer" }),
        el("label", { class: "field-label", for: "catalog", text: "Catalog" }),
        catalog,
        el("p", { class: "field-label", text: "Hide built-in areas" }),
        hide,
      ]),
    ]),
  ]);
  dialogNode.addEventListener("click", (event) => {
    if (event.target === dialogNode) closeDialog();
  });
  document.body.append(dialogNode);
  document.addEventListener("keydown", onDialogKey);
  document.body.style.overflow = "hidden";
}

function onDialogKey(event) {
  if (event.key === "Escape") closeDialog();
}

function closeDialog() {
  document.removeEventListener("keydown", onDialogKey);
  if (dialogNode) dialogNode.remove();
  dialogNode = null;
  document.body.style.overflow = "";
  paint();
}

/* --------------------------------------------------------------------------
   Boot
   -------------------------------------------------------------------------- */

function requestHere() {
  state.askHere = true;
  const caption = document.querySelector("#here-caption");
  if (caption) caption.hidden = false;
  if (!navigator.geolocation) {
    state.askHere = false;
    if (caption) caption.hidden = true;
    return;
  }
  const token = ++state.hereToken;
  navigator.geolocation.getCurrentPosition(async (position) => {
    if (token !== state.hereToken || state.view === "app") return;
    const lat = position.coords.latitude;
    const lon = position.coords.longitude;
    const label = (await reverseGeocode(lat, lon)) || "Near you";
    if (token !== state.hereToken || state.view === "app") return;
    state.near = { label, lat, lon };
    state.askHere = false;
    openPlace({
      kind: "near",
      label,
      lat,
      lon,
      query: label,
      detail: "Near you",
      elevation_m: null,
    }, { rememberPlace: false });
  }, () => {
    if (token !== state.hereToken) return;
    state.askHere = false;
    const node = document.querySelector("#here-caption");
    if (node) node.hidden = true;
  }, { enableHighAccuracy: false, timeout: 8000, maximumAge: 300000 });
}

async function boot() {
  const root = document.querySelector("#app");
  try {
    const [areaResponse, weatherResponse] = await Promise.all([
      fetch(new URL("data/areas.json", import.meta.url)),
      fetch(new URL("data/weather.json", import.meta.url)),
    ]);
    if (!areaResponse.ok) throw new Error("areas");
    state.areas = await areaResponse.json();
    if (weatherResponse.ok) {
      const payload = await weatherResponse.json();
      state.weather = payload.areas || {};
    } else {
      state.weatherMissing = true;
    }
  } catch {
    root.textContent = "The calendar data did not load.";
    return;
  }
  state.hidden = new Set(Array.isArray(readJSON(HIDDEN_KEY)) ? readJSON(HIDDEN_KEY).map(String) : []);
  const catalog = localStorage.getItem(CATALOG_KEY);
  state.catalog = catalog === "mine" ? "mine" : "merged";
  const saved = cleanSaved(readJSON(LOCATION_KEY));
  if (saved) {
    state.applied = true;
    if (saved.kind === "crag") {
      const area = state.areas.find((item) => item.id === saved.area_id);
      if (area) {
        openCrag(area, { rememberPlace: false });
        return;
      }
    }
    openPlace(saved, { rememberPlace: false });
    return;
  }
  showWelcome();
  requestHere();
}

boot();
