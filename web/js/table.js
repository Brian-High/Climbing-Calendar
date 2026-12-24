import { BAND_COLOR, scaleColor, SOURCE_COLORS, sourceRow, YELLOW_GREEN } from "./colors.js";
import { addDays, formatDay, monthName } from "./dates.js";
import { pyFixed, pyRound } from "./stats.js";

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

function cellTip(area, cell) {
  const week = cell.week;
  const versus = cell.temp_index < 0 ? "colder" : "warmer";
  const band = cell.band.charAt(0).toUpperCase() + cell.band.slice(1);
  const lines = [
    `${area.name} · week of ${formatDay(week.week_start)}`,
    `High ${pyRound(week.high_f)}°F  Low ${pyRound(week.low_f)}°F`,
    `Precip ${pyFixed(week.precip_in, 2)} in`,
    `${band} · ${pyFixed(Math.abs(cell.temp_index), 1)}σ ${versus} than ${pyRound(cell.t_opt_f)}°F optimal`,
  ];
  if (area.distance_mi != null) lines.push(`${pyRound(area.distance_mi)} mi`);
  return lines.join("\n");
}

function monthMarks(weeks) {
  const marks = new Map();
  let last = "";
  weeks.forEach((week, index) => {
    const key = week.slice(0, 7);
    if (key !== last) {
      marks.set(index, monthName(week));
      last = key;
    }
  });
  return marks;
}

export function buildCalendar(areas, scored, weeks, onSelect) {
  const wrap = el("div", { class: "cc-wrap" });
  if (weeks.length) {
    const end = formatDay(addDays(weeks[weeks.length - 1], 6));
    wrap.append(el("div", { class: "cc-title", text: `Week of ${formatDay(weeks[0])} → ${end}` }));
  }
  wrap.append(landscape(areas, scored, weeks, onSelect));
  wrap.append(portrait(areas, scored, weeks, onSelect));
  const bar = el("span", { class: "cc-bar" });
  bar.style.background = `linear-gradient(90deg, ${YELLOW_GREEN.map(([, color]) => color).join(",")})`;
  wrap.append(el("div", { class: "cc-legend" }, [
    el("span", { text: "cold" }),
    bar,
    el("span", { text: "hot" }),
  ]));
  wrap.append(el("div", { class: "cc-keys" }, [
    key("16-day forecast", "#f59e0b"),
    key("seasonal", "#38bdf8"),
    key("climate normal", "#64748b"),
  ]));
  wrap.append(el("p", {
    class: "source-legend",
    text: "Blue cold → green right → yellow-green → muted rust hot, centered on that area’s optimal. Color is temperature only. Bottom strip: amber = 16-day forecast, sky = seasonal, gray = climate normal.",
  }));
  return wrap;
}

function key(label, color) {
  const dot = el("span", { class: "cc-dot" });
  dot.style.background = color;
  const span = el("span");
  span.append(dot, document.createTextNode(label));
  return span;
}

function bindCell(node, tip, onSelect) {
  node.title = tip;
  node.tabIndex = 0;
  const show = () => onSelect?.(tip);
  node.addEventListener("click", show);
  node.addEventListener("focus", show);
}

function landscape(areas, scored, weeks, onSelect) {
  const n = weeks.length;
  const scroll = el("div", { class: "cc-scroll" });
  const table = el("table", { class: "cc-table" });
  if (n > 12) table.style.minWidth = `${124 + 20 * n}px`;
  const months = monthMarks(weeks);
  const head = el("thead");
  const monthRow = el("tr", {}, [el("th", { class: "cc-name" })]);
  const dateRow = el("tr", { class: "cc-dates" }, [el("th", { class: "cc-name" })]);
  const step = n > 8 ? 2 : 1;
  weeks.forEach((week, index) => {
    const month = months.get(index);
    const monthCell = el("th");
    if (month) monthCell.append(el("b", { text: month }));
    monthRow.append(monthCell);
    dateRow.append(el("th", { text: index % step === 0 ? String(Number(week.slice(8, 10))) : "" }));
  });
  head.append(monthRow, dateRow);
  const body = el("tbody");
  for (const area of areas) {
    const row = el("tr", {}, [el("th", { class: "cc-name", title: area.name, text: area.name })]);
    scored[area.id].forEach((cell, index) => {
      const tip = cellTip(area, cell);
      const swatch = el("div", { class: "cc-cell" });
      swatch.style.background = scaleColor(cell.temp_index);
      const td = el("td", {}, [swatch]);
      if (index === 0) td.className = "cc-start";
      bindCell(td, tip, onSelect);
      row.append(td);
    });
    body.append(row);
  }
  if (areas.length && n) {
    const sources = sourceRow(areas.map((area) => scored[area.id]));
    const row = el("tr", {}, [el("th", { class: "cc-name" })]);
    for (const value of sources) {
      const swatch = el("div", { class: "cc-src" });
      swatch.style.background = SOURCE_COLORS[value] || "#64748b";
      row.append(el("td", { title: "Data source" }, [swatch]));
    }
    body.append(row);
  }
  table.append(head, body);
  scroll.append(table);
  const land = el("div", { class: "cc-land" }, [scroll]);
  if (n > 12) land.append(el("div", { class: "cc-hint", text: "Swipe sideways to see every week." }));
  return land;
}

const PORTRAIT_WEEK_COL = 72;
const PORTRAIT_AREA_COL = 33;

function portrait(areas, scored, weeks, onSelect) {
  const scroll = el("div", { class: "cc-pscroll" });
  const table = el("table", { class: "cc-ptable" });
  table.style.minWidth = `${PORTRAIT_WEEK_COL + PORTRAIT_AREA_COL * areas.length}px`;
  const cols = el("colgroup");
  cols.append(el("col", { class: "cc-pweek-col" }));
  for (let i = 0; i < areas.length; i += 1) cols.append(el("col", { class: "cc-parea-col" }));
  const headRow = el("tr", {}, [el("th", { class: "cc-pweek" })]);
  for (const area of areas) {
    const header = el("th", { title: area.name });
    header.append(el("span", { class: "cc-parea", text: area.name }));
    headRow.append(header);
  }
  const body = el("tbody");
  const sources = areas.length && weeks.length ? sourceRow(areas.map((area) => scored[area.id])) : [];
  const months = monthMarks(weeks);
  weeks.forEach((week, index) => {
    const classes = [];
    if (index === 0) classes.push("cc-pstart");
    if (index > 0 && months.has(index)) classes.push("cc-pmonth");
    const label = el("th", { class: "cc-pweek" });
    if (sources.length) {
      const dot = el("span", { class: "cc-pdot", title: "Data source" });
      dot.style.background = SOURCE_COLORS[sources[index]] || "#64748b";
      label.append(dot);
    }
    label.append(document.createTextNode(formatDay(week)));
    const row = el("tr", { class: classes.join(" ") }, [label]);
    for (const area of areas) {
      const cell = scored[area.id][index];
      const tip = cellTip(area, cell);
      const swatch = el("div", { class: "cc-pcell" });
      swatch.style.background = scaleColor(cell.temp_index);
      const td = el("td", {}, [swatch]);
      bindCell(td, tip, onSelect);
      row.append(td);
    }
    body.append(row);
  });
  table.append(cols, el("thead", {}, [headRow]), body);
  scroll.append(table);
  const port = el("div", { class: "cc-port" }, [scroll]);
  if (areas.length > 8) port.append(el("div", { class: "cc-hint", text: "Swipe sideways to see every area." }));
  return port;
}

export function bandDot(band) {
  const dot = document.createElement("span");
  dot.className = "dot";
  dot.style.background = BAND_COLOR[band] || "#94a3b8";
  return dot;
}
