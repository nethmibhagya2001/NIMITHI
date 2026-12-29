export type Hazard = "flood" | "landslide";
export type Level = "red" | "amber" | "yellow" | "none" | "no data" | "not covered";
export interface Risk { chance: number | null; level: Level; happened: 0 | 1 | null; past: number }
export interface Division { id: string; name: string; district: string; lat: number; lon: number; rain: (number | null)[]; flood: Risk; landslide: Risk }
export interface RiskDay { date: string; live: boolean; part: "test" | "tune" | "train" | null; note: string; divisions: Division[] }
export interface Info { first: string; last: string; usual: Record<Hazard, number>; records_until: string }
export type GaugeState = "normal" | "alert" | "minor flood" | "major flood" | "unknown";
export interface Gauge { gauge: string; basin: string; level: number; alert: number | null; minor: number | null; major: number | null; state: GaugeState; time: number; old: boolean; km: number; lat: number; lon: number }
export interface Weather {
  current: { time: string; temperature_2m: number; relative_humidity_2m: number; apparent_temperature: number; is_day: number; precipitation: number; weather_code: number; pressure_msl: number; wind_speed_10m: number; wind_direction_10m: number; wind_gusts_10m: number; visibility: number | null; uv_index: number };
  hourly: { time: string[]; temperature_2m: number[]; precipitation: number[]; precipitation_probability: number[] };
  daily: { time: string[]; weather_code: number[]; temperature_2m_max: number[]; temperature_2m_min: number[]; precipitation_sum: number[]; precipitation_probability_max: number[]; sunrise: string[]; sunset: string[] };
}
export interface Local { weather: Weather | null; gauge: Gauge | null; rivers_ok: boolean; warning: { date: string; days: number; level: 0 | 1 | 2 | 3 } | null }
export interface Official { rivers: Gauge[] | null }
type Score = { caught_in_top_5pct: number };
export interface HazardResult { model: Score; simple_rule: Score; by_level: Record<string, { alerts: number; right: number | null; caught: number | null }>; errors: { test: { mae: number; rmse: number; r2: number } } }
type Year = Record<"later" | "blocks", { model: number; rule: number }>;
export interface Results { flood: HazardResult; landslide: HazardResult; years?: Record<Hazard, Year> }
export interface Shape { id: string; si?: string; ta?: string; path: string; box: [number, number, number, number] }

export async function get<T>(url: string): Promise<T> {
  let r: Response, body;
  try { r = await fetch(url); body = await r.json(); }
  catch { throw new Error("The app is not answering. Check that web_app.py is still running."); }
  if (!r.ok) throw new Error(body.error || "Something went wrong. Look at the window where web_app.py is running.");
  return body;
}

/** Weather of a division, kept for 10 minutes so that moving over the map does not ask again and again. */
const kept = new Map<string, { at: number; answer: Promise<Local> }>();
export function localWeather(id: string): Promise<Local> {
  const k = kept.get(id);
  if (k && Date.now() - k.at < 6e5) return k.answer;
  const answer = get<Local>("/api/weather?division=" + encodeURIComponent(id));
  kept.set(id, { at: Date.now(), answer });
  answer.then(x => { if (!x.weather) kept.delete(id); }, () => kept.delete(id));
  return answer;
}

/** Map outlines as flat SVG paths. One unit is 1/250 of a degree. */
export const project = (lon: number, lat: number): [number, number] => [(lon - 79.5) * 250 * 0.9906, (9.88 - lat) * 250];
export async function shapes(): Promise<Shape[]> {
  type Ring = [number, number][];
  const g = await get<{ features: { properties: { id: string; si?: string; ta?: string }; geometry: { type: string; coordinates: Ring[] | Ring[][] } }[] }>("/web/divisions.geojson");
  return g.features.map(f => {
    const rings = (f.geometry.type === "Polygon" ? f.geometry.coordinates : (f.geometry.coordinates as Ring[][]).flat()) as Ring[];
    const box: Shape["box"] = [Infinity, Infinity, -Infinity, -Infinity];
    const path = rings.map(r => "M" + r.map(p => {
      const [x, y] = project(p[0], p[1]);
      box[0] = Math.min(box[0], x); box[1] = Math.min(box[1], y); box[2] = Math.max(box[2], x); box[3] = Math.max(box[3], y);
      return x.toFixed(2) + "," + y.toFixed(2);
    }).join("L") + "Z").join("");
    return { ...f.properties, path, box };
  });
}
