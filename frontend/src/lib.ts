import { useEffect, useState } from "react";
import type { Division, GaugeState, Hazard, Level, RiskDay } from "./api";

export const COLOUR: Record<Level, string> = { red: "#ff5a64", amber: "#ff9640", yellow: "#ffdc4a", none: "#3f7391", "no data": "#52616e", "not covered": "#1c3546" };
export const LEVEL: Record<Level, string> = { red: "Red alert", amber: "Amber alert", yellow: "Yellow alert", none: "No alert", "no data": "No weather data", "not covered": "Not covered" };
export const RANK: Partial<Record<Level, number>> = { red: 3, amber: 2, yellow: 1 };
export const GAUGE: Record<GaugeState, [string, string]> = { normal: ["Normal level", "#74c7f5"], alert: ["Alert level", COLOUR.yellow], "minor flood": ["Minor flood level", COLOUR.amber], "major flood": ["Major flood level", COLOUR.red], unknown: ["No flood limits set", "#9fb2c1"] };
export const PART = {
  test: "Test month: the model never saw this day, so this is a fair check.",
  tune: "Tuning month: this day helped to set the alert levels, so it is not a fully fair check.",
  train: "Training month: the model learned from this day, so a good result here proves little.",
};

/** Our tests showed that landslide chances above 2% cannot be trusted, so they are not shown as a number. */
export const percent = (c: number | null, h: Hazard) => c === null ? "–" : c < 0.001 ? "under 0.1%" : h === "landslide" && c > 0.02 ? "over 2%" : (c * 100).toFixed(1) + "%";
export const nice = (d: string, o: Intl.DateTimeFormatOptions = { day: "numeric", month: "long", year: "numeric" }) => new Date(d.slice(0, 10) + "T00:00").toLocaleDateString("en-GB", o);
export const deg = (v: number | null | undefined) => v === null || v === undefined ? "–" : Math.round(v) + "°";
export const clock = (t: number) => new Date(t).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", timeZone: "Asia/Colombo" });
export const alertsOf = (day: RiskDay, h: Hazard): Division[] =>
  day.divisions.filter(d => RANK[d[h].level]).sort((a, b) => RANK[b[h].level]! - RANK[a[h].level]! || b[h].chance! - a[h].chance!);

export type Sky = "clear" | "partly" | "cloud" | "fog" | "rain" | "storm";
export function sky(code: number): [Sky, string] {
  if (code <= 1) return ["clear", code ? "Mostly clear" : "Clear"];
  if (code === 2) return ["partly", "Partly cloudy"];
  if (code === 3) return ["cloud", "Cloudy"];
  if (code <= 48) return ["fog", "Fog"];
  if (code <= 57) return ["rain", "Drizzle"];
  if (code <= 67) return ["rain", code >= 65 ? "Heavy rain" : code === 63 ? "Rain" : "Light rain"];
  if (code <= 82) return ["rain", code === 82 ? "Violent showers" : code === 81 ? "Heavy showers" : "Showers"];
  return ["storm", "Thunderstorm"];
}

export function useMedia(query: string) {
  const [on, set] = useState(() => matchMedia(query).matches);
  useEffect(() => { const m = matchMedia(query), f = () => set(m.matches); m.addEventListener("change", f); return () => m.removeEventListener("change", f); }, [query]);
  return on;
}
