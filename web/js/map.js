import { svgEl } from "./dom.js";
import { US_MAP } from "./usmap.js";

const { projection, bounds, scale, offset } = US_MAP;
const [MIN_X, MAX_X, MIN_Y, MAX_Y] = bounds;
const [, , VIEW_W, VIEW_H] = US_MAP.viewBox;

function radians(degrees) {
  return (degrees * Math.PI) / 180;
}

export function project(lat, lon) {
  const phi1 = radians(projection.lat1);
  const phi2 = radians(projection.lat2);
  const phi0 = radians(projection.lat0);
  const n = 0.5 * (Math.sin(phi1) + Math.sin(phi2));
  const c = Math.cos(phi1) ** 2 + 2 * n * Math.sin(phi1);
  const rho = Math.sqrt(Math.max(c - 2 * n * Math.sin(radians(lat)), 0)) / n;
  const rho0 = Math.sqrt(c - 2 * n * Math.sin(phi0)) / n;
  const theta = n * radians(lon - projection.lon0);
  const x = rho * Math.sin(theta);
  const y = rho0 - rho * Math.cos(theta);
  return [(x - MIN_X) * scale + offset[0], (MAX_Y - y) * scale + offset[1]];
}

export function unproject(x, y) {
  const phi1 = radians(projection.lat1);
  const phi2 = radians(projection.lat2);
  const phi0 = radians(projection.lat0);
  const n = 0.5 * (Math.sin(phi1) + Math.sin(phi2));
  const c = Math.cos(phi1) ** 2 + 2 * n * Math.sin(phi1);
  const rho0 = Math.sqrt(c - 2 * n * Math.sin(phi0)) / n;
  const px = (x - offset[0]) / scale + MIN_X;
  const py = (MAX_Y - (y - offset[1]) / scale);
  const rho = Math.sign(n) * Math.sqrt(px ** 2 + (rho0 - py) ** 2);
  const theta = Math.atan2(px, rho0 - py);
  const lat = Math.asin(Math.max(-1, Math.min(1, (c - (rho * n) ** 2) / (2 * n))));
  const lon = projection.lon0 + (theta / n) * (180 / Math.PI);
  return [lat * (180 / Math.PI), lon];
}

/**
 * A US outline with a draggable pin. Plain SVG, no map library.
 * Returns { node, setPin, setAreas }.
 */
export function createPinMap({ lat = 39.8, lon = -98.6, hasPin = false, onPick } = {}) {
  const svg = svgEl("svg", {
    viewBox: `0 0 ${VIEW_W} ${VIEW_H}`,
    class: "pin-map",
    role: "application",
    "aria-label": "Map of the United States. Click or drag to drop a pin.",
    tabindex: "0",
  });

  const defs = svgEl("defs");
  const glow = svgEl("radialGradient", { id: "pin-glow" });
  glow.append(
    svgEl("stop", { offset: "0%", "stop-color": "#6ee7b7", "stop-opacity": "0.5" }),
    svgEl("stop", { offset: "100%", "stop-color": "#6ee7b7", "stop-opacity": "0" }),
  );
  defs.append(glow);
  svg.append(defs);

  const land = svgEl("g", { class: "pin-map-land" });
  for (const shape of US_MAP.states) {
    land.append(svgEl("path", { d: shape.d, class: "pin-map-state" }, []));
  }
  svg.append(land);

  const pins = svgEl("g", { class: "pin-map-pins" });
  svg.append(pins);

  const marker = svgEl("g", { class: "pin-map-marker", opacity: "0" });
  const halo = svgEl("circle", { r: "26", fill: "url(#pin-glow)" });
  const stem = svgEl("path", { d: "M0 0 0 -16", class: "pin-map-stem" });
  const head = svgEl("circle", { cy: "-22", r: "6.5", class: "pin-map-head" });
  marker.append(halo, stem, head);
  svg.append(marker);

  let pin = null;
  let dragging = false;

  function place(nextLat, nextLon) {
    const [x, y] = project(nextLat, nextLon);
    marker.setAttribute("transform", `translate(${x.toFixed(2)} ${y.toFixed(2)})`);
    marker.setAttribute("opacity", "1");
  }

  function toMap(event) {
    const box = svg.getBoundingClientRect();
    const x = ((event.clientX - box.left) / box.width) * VIEW_W;
    const y = ((event.clientY - box.top) / box.height) * VIEW_H;
    return unproject(x, y);
  }

  function pick(event) {
    const [nextLat, nextLon] = toMap(event);
    if (!Number.isFinite(nextLat) || !Number.isFinite(nextLon)) return;
    pin = [nextLat, nextLon];
    place(nextLat, nextLon);
    onPick?.(nextLat, nextLon);
  }

  svg.addEventListener("pointerdown", (event) => {
    dragging = true;
    svg.setPointerCapture(event.pointerId);
    pick(event);
  });
  svg.addEventListener("pointermove", (event) => {
    if (!dragging) return;
    pick(event);
  });
  svg.addEventListener("pointerup", (event) => {
    dragging = false;
    if (svg.hasPointerCapture(event.pointerId)) svg.releasePointerCapture(event.pointerId);
  });
  svg.addEventListener("pointercancel", () => { dragging = false; });
  svg.addEventListener("keydown", (event) => {
    const stepLat = event.shiftKey ? 1 : 0.25;
    const stepLon = event.shiftKey ? 1.5 : 0.4;
    const current = pin || [lat, lon];
    const moves = {
      ArrowUp: [stepLat, 0],
      ArrowDown: [-stepLat, 0],
      ArrowLeft: [0, -stepLon],
      ArrowRight: [0, stepLon],
    };
    const move = moves[event.key];
    if (!move) return;
    event.preventDefault();
    pin = [current[0] + move[0], current[1] + move[1]];
    place(pin[0], pin[1]);
    onPick?.(pin[0], pin[1]);
  });

  place(lat, lon);
  if (!hasPin) marker.setAttribute("opacity", "0");

  return {
    node: svg,
    setPin(nextLat, nextLon) {
      if (nextLat == null || nextLon == null) return;
      pin = [nextLat, nextLon];
      place(nextLat, nextLon);
    },
    hidePin() {
      marker.setAttribute("opacity", "0");
      pin = null;
    },
  };
}
