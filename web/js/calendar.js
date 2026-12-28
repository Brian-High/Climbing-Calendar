import { BAND_COLOR, scaleColor, SOURCE_COLORS, sourceRow, YELLOW_GREEN } from "./colors.js";
import { bandStatus } from "./coverage.js";
import { addDays, formatDay, formatRange, monthName } from "./dates.js";
import { el } from "./dom.js";
import { pyFixed, pyRound } from "./stats.js";

const PORTRAIT_WEEK_COL = 48;
const PORTRAIT_AREA_COL = 33;

function cellTip(area, cell) {
  const week = cell.week;
  const lines = [
    `${area.name} · week of ${formatDay(week.week_start)}`,
    `High ${pyRound(week.high_f)}°F  Low ${pyRound(week.low_f)}°F`,
    `Precip ${pyFixed(week.precip_in, 2)} in`,
    `${bandStatus(cell.band, week.high_f, cell.t_opt_f)} · ideal ${pyRound(cell.t_opt_f)}°F`,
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

function monthSpans(weeks) {
  const spans = [];
  let last = "";
  weeks.forEach((week) => {
    const key = week.slice(0, 7);
    if (key !== last) {
      spans.push({ label: monthName(week), span: 1, start: week });
      last = key;
    } else {
      spans[spans.length - 1].span += 1;
    }
  });
  return spans;
}

function bindCell(node, tip, onSelect) {
  node.title = tip;
  node.tabIndex = 0;
  node.setAttribute("role", "gridcell");
  node.dataset.tip = tip;
  const show = () => onSelect?.(tip);
  node.addEventListener("click", show);
  node.addEventListener("focus", show);
}

function head(weeks) {
  const wrap = el("div", { class: "cal-head" });
  const copy = el("div", { class: "cal-head-copy" });
  if (weeks.length) {
    const end = addDays(weeks[weeks.length - 1], 6);
    const count = weeks.length;
    copy.append(el("p", { class: "cal-title" }, [
      el("span", { class: "cal-range", text: formatRange(weeks[0], end) }),
      el("span", { class: "cal-count", text: `${count} weeks` }),
    ]));
  }
  copy.append(el("p", { class: "cal-sub" }, [
    el("span", { class: "only-land", text: "One row per area, one column per week. Color is the high against that area’s ideal." }),
    el("span", { class: "only-port", text: "One row per week, one column per area. Color is the high against that area’s ideal." }),
  ]));
  wrap.append(copy);

  const bar = el("span", { class: "scale-bar" });
  bar.style.background = `linear-gradient(90deg, ${YELLOW_GREEN.map(([, color]) => color).join(",")})`;
  wrap.append(el("div", { class: "scale" }, [
    el("div", { class: "scale-track" }, [
      el("span", { class: "scale-end", text: "cold" }),
      bar,
      el("span", { class: "scale-end", text: "hot" }),
    ]),
    el("div", { class: "scale-ticks" }, [
      el("span", { text: "ideal" }),
    ]),
  ]));
  return wrap;
}

function landscape(areas, scored, weeks, onSelect) {
  const n = weeks.length;
  const scroll = el("div", { class: "cc-scroll" });
  const table = el("table", { class: "cc-table" });
  if (n > 12) table.style.minWidth = `${132 + 20 * n}px`;
  /* Fixed layout with an explicit colgroup: every week column is exactly the
     same width, and the month row's colspans land on those same edges. */
  const cols = el("colgroup");
  cols.append(el("col", { class: "cc-name-col" }));
  for (let index = 0; index < n; index += 1) cols.append(el("col", { class: "cc-week-col" }));
  const spans = monthSpans(weeks);
  const head = el("thead");
  const monthRow = el("tr", { class: "cc-months" }, [el("th", { class: "cc-name", text: "Area" })]);
  for (const block of spans) {
    const cell = el("th", { colspan: block.span, scope: "col" });
    cell.append(el("span", { text: block.label }));
    monthRow.append(cell);
  }
  const dateRow = el("tr", { class: "cc-dates" }, [el("th", { class: "cc-name", text: "Week of" })]);
  const step = n > 8 ? 2 : 1;
  weeks.forEach((week, index) => {
    dateRow.append(el("th", { scope: "col", text: index % step === 0 ? String(Number(week.slice(8, 10))) : "" }));
  });
  head.append(monthRow, dateRow);
  const body = el("tbody");
  for (const area of areas) {
    const row = el("tr", {}, [el("th", { class: "cc-name", scope: "row", title: area.name, text: area.name })]);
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
    const row = el("tr", { class: "cc-source-row" }, [el("th", { class: "cc-name", scope: "row", text: "Data source" })]);
    for (const value of sources) {
      const swatch = el("div", { class: "cc-src" });
      swatch.style.background = SOURCE_COLORS[value] || "#64748b";
      row.append(el("td", { title: "Data source" }, [swatch]));
    }
    body.append(row);
  }
  table.append(cols, head, body);
  scroll.append(table);
  const land = el("div", { class: "cc-land" }, [scroll]);
  if (n > 12) {
    land.append(el("div", { class: "cc-hint" }, [
      el("span", { class: "only-land", text: "Scroll sideways to see every week." }),
      el("span", { class: "only-port", text: "Swipe sideways to see every week." }),
    ]));
  }
  return land;
}

function portrait(areas, scored, weeks, onSelect) {
  const scroll = el("div", { class: "cc-pscroll" });
  const table = el("table", { class: "cc-ptable" });
  table.style.minWidth = `${PORTRAIT_WEEK_COL + PORTRAIT_AREA_COL * areas.length}px`;
  const cols = el("colgroup");
  cols.append(el("col", { class: "cc-pweek-col" }));
  for (let i = 0; i < areas.length; i += 1) cols.append(el("col", { class: "cc-parea-col" }));
  const headRow = el("tr", {}, [el("th", { class: "cc-pweek", text: "Week" })]);
  for (const area of areas) {
    const header = el("th", { scope: "col", title: area.name });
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
    const label = el("th", { class: "cc-pweek", scope: "row" });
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
  if (areas.length > 9) {
    port.append(el("div", { class: "cc-hint" }, [
      el("span", { class: "only-land", text: "Scroll sideways to see every area." }),
      el("span", { class: "only-port", text: "Swipe sideways to see every area." }),
    ]));
  }
  return port;
}

function key(label, color) {
  const dot = el("span", { class: "cc-dot" });
  dot.style.background = color;
  return el("span", { class: "cc-key" }, [dot, document.createTextNode(label)]);
}

export function buildCalendar(areas, scored, weeks, onSelect) {
  const wrap = el("div", { class: "cal" });
  wrap.append(head(weeks));
  const body = el("div", { class: "cal-body" });
  body.append(landscape(areas, scored, weeks, onSelect));
  body.append(portrait(areas, scored, weeks, onSelect));
  wrap.append(body);
  wrap.append(el("div", { class: "cal-foot" }, [
    el("div", { class: "cc-keys" }, [
      key("16-day forecast", SOURCE_COLORS[2]),
      key("seasonal", SOURCE_COLORS[1]),
      key("climate normal", SOURCE_COLORS[0]),
    ]),
    el("p", {
      class: "cal-note",
      text: "Color is temperature only, centered on each area’s ideal. The strip under the grid marks where the number came from.",
    }),
  ]));
  return wrap;
}

export function bandDot(band) {
  const dot = document.createElement("span");
  dot.className = "dot";
  dot.style.background = BAND_COLOR[band] || "#94a3b8";
  return dot;
}
