import { addDays, doyIndex, monthFromDoy } from "./dates.js";
import { fillNans, mean, median, nanstd, sum } from "./stats.js";

export function seasonTarget(area, doyHigh) {
  const months = new Set(area.peak_months && area.peak_months.length
    ? area.peak_months
    : [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]);
  const season = [];
  for (let index = 0; index < doyHigh.length; index += 1) {
    if (months.has(monthFromDoy(index + 1))) season.push(doyHigh[index]);
  }
  let highs = season;
  if (!highs.length || highs.every((value) => !Number.isFinite(value))) {
    highs = doyHigh.filter((value) => Number.isFinite(value));
  }
  const tOpt = median(highs) + Number(area.style_offset_f || 0);
  const sigma = Math.min(18, Math.max(12, nanstd(highs)));
  return [tOpt, sigma];
}

export function climateWeek(profile, start) {
  const indexes = [];
  for (let day = 0; day < 7; day += 1) indexes.push(doyIndex(addDays(start, day)));
  return {
    week_start: start,
    high_f: mean(indexes.map((index) => profile.doy_high[index])),
    low_f: mean(indexes.map((index) => profile.doy_low[index])),
    precip_in: sum(indexes.map((index) => profile.doy_precip[index])),
    source: "climate",
  };
}

function anomalyToF(anomaly) {
  if (anomaly == null) return 0;
  const value = Number(anomaly);
  return Math.abs(value) <= 20 ? value * 1.8 : value;
}

function seasonalWeek(rows, start, climate) {
  let weekly = null;
  let monthly = null;
  for (const row of rows) {
    const day = String(row.date).slice(0, 10);
    if (row.kind === "weekly" && Math.abs(daysBetweenSafe(day, start)) <= 3) weekly = row;
    if (row.kind === "monthly" && day.slice(0, 7) === start.slice(0, 7)) monthly = row;
  }
  const chosen = weekly || monthly;
  if (!chosen) return null;
  let precip = climate.precip_in;
  if (chosen.precip != null) {
    let raw = Number(chosen.precip);
    if (chosen.kind === "monthly") raw /= 4;
    precip = 0.5 * climate.precip_in + 0.5 * raw;
  }
  const anomaly = anomalyToF(chosen.anomaly);
  return {
    week_start: start,
    high_f: climate.high_f + anomaly,
    low_f: climate.low_f + anomaly,
    precip_in: precip,
    source: "seasonal",
  };
}

function daysBetweenSafe(a, b) {
  const [ay, am, ad] = a.split("-").map(Number);
  const [by, bm, bd] = b.split("-").map(Number);
  const left = Date.UTC(ay, am - 1, ad);
  const right = Date.UTC(by, bm - 1, bd);
  return Math.round((left - right) / 86400000);
}

function aggregateForecastWeek(days, start) {
  const end = addDays(start, 6);
  const hits = days.filter((day) => {
    const iso = String(day.date).slice(0, 10);
    return iso >= start && iso <= end;
  });
  if (hits.length < 3) return null;
  return {
    week_start: start,
    high_f: mean(hits.map((day) => Number(day.high))),
    low_f: mean(hits.map((day) => Number(day.low))),
    precip_in: sum(hits.map((day) => Number(day.precip) || 0)),
    source: "forecast",
  };
}

export function weeklySeries(profile, weeks, forecastDays, seasonalRows) {
  return weeks.map((start) => {
    let week = climateWeek(profile, start);
    if (seasonalRows && seasonalRows.length) {
      const seasonal = seasonalWeek(seasonalRows, start, week);
      if (seasonal) week = seasonal;
    }
    if (forecastDays && forecastDays.length) {
      const forecast = aggregateForecastWeek(forecastDays, start);
      if (forecast) week = forecast;
    }
    return week;
  });
}

export function syntheticClimate(area) {
  const elevation = area.elevation_m == null ? 1200 : area.elevation_m;
  const elevCool = ((elevation - 1200) / 1000) * 7.5;
  const meanHigh = 68 - elevCool - Math.max(0, area.lat - 32) * 0.35;
  const amplitude = 18 + Math.max(0, area.lat - 28) * 0.45;
  const highs = [];
  const lows = [];
  const precips = [];
  for (let doy = 1; doy <= 365; doy += 1) {
    const phase = (2 * Math.PI * (doy - 200)) / 365;
    const high = Math.min(105, Math.max(20, meanHigh + amplitude * Math.cos(phase)));
    lows.push(high - 22);
    highs.push(high);
    const monsoon = Math.exp(-0.5 * ((doy - 210) / 25) ** 2);
    const winter = Math.exp(-0.5 * ((doy - 20) / 40) ** 2);
    precips.push(0.12 + 0.45 * monsoon + 0.12 * winter);
  }
  const [tOpt, sigma] = seasonTarget(area, highs);
  return {
    t_opt_f: tOpt,
    sigma_f: sigma,
    doy_high: highs,
    doy_low: lows,
    doy_precip: precips,
    source: "synthetic",
  };
}

export function climateFromDaily(area, daily) {
  const times = daily.time || [];
  const highsIn = daily.temperature_2m_max || [];
  const lowsIn = daily.temperature_2m_min || [];
  const precipIn = daily.precipitation_sum || [];
  const groups = Array.from({ length: 365 }, () => ({ high: [], low: [], precip: [] }));
  for (let index = 0; index < times.length; index += 1) {
    const slot = doyIndex(String(times[index]).slice(0, 10));
    if (Number.isFinite(highsIn[index])) groups[slot].high.push(Number(highsIn[index]));
    if (Number.isFinite(lowsIn[index])) groups[slot].low.push(Number(lowsIn[index]));
    if (Number.isFinite(precipIn[index])) groups[slot].precip.push(Number(precipIn[index]));
  }
  const doyHigh = groups.map((group) => (group.high.length ? mean(group.high) : NaN));
  const doyLow = groups.map((group) => (group.low.length ? mean(group.low) : NaN));
  const doyPrecip = groups.map((group) => (group.precip.length ? mean(group.precip) : NaN));
  const highs = fillNans(doyHigh);
  const [tOpt, sigma] = seasonTarget(area, highs);
  return {
    t_opt_f: tOpt,
    sigma_f: sigma,
    doy_high: highs,
    doy_low: fillNans(doyLow),
    doy_precip: fillNans(doyPrecip),
    source: "climate",
  };
}

export function profileForArea(area, block) {
  const climate = block && block.climate;
  if (!climate || !climate.doy_high || climate.doy_high.length < 365) return syntheticClimate(area);
  const [tOpt, sigma] = seasonTarget(area, climate.doy_high);
  return {
    t_opt_f: tOpt,
    sigma_f: sigma,
    doy_high: climate.doy_high,
    doy_low: climate.doy_low,
    doy_precip: climate.doy_precip,
    source: climate.source || "climate",
  };
}
