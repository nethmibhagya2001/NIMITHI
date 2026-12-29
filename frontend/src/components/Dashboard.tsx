import { useEffect, useMemo, useState, type CSSProperties } from "react";
import { motion } from "motion/react";
import { ArrowLeft, Droplets, Eye, Gauge as Dial, Sunrise, Sunset, Thermometer, TriangleAlert, Umbrella, Wind } from "lucide-react";
import { localWeather, type Division, type Hazard, type Info, type Level, type Local, type RiskDay, type Shape, type Weather } from "../api";
import { COLOUR, GAUGE, LEVEL, RANK, clock, deg, nice, percent, sky } from "../lib";
import { Card, Rows, Tabs, WeatherIcon } from "./Bits";
import { Chart, type Point } from "./Charts";
import Search from "./Search";
import { Rain, sceneOf } from "./Scene";

const tone = (c: string) => ({ "--tone": c }) as CSSProperties;
const total = (a: (number | null)[]) => a.some(v => v === null) ? "–" : Math.round(a.reduce<number>((s, v) => s + v!, 0)) + " mm";

function RiskCard({ d, h, live, usual, i }: { d: Division; h: Hazard; live: boolean; usual: number; i: number }) {
  const r = d[h], title = h === "flood" ? "Flood risk, next 3 days" : "Landslide risk, next 3 days", order: Level[] = h === "flood" ? ["none", "yellow", "amber", "red"] : ["none", "yellow", "amber"];
  if (r.chance === null) return <Card title={title} i={i}><p className="say">{LEVEL[r.level]}</p>{r.level === "not covered" && <p className="quiet">Too few landslides are recorded in this district to train the model.</p>}</Card>;
  const times = r.chance / usual;
  const say = h === "landslide" && r.chance > 0.02 ? "Chances above 2% cannot be told apart." : times >= 1.5 ? `About ${Math.round(times)} times the average day.` : times <= 0.67 ? "Below the average day." : "Close to the average day.";
  return (
    <Card title={title} i={i} className={RANK[r.level] ? "lit" : ""} style={tone(RANK[r.level] ? COLOUR[r.level] : "#a9c6d8")}>
      <p className="say">{LEVEL[r.level]}</p>
      <div className="steps">{order.map((l, n) => <motion.i key={l} className={n <= order.indexOf(r.level) ? "on" : ""} initial={{ scaleX: 0 }} animate={{ scaleX: 1 }} transition={{ delay: 0.2 + n * 0.1 }} />)}</div>
      <p>Chance {percent(r.chance, h)}</p>
      <p className="quiet">{say}{h === "landslide" && " Experimental."}</p>
      {!live && r.happened !== null && <p>{r.happened ? `A ${h} did start here.` : `No new ${h} was recorded.`}</p>}
    </Card>
  );
}

function RiverCard({ x }: { x: Local }) {
  const g = x.gauge;
  if (!g) return <Card title="River level" i={2}><p className="say">{x.rivers_ok ? "No gauge nearby" : "Not available"}</p><p className="quiet">{x.rivers_ok ? "The closest official gauge is more than 30 km away." : "The Irrigation Department’s readings could not be loaded."}</p></Card>;
  const top = g.major ? Math.max(g.major * 1.08, g.level) : 0;
  return (
    <Card title="River level" i={2} style={tone(GAUGE[g.state][1])}>
      <p className="say">{g.level.toFixed(2)} m</p>
      {!!top && <div className="level"><motion.span initial={{ width: 0 }} animate={{ width: Math.max(1, g.level / top * 100) + "%" }} transition={{ delay: 0.3, duration: 0.8 }} />{(["alert", "minor", "major"] as const).map(k => g[k] && <i key={k} style={{ left: g[k]! / top * 100 + "%" }} title={`${k}: ${g[k]} m`} />)}</div>}
      <p>{GAUGE[g.state][0]}{!!top && `. Alert at ${g.alert} m, major flood at ${g.major} m`}</p>
      <p className="quiet">{g.gauge} gauge, {g.basin}, {Math.round(g.km)} km away. {g.old ? `Old reading: ${new Date(g.time).toLocaleDateString("en-GB")}` : `Read at ${clock(g.time)}`}.</p>
    </Card>
  );
}

function OfficialCard({ x }: { x: Local }) {
  const w = x.warning, title = "Official landslide warning";
  if (!w) return <Card title={title} i={3}><p className="say">Not available</p><p className="quiet">The DMC bulletin could not be loaded. Check dmc.gov.lk.</p></Card>;
  const colour = [undefined, COLOUR.yellow, COLOUR.amber, COLOUR.red][w.level];
  return (
    <Card title={title} i={3} className={colour ? "lit" : ""} style={tone(colour ?? "#a9c6d8")}>
      <p className="say" style={{ color: colour }}>{["Not listed", "Level 1, watch", "Level 2, alert", "Level 3, evacuate"][w.level]}</p>
      <p className="quiet">Newest DMC bulletin found: {nice(w.date)}{w.days > 1 && `, ${w.days} days old. It may have ended, so check dmc.gov.lk`}.</p>
    </Card>
  );
}

function Banners({ d, x, live }: { d: Division; x: Local | null; live: boolean }) {
  const out: [string, string, string][] = [], g = live && x?.gauge && !x.gauge.old ? x.gauge : null, w = live && x?.warning && x.warning.days <= 1 ? x.warning.level : 0, l = d.flood.level;
  if (g && g.state !== "normal" && g.state !== "unknown") out.push([GAUGE[g.state][1], `${g.gauge} river gauge is at ${GAUGE[g.state][0].toLowerCase()}`, `Official reading, ${Math.round(g.km)} km away: ${g.level} m. Follow the DMC, call 117.`]);
  if (w) out.push([[COLOUR.yellow, COLOUR.amber, COLOUR.red][w - 1], `Official landslide warning, level ${w}`, "Issued by the DMC. Follow their instructions, call 117."]);
  if (l === "red" || l === "amber") out.push([COLOUR[l], `${LEVEL[l]} for floods`, `Nimithi’s model, not an official warning. About ${l === "red" ? 17 : 14} in 100 alerts like this were right in our tests.${live ? " Watch the DMC’s messages." : ""}`]);
  return <>{out.map(([c, title, text]) => <motion.div key={title} role="alert" className="banner glass" style={tone(c)} initial={{ opacity: 0, y: -10 }} animate={{ opacity: 1, y: 0 }}><TriangleAlert size={28} strokeWidth={1.6} /><div><b>{title}</b><p>{text}</p></div></motion.div>)}</>;
}

type Metric = "temp" | "rain" | "chance";
const METRIC: Record<Metric, { name: string; unit: string; colour: string; key: "temperature_2m" | "precipitation" | "precipitation_probability"; bars?: boolean }> = {
  temp: { name: "Temperature", unit: " °C", colour: "#ffcf87", key: "temperature_2m" }, rain: { name: "Rain", unit: " mm", colour: "#74c7f5", key: "precipitation", bars: true }, chance: { name: "Rain chance", unit: "%", colour: "#74c7f5", key: "precipitation_probability" },
};
/** The seven days, and hour by hour for the chosen one. */
function Forecast({ w }: { w: Weather }) {
  const [pick, setPick] = useState(0), [metric, setMetric] = useState<Metric>("temp"), [span, setSpan] = useState<"day" | "week">("day");
  const D = w.daily, m = METRIC[metric], from = span === "day" ? pick * 24 : 0, to = span === "day" ? from + 24 : 168;
  const data = useMemo<Point[]>(() => w.hourly.time.slice(from, to).map((t, i) => {
    const wd = new Date(t).toLocaleDateString("en-GB", { weekday: "short" });
    return { name: `${wd} ${t.slice(11)}`, tick: span === "day" ? t.slice(11) : wd, v: w.hourly[m.key][from + i] };
  }), [w, from, to, m, span]);
  const hour = data.find(p => p.name === `${new Date(w.current.time).toLocaleDateString("en-GB", { weekday: "short" })} ${w.current.time.slice(11, 13)}:00`);
  return (
    <>
      <div className="days" role="group" aria-label="Seven day forecast">
        {D.time.map((t, i) => (
          <motion.button key={t} className="day glass" aria-pressed={span === "day" && pick === i} onClick={() => { setPick(i); setSpan("day"); }} initial={{ opacity: 0, y: 22 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.15 + i * 0.04 }} whileHover={{ y: -5 }}>
            <span>{i ? nice(t, { weekday: "short", day: "numeric" }) : "Today"}</span><WeatherIcon code={D.weather_code[i]} size={36} />
            <b>{deg(D.temperature_2m_max[i])}</b><small>Low {deg(D.temperature_2m_min[i])}</small><small className="wet">{D.precipitation_sum[i] >= 10 ? Math.round(D.precipitation_sum[i]) : D.precipitation_sum[i]} mm</small>
          </motion.button>
        ))}
      </div>
      <Card className="wide" i={5} title={span === "week" ? "The next 7 days" : pick ? nice(D.time[pick], { weekday: "long", day: "numeric", month: "long" }) : "Today, hour by hour"}
        side={<div className="tools"><Tabs label="Measure" options={[["temp", "Temperature"], ["rain", "Rain"], ["chance", "Rain chance"]]} value={metric} onChange={setMetric} /><Tabs label="Time" options={[["day", "Day"], ["week", "Week"]]} value={span} onChange={setSpan} /></div>}>
        <p className="quiet unit">{metric === "temp" ? "°C" : metric === "rain" ? "mm an hour" : "% chance of rain"}</p>
        <Chart data={data} unit={m.unit} colour={m.colour} bars={m.bars} height={372} ticks={data.filter((_, i) => span === "day" ? i % 3 === 0 : i % 24 === 12).map(p => p.name)} mark={hour && { at: hour.name, name: "now" }} label={`Hourly ${m.name.toLowerCase()}`} />
      </Card>
    </>
  );
}

function Details({ w }: { w: Weather }) {
  const c = w.current, dir = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"][Math.round(c.wind_direction_10m / 45) % 8];
  const items = [[Thermometer, "Feels like", deg(c.apparent_temperature)], [Droplets, "Humidity", c.relative_humidity_2m + "%"], [Wind, `Wind from ${dir}`, Math.round(c.wind_speed_10m) + " km/h"], [Umbrella, "Rain chance today", w.daily.precipitation_probability_max[0] + "%"],
    [Eye, "Visibility", c.visibility === null ? "–" : Math.round(c.visibility / 1000) + " km"], [Dial, "Pressure", Math.round(c.pressure_msl) + " hPa"], [Sunrise, "Sunrise", w.daily.sunrise[0].slice(11)], [Sunset, "Sunset", w.daily.sunset[0].slice(11)]] as const;
  return <Card title="Weather now" className="side" i={6}><div className="tiles">{items.map(([I, k, v]) => <div key={k}><I size={18} strokeWidth={1.6} /><b>{v}</b><span>{k}</span></div>)}</div></Card>;
}

function RainHistory({ d, day }: { d: Division; day: RiskDay }) {
  const name = (i: number) => { const t = new Date(day.date + "T00:00"); t.setDate(t.getDate() + i - 29); return t.toLocaleDateString("en-GB", { day: "numeric", month: "short" }); };
  const data = d.rain.map((v, i) => ({ v, name: name(i), tick: name(i), colour: i < 30 ? "#74c7f5" : "#ffcf87" }));
  return (
    <Card title="Rain the model used, mm a day" className="wide" i={7}>
      <Chart data={data} unit=" mm" colour="#74c7f5" bars height={290} ticks={[0, 5, 10, 15, 20, 25, 29, 32].map(name)} mark={{ at: name(29), name: day.live ? "today" : "chosen day" }} label="Daily rain, 30 days before and 3 days after" />
      <div className="sums">{[["Last 3 days", total(d.rain.slice(27, 30))], ["Last 30 days", total(d.rain.slice(0, 30))], [day.live ? "Expected, next 3 days" : "Fell in the next 3 days", total(d.rain.slice(30))]].map(([k, v]) => <div key={k}><b>{v}</b><span>{k}</span></div>)}</div>
    </Card>
  );
}

interface Props { id: string; day: RiskDay; info: Info; names: Map<string, Shape>; open: (id: string) => void; back: () => void; setScene: (s: string) => void; tick: number }
export default function Dashboard({ id, day, info, names, open, back, setScene, tick }: Props) {
  const d = day.divisions.find(x => x.id === id)!, n = names.get(id);
  const [x, setX] = useState<Local | null>(null), [error, setError] = useState("");
  useEffect(() => {
    let on = true; if (!day.live) { setX(null); setScene("cloud"); return; }
    localWeather(id).then(a => { if (on) { setX(a); setError(""); setScene(sceneOf(a.weather)); } }, e => { if (on) { setX(null); setError(e.message); setScene("cloud"); } });
    return () => { on = false; };
  }, [id, day, tick, setScene]);
  const w = x?.weather, kind = w && sky(w.current.weather_code)[0];
  const near = useMemo(() => new Map(day.divisions.filter(v => v !== d).map(v => [v, 111 * Math.hypot(v.lat - d.lat, v.lon - d.lon)] as const).sort((a, b) => a[1] - b[1]).slice(0, 6)), [day, d]);
  return (
    <main className="page-dash">
      <Rain amount={kind === "storm" ? 1.5 : kind === "rain" ? Math.min(1.5, 0.4 + w!.current.precipitation / 3) : 0} />
      <div className="top"><button className="glass pill back" onClick={back}><ArrowLeft size={18} />Map</button><Search divisions={day.divisions} names={names} onPick={open} label="Search for another division" /></div>
      <header className="hero">
        <motion.div initial={{ opacity: 0, x: -24 }} animate={{ opacity: 1, x: 0 }} transition={{ duration: 0.5 }}>
          <h1>{d.name}</h1><p className="names"><span lang="si">{n?.si}</span>{n?.si && n.ta && " · "}<span lang="ta">{n?.ta}</span></p>
          <p>{d.district} District, {nice(day.date, { weekday: "long", day: "numeric", month: "long", year: "numeric" })}</p>
        </motion.div>
        {w ? <motion.div className="now" initial={{ opacity: 0, x: 24 }} animate={{ opacity: 1, x: 0 }} transition={{ duration: 0.5 }}>
          <WeatherIcon code={w.current.weather_code} day={w.current.is_day} size={84} /><b>{deg(w.current.temperature_2m)}</b>
          <p>{sky(w.current.weather_code)[1]}. High {deg(w.daily.temperature_2m_max[0])}, low {deg(w.daily.temperature_2m_min[0])}<br /><span className="quiet">Updated {w.current.time.slice(11)}</span></p>
        </motion.div> : !day.live && <p>A replay of a past day. Live weather is hidden.</p>}
      </header>
      <Banners d={d} x={x} live={day.live} />
      <div className={"grid" + (day.live ? "" : " past")}>
        <RiskCard d={d} h="flood" live={day.live} usual={info.usual.flood} i={0} /><RiskCard d={d} h="landslide" live={day.live} usual={info.usual.landslide} i={1} />
        {day.live && (x ? <><RiverCard x={x} /><OfficialCard x={x} /></> : <Card title="Live data" className="half" i={2}>{error ? <p className="error">{error}</p> : <p className="quiet">Reading the live weather and river levels</p>}</Card>)}
        {w ? <><Forecast key={id} w={w} /><Details w={w} /></> : x && <Card title="Live weather" className="full"><p className="error">The live weather could not be downloaded. Check the internet connection and open this division again.</p></Card>}
        {!day.live && <Card title="Recorded before this day" i={2}><div className="sums two"><div><b>{d.flood.past}</b><span>Floods since 2003</span></div><div><b>{d.landslide.past}</b><span>Landslides since 2003</span></div></div></Card>}
        <RainHistory d={d} day={day} />
        <Card title="Nearby divisions, flood risk" className="side" i={8}>
          <Rows items={[...near.keys()]} hazard="flood" live={day.live} open={open} note={v => `${v.district}, ${Math.round(near.get(v)!)} km`} />
          {day.live && <div className="sums two foot"><div><b>{d.flood.past}</b><span>Floods here since 2003</span></div><div><b>{d.landslide.past}</b><span>Landslides here since 2003</span></div></div>}
        </Card>
      </div>
      <p className="quiet end">Nimithi is a student project, not an official warning. Most of its alerts are false alarms, and “no alert” does not mean safe. In danger, call the DMC on <a href="tel:117">117</a>.</p>
    </main>
  );
}
