const PATHS = {
  search: "M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14Zm0 0 5.5 5.5",
  pin: "M12 21s7-6.1 7-11a7 7 0 1 0-14 0c0 4.9 7 11 7 11Z M12 7.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5Z",
  sliders: "M4 7h10M18 7h2M4 17h4M12 17h8M16 4v6M8 14v6",
  close: "M6 6l12 12M18 6L6 18",
  arrow: "M5 12h13M13 6l6 6-6 6",
  chevron: "M6 9l6 6 6-6",
  check: "M4.5 12.5l5 5 10-11",
  compass: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18Zm3.6 5.4-2.2 5-5 2.2 2.2-5 5-2.2Z",
  calendar: "M4 6.5h16V20H4zM4 10.5h16M8.5 3.5v4M15.5 3.5v4",
  layers: "M12 3 3 8l9 5 9-5-9-5ZM3 13l9 5 9-5",
  plus: "M12 5v14M5 12h14",
  minus: "M5 12h14",
};

export function icon(name, size = 18, extra = "") {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("width", String(size));
  svg.setAttribute("height", String(size));
  svg.setAttribute("fill", "none");
  svg.setAttribute("stroke", "currentColor");
  svg.setAttribute("stroke-width", "1.7");
  svg.setAttribute("stroke-linecap", "round");
  svg.setAttribute("stroke-linejoin", "round");
  svg.setAttribute("aria-hidden", "true");
  if (extra) svg.setAttribute("class", extra);
  const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  path.setAttribute("d", PATHS[name] || "");
  svg.append(path);
  return svg;
}

export function brandMark(size = 28) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 32 32");
  svg.setAttribute("width", String(size));
  svg.setAttribute("height", String(size));
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("class", "brand-mark");
  const mountain = document.createElementNS("http://www.w3.org/2000/svg", "path");
  mountain.setAttribute("d", "M3 25.5 12.2 8.6l4.6 8.3 2.6-4.4L29 25.5H3Z");
  mountain.setAttribute("fill", "none");
  mountain.setAttribute("stroke", "currentColor");
  mountain.setAttribute("stroke-width", "1.8");
  mountain.setAttribute("stroke-linejoin", "round");
  const sun = document.createElementNS("http://www.w3.org/2000/svg", "circle");
  sun.setAttribute("cx", "23.2");
  sun.setAttribute("cy", "9.4");
  sun.setAttribute("r", "2.6");
  sun.setAttribute("fill", "currentColor");
  svg.append(mountain, sun);
  return svg;
}
