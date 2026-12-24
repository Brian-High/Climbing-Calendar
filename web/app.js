import { ALBUQUERQUE, CLIMBING_TYPES, attachDistances, filterAreas, overlapMessage, findOverlappingArea, styleOffsetForTypes, US_CENTER, withFocus } from "./js/areas.js";
import { assessCoverage, weatherAnswer } from "./js/coverage.js";
import { MONTH_NAMES, formatDay, todayISO, weekStarts } from "./js/dates.js";
import { FEATURED_AREAS, matchArea } from "./js/lookup.js";
import { suggestionsFor, cityLabel, cleanSaved } from "./js/suggestions.js";
import { nextWeekAbsIndex, optimalPlusDistance, scoreWeeks } from "./js/scoring.js";
import { pyFixed, pyRound } from "./js/stats.js";
import { bandDot, buildCalendar } from "./js/table.js";
import { fetchCityClimate, fetchForecast, fetchSeasonal, lookupHits, reverseGeocode } from "./js/remote.js";
import { profileForArea, syntheticClimate, weeklySeries } from "./js/weather.js";

const LOCATION_KEY = "cwc-location";
const HIDDEN_KEY = "cwc-hidden";
const CATALOG_KEY = "cwc-catalog";
const CITY_KEY = "cwc-city-weather";
const SORTS = ["Temperature", "Trip", "Near", "A–Z"];
const ISSUE_URL = "https://github.com/Brian-High/Climbing-Calendar/issues/new";
const SORT_HELP = "Temperature ranks areas by how close next week’s temperature is to each area’s ideal. Trip uses next week’s temperature, plus 0.5σ of penalty at the max-distance slider. Near orders areas by drive distance, closest first. A–Z orders areas alphabetically.";
const HERO_COLORS = ["#1e4a8c", "#2f74c4", "#4ade80", "#16a34a", "#d4e05c", "#d4a090", "#b85a45"];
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
  maxDistance: 400,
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

function el(tag, attrs = {}, children = []) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (value == null || value === false) continue;
    if (key === "class") node.className = value;
    else if (key === "text") node.textContent = value;
    else node.setAttribute(key, String(value));
  }
  for (const child of children) node.append(child);
  return node;
}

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

function hero() {
  const scale = el("div", { class: "scale", "aria-hidden": "true" });
  for (const color of HERO_COLORS) {
    const swatch = el("span");
    swatch.style.background = color;
    scale.append(swatch);
  }
  const title = el("h1");
  title.append("When is the", el("br"), el("em", { text: "rock" }), el("br"), "right?");
  return el("div", { class: "hero" }, [
    el("p", { class: "eyebrow", text: "Climbing weather · Western US" }),
    title,
    el("p", { class: "lede", text: "Green weeks are in the pocket. Blue is cold. Rust is hot. Search a crag or a city to see the year." }),
    scale,
    el("div", { class: "scale-labels" }, [el("span", { text: "cold" }), el("span", { text: "right" }), el("span", { text: "hot" })]),
  ]);
}

function mountCombo(parent, { label, placeholder, button, labelledBy }) {
  const input = el("input", {
    type: "text",
    autocomplete: "off",
    spellcheck: "false",
    role: "combobox",
    "aria-autocomplete": "list",
    "aria-expanded": "false",
    placeholder,
    id: parent.id === "find" ? "find-input" : "place-input",
  });
  if (!label) input.setAttribute("aria-label", labelledBy || "Crag, city, or ZIP");
  const list = el("ul", { class: "combo-list", role: "listbox" });
  const show = el("button", { type: "button", class: "primary", text: button });
  let items = [];
  let highlight = 0;
  let synced = false;
  let timer = 0;
  let request = 0;

  function paintList() {
    list.replaceChildren();
    input.setAttribute("aria-expanded", items.length ? "true" : "false");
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
  const row = el("div", { class: "combo" });
  row.append(input, show, list);
  if (label) parent.append(el("label", { class: "field-label", for: input.id, text: label }), row);
  else parent.append(row);
}

function showWelcome() {
  state.view = "welcome";
  const root = document.querySelector("#app");
  const pills = el("div", { class: "pills" });
  for (const [areaId, label] of FEATURED_AREAS) {
    const area = state.areas.find((item) => item.id === areaId);
    if (!area) continue;
    const button = el("button", { type: "button", class: "pill", text: label });
    button.addEventListener("click", () => openCrag(area));
    pills.append(button);
  }
  const browse = el("button", { type: "button", class: "text", text: "Browse the New Mexico calendar" });
  browse.addEventListener("click", () => openPlace({
    kind: "place",
    label: ALBUQUERQUE.label,
    lat: ALBUQUERQUE.lat,
    lon: ALBUQUERQUE.lon,
    query: "Albuquerque, NM",
    detail: "City",
    elevation_m: null,
  }));
  const add = el("button", { type: "button", class: "text", text: "Add a climbing area" });
  add.addEventListener("click", () => openDialog(US_CENTER.lat, US_CENTER.lon, 4));
  const find = el("div", { id: "welcome-find" });
  root.replaceChildren(el("main", { class: "wrap" }, [
    hero(),
    find,
    el("p", { id: "here-caption", class: "hint", text: "Allow location to open the calendar on your city.", hidden: !state.askHere }),
    el("div", { id: "form-error", class: "form-error", role: "alert", hidden: !state.error, text: state.error || "" }),
    el("p", { class: "field-label", text: "Or start from a crag" }),
    pills,
    el("div", { class: "quiet-row" }, [browse, add]),
  ]));
  mountCombo(find, {
    label: "Crag, city, or ZIP",
    placeholder: "Red Rocks, Las Vegas, or 87102",
    button: "Show the weather",
  });
  if (state.weatherMissing) {
    root.querySelector("main").prepend(el("p", { class: "warn", text: "Catalog weather has not been published yet. Showing a typical year." }));
  }
}

function showApp() {
  state.view = "app";
  const root = document.querySelector("#app");
  const titleBox = el("div", {}, [
    el("p", { class: "eyebrow", id: "kicker", text: "Climbing weather" }),
    el("h1", { id: "title" }),
    el("button", { type: "button", class: "text", id: "change", text: "Change place" }),
  ]);
  const find = el("div", { id: "find" });
  const add = el("button", { type: "button", class: "primary", text: "Add area" });
  add.addEventListener("click", () => {
    const home = state.home || ALBUQUERQUE;
    openDialog(home.lat, home.lon, 5);
  });
  const filters = filtersPanel();
  const sortBar = el("div", { class: "seg", id: "sort-bar", title: SORT_HELP, role: "group", "aria-label": "Sort" });
  for (const name of SORTS) {
    sortBar.append(el("button", { type: "button", "data-sort": name, text: name }));
  }
  sortBar.addEventListener("click", (event) => {
    const button = event.target.closest("button");
    if (!button) return;
    state.sort = button.dataset.sort;
    paint();
  });
  const slider = el("input", { type: "range", min: "50", max: "1500", step: "25", value: String(state.maxDistance), id: "distance" });
  slider.addEventListener("input", () => {
    state.maxDistance = Number(slider.value);
    const out = document.querySelector("#distance-out");
    if (out) out.textContent = slider.value;
    paint();
  });
  root.replaceChildren(el("main", { class: "app-wrap" }, [
    state.weatherMissing ? el("p", { class: "warn", text: "Catalog weather has not been published yet. Showing a typical year." }) : el("span"),
    el("div", { class: "top" }, [titleBox, find, add, filters]),
    el("div", { id: "form-error", class: "form-error", role: "alert", hidden: true }),
    el("p", { id: "caption", class: "caption" }),
    el("label", { class: "distance" }, [
      document.createTextNode("Max distance (miles) "),
      slider,
      el("span", { id: "distance-out", text: String(state.maxDistance) }),
    ]),
    el("div", { id: "coverage" }),
    sortBar,
    el("div", { id: "results" }, [
      el("div", { id: "picks" }),
      el("h2", { id: "answer", class: "answer" }),
      el("div", { id: "table" }),
      el("p", { id: "cell-detail", class: "cell-detail" }),
      el("details", { class: "details", id: "area-details" }, [el("summary", { text: "Area details" }), el("div", { id: "detail-table" })]),
    ]),
  ]));
  mountCombo(find, { placeholder: "Red Rocks or Las Vegas", button: "Show", labelledBy: "Crag, city, or ZIP" });
  document.querySelector("#change").addEventListener("click", changePlace);
  paint();
}

function filtersPanel() {
  const home = el("input", { type: "text", id: "home-filter", value: state.home ? state.home.label : "" });
  home.addEventListener("change", () => openQuery(home.value));
  const search = el("input", { type: "search", id: "area-search", value: state.search });
  search.addEventListener("input", () => {
    state.search = search.value;
    paint();
  });
  const types = el("div", { class: "checks" });
  for (const type of CLIMBING_TYPES) {
    const input = el("input", { type: "checkbox", value: type });
    if (state.types.includes(type)) input.checked = true;
    const row = el("label", {}, [input, document.createTextNode(type)]);
    types.append(row);
  }
  types.addEventListener("change", () => {
    state.types = [...types.querySelectorAll("input:checked")].map((input) => input.value);
    paint();
  });
  const panel = el("div", { class: "panel" }, [
    el("label", { text: "Home" }, [home]),
    el("p", { class: "hint", text: "Crag, city, or US ZIP code." }),
    el("p", { text: "Climbing type" }),
    types,
    el("label", { text: "Search areas" }, [search]),
  ]);
  return el("details", { class: "filters" }, [el("summary", { text: "Filters" }), panel]);
}

function changePlace() {
  const label = state.home ? state.home.label : "";
  state.applied = true;
  state.askHere = false;
  state.hereToken += 1;
  state.error = "";
  showWelcome();
  const input = document.querySelector("#place-input");
  if (input) input.value = label;
}

async function openQuery(raw) {
  const query = String(raw || "").trim().split(/\s+/).filter(Boolean).join(" ");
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
  let found = { places: [], zipHit: null };
  try {
    found = await lookupHits(query);
  } catch {
    found = { places: [], zipHit: null };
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
  state.error = `No place matched "${query}".`;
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
  document.querySelector("#kicker").textContent = focus ? "Climbing weather" : "";
  title.textContent = focus ? focus.name : `Climbing weather near ${placeName}`;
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
  let caption = `From ${home.label} · ${nearby.length} ${noun} within ${state.maxDistance} mi · ${typeLabel} · week columns start this week`;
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
  if (!focus && state.cityBlock) {
    const cityScored = scoreWeeks(
      state.cityBlock.climate,
      weeklySeries(state.cityBlock.climate, weeks, state.cityBlock.forecast, state.cityBlock.seasonal),
    );
    if (cityScored.length) {
      cityAnswer = weatherAnswer(shortPlace(home.label), cityScored[0].week.high_f, cityScored[0].band);
    }
  }

  const showCrags = coverage.show_chart;
  document.querySelector("#sort-bar").hidden = !showCrags;
  document.querySelector("#results").hidden = !showCrags && !state.cityBlock;
  for (const button of document.querySelectorAll("#sort-bar button")) {
    button.setAttribute("aria-pressed", button.dataset.sort === state.sort ? "true" : "false");
  }
  if (!showCrags && !state.cityBlock) return;
  const displayRows = showCrags ? rows : [];

  const pickLabel = state.sort === "Trip" ? "Best next week, drive included" : state.sort === "Near" ? "Closest areas" : "Best next week";
  renderPicks(displayRows, scored, showCrags && state.sort !== "A–Z" ? pickLabel : "");
  const answer = document.querySelector("#answer");
  if (focusArea && scored[focusArea.id]) {
    const week = scored[focusArea.id][0];
    answer.textContent = weatherAnswer(focusArea.name, week.week.high_f, week.band);
  } else {
    answer.textContent = cityAnswer;
  }
  const table = document.querySelector("#table");
  const details = document.querySelector("#area-details");
  const cellDetail = document.querySelector("#cell-detail");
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
    const detailTable = document.querySelector("#detail-table");
    if (detailTable) detailTable.replaceChildren();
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
    const button = el("button", { type: "button", class: "primary", text: "Add a climbing area" });
    button.addEventListener("click", open);
    mount.append(el("div", { class: "prompt" }, [
      el("h2", { text: coverage.headline }),
      el("p", { text: coverage.detail }),
      button,
    ]));
    return;
  }
  if (coverage.prompt_add === "banner") {
    const button = el("button", { type: "button", class: "ghost", text: "Add a climbing area" });
    button.addEventListener("click", open);
    mount.append(el("div", { class: "prompt" }, [
      el("p", { text: `${coverage.headline} ${coverage.detail}` }),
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
  mount.append(el("p", { class: "picks-label", text: `${label} · ${formatDay(sample[index].week.week_start)}` }));
  const grid = el("div", { class: "picks" });
  ranked.forEach((area, position) => {
    const week = scored[area.id][index];
    const miles = area.distance_mi == null ? "—" : `${pyRound(area.distance_mi)} mi`;
    const meta = el("div", { class: "pick-meta" });
    const band = week.band.charAt(0).toUpperCase() + week.band.slice(1);
    meta.append(bandDot(week.band), document.createTextNode(`${band} · ${pyRound(week.week.high_f)}° high · ${miles}`));
    grid.append(el("div", { class: "pick" }, [
      el("div", { class: "pick-index", text: String(position + 1).padStart(2, "0") }),
      el("div", {}, [
        el("div", { class: "pick-name", text: area.name }),
        meta,
        el("div", { class: "pick-region", text: `${area.region || ""} · ${area.types.join(", ")}`.replace(/^ · | · $/g, "") }),
      ]),
    ]));
  });
  mount.append(grid);
}

function renderDetails(rows, profiles, scored) {
  const mount = document.querySelector("#detail-table");
  const table = el("table", {}, [
    el("thead", {}, [el("tr", {}, ["Area", "Region", "Miles", "Types", "Season", "T_opt °F", "|σ| next week", "T_opt source"].map((name) => el("th", { text: name })))]),
  ]);
  const body = el("tbody");
  for (const area of rows) {
    const profile = profiles[area.id];
    body.append(el("tr", {}, [
      area.name,
      area.region || area.state || "",
      area.distance_mi == null ? "" : String(area.distance_mi),
      area.types.join(", "),
      (area.peak_months || []).map((month) => MONTH_NAMES[month - 1]).join(", "),
      pyFixed(profile.t_opt_f, 1),
      pyFixed(nextWeekAbsIndex(scored[area.id]), 2),
      profile.source,
    ].map((value) => el("td", { text: String(value) }))));
  }
  table.append(body);
  mount.replaceChildren(table);
}

let dialogNode = null;
let activeMap = null;

function openDialog(lat, lon, zoom) {
  if (dialogNode) closeDialog();
  const name = el("input", { type: "text", id: "crag-name" });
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
  const comfort = el("select");
  for (const [label] of COMFORT) comfort.append(el("option", { value: label, text: label }));
  const catalog = el("select");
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
  const search = el("input", { type: "search", placeholder: "Fontainebleau, or Red River Gorge" });
  const matches = el("ul", { class: "match-list" });
  const overlap = el("p", { class: "form-error", hidden: true, role: "alert" });
  const formError = el("p", { class: "form-error", hidden: true, role: "alert" });
  const mapNode = el("div", { class: "map", id: "pin-map" });
  const link = el("p", { hidden: true });
  let pin = null;
  let marker = null;
  let map = null;
  let pinIcon = null;
  let meta = { region: "", elevation_m: null, state: "" };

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
    if (map && pinIcon) {
      if (!marker) marker = globalThis.L.marker(pin, { icon: pinIcon }).addTo(map);
      else marker.setLatLng(pin);
    }
    showOverlap();
  }

  const searchButton = el("button", { type: "button", class: "ghost", text: "Search" });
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
      const use = el("button", { type: "button", class: "text", text: `Use ${hit.label}` });
      use.addEventListener("click", () => {
        if (!name.value.trim()) name.value = hit.name;
        meta = { region: hit.region, elevation_m: hit.elevation_m, state: hit.state };
        setPin(hit.lat, hit.lon);
        if (map) map.setView(pin, 8);
      });
      matches.append(el("li", {}, [el("span", { text: hit.label }), use]));
    }
  });
  const save = el("button", { type: "button", class: "primary", text: "Propose this crag" });
  save.addEventListener("click", () => {
    const errors = [];
    const cragName = name.value.trim();
    const types = selectedTypes();
    const months = selectedMonths();
    if (!cragName) errors.push("Give the area a name.");
    if (!types.length) errors.push("Choose at least one climbing type.");
    if (!months.length) errors.push("Mark at least one in-season month. Shoulder is the usual rock season.");
    if (!pin || (pin[0] === 0 && pin[1] === 0)) errors.push("Search for the place, click the map, or enter a pin.");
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
  const close = el("button", { type: "button", class: "text", text: "Close" });
  close.addEventListener("click", closeDialog);
  dialogNode = el("div", { class: "backdrop", role: "dialog", "aria-modal": "true", "aria-labelledby": "dialog-title" }, [
    el("div", { class: "dialog" }, [
      el("div", { class: "dialog-head" }, [
        el("div", {}, [
          el("h2", { id: "dialog-title", text: "Climbing areas" }),
          el("p", { text: "Search for a place or click the map to drop a pin. Name the crag and mark the months when it is in season. Green weeks are daytime highs near the usual high in those months." }),
          el("p", { class: "hint", text: "This opens a GitHub issue. The crag joins the shared list when it is added to the catalog. Nothing is saved on a server for this browser." }),
        ]),
        close,
      ]),
      el("label", { text: "Catalog" }, [catalog]),
      el("p", { text: "Hide built-in areas on this computer" }),
      hide,
      el("p", { class: "hint", text: "Proposed crags appear in the calendar after they are added to the shared list. Only areas I add hides the built-in list on this computer." }),
      el("label", { text: "Search place" }, [search]),
      searchButton,
      matches,
      el("p", { class: "hint", text: "Click the map to drop a pin. Pan across the US, or search for a place above." }),
      mapNode,
      overlap,
      el("label", { text: "Name" }, [name]),
      el("p", { text: "Climbing type" }),
      typeBox,
      el("p", { text: "In-season months" }),
      presets,
      monthBox,
      el("label", { text: "Comfort" }, [comfort]),
      formError,
      save,
      link,
    ]),
  ]);
  dialogNode.addEventListener("click", (event) => {
    if (event.target === dialogNode) closeDialog();
  });
  document.body.append(dialogNode);
  document.addEventListener("keydown", onDialogKey);
  if (!globalThis.L) {
    mapNode.textContent = "The map could not load. Check the connection and try again.";
    return;
  }
  const L = globalThis.L;
  pinIcon = L.icon({
    iconUrl: "https://unpkg.com/leaflet@1.9.4/dist/images/marker-icon.png",
    iconRetinaUrl: "https://unpkg.com/leaflet@1.9.4/dist/images/marker-icon-2x.png",
    shadowUrl: "https://unpkg.com/leaflet@1.9.4/dist/images/marker-shadow.png",
    iconSize: [25, 41],
    iconAnchor: [12, 41],
  });
  map = L.map(mapNode).setView([lat, lon], zoom);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 18,
    attribution: "&copy; OpenStreetMap",
  }).addTo(map);
  map.on("click", (event) => setPin(event.latlng.lat, event.latlng.lng));
  activeMap = map;
  window.setTimeout(() => map.invalidateSize(), 200);
}

function onDialogKey(event) {
  if (event.key === "Escape") closeDialog();
}

function closeDialog() {
  document.removeEventListener("keydown", onDialogKey);
  if (activeMap) {
    activeMap.remove();
    activeMap = null;
  }
  if (dialogNode) dialogNode.remove();
  dialogNode = null;
  paint();
}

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
