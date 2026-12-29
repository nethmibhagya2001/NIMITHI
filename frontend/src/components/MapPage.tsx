import { useRef } from "react";
import type { Gauge, Hazard, Info, Level, RiskDay, Shape } from "../api";
import { COLOUR, LEVEL, PART, alertsOf, nice } from "../lib";
import { Chip, Rows, Tabs } from "./Bits";
import Search from "./Search";
import SriLankaMap, { type MapHandle } from "./SriLankaMap";

const EXAMPLES = [["2017-05-23", "23 May 2017, a good day"], ["2015-09-26", "26 Sep 2015, a good day"], ["2025-01-16", "16 Jan 2025, a mixed day"], ["2008-10-18", "18 Oct 2008, false alarms"]];

function Summary({ day, hazard, info }: { day: RiskDay; hazard: Hazard; info: Info }) {
  const a = alertsOf(day, hazard), levels: Level[] = hazard === "flood" ? ["red", "amber", "yellow"] : ["amber", "yellow"];
  const hit = a.filter(d => d[hazard].happened === 1).length, all = day.divisions.filter(d => d[hazard].happened === 1).length, unknown = a.filter(d => d[hazard].happened === null).length;
  return (
    <>
      <h2>{day.live ? "Today" : nice(day.date)}</h2>
      <p className="quiet">Divisions where a {hazard} may start in the next 3 days{day.live && `, ${nice(day.date)}`}</p>
      <div className="counts">{levels.map(l => { const n = a.filter(d => d[hazard].level === l).length; return <div key={l} style={{ "--tone": COLOUR[l] } as React.CSSProperties}><b>{n}</b><span>{LEVEL[l].split(" ")[0]}</span></div>; })}</div>
      {day.live ? <p className="quiet">“No alert” does not mean safe. Most alerts are false alarms.</p>
        : day.date > info.records_until ? <p className="quiet">There are no disaster records for this day, so the result cannot be checked.</p>
        : <>
          <p>{all ? `A ${hazard} started in ${all} divisions. The alerts found ${hit} and missed ${all - hit}.` : `No new ${hazard} was recorded in the next 3 days.`}</p>
          {!!unknown && <p className="quiet">{unknown} alerts cannot be checked, because a {hazard} was already happening or the record is unclear.</p>}
          {day.part && <p className="quiet">{PART[day.part]}</p>}
        </>}
      {hazard === "landslide" && <p className="quiet">Landslide alerts are experimental: only about 1 to 3 in 100 were right in our tests.</p>}
      {day.note && <p className="error">{day.note}</p>}
    </>
  );
}

interface Props { shapes: Shape[]; names: Map<string, Shape>; day: RiskDay | null; info: Info | null; gauges: Gauge[]; hazard: Hazard; setHazard: (h: Hazard) => void; date: string; setDate: (d: string) => void; error: string; open: (id: string) => void }
export default function MapPage({ shapes, names, day, info, gauges, hazard, setHazard, date, setDate, error, open }: Props) {
  const map = useRef<MapHandle>(null);
  const pick = async (id: string) => { await map.current?.fly(id); open(id); };
  const alerts = day ? alertsOf(day, hazard) : [];
  const legend: Level[] = hazard === "flood" ? ["red", "amber", "yellow", "none"] : ["amber", "yellow", "none", "not covered"];
  return (
    <main className="page-map">
      <SriLankaMap ref={map} shapes={shapes} day={day} hazard={hazard} gauges={gauges} onPick={pick} />
      <div className="top">
        <Search divisions={day?.divisions ?? []} names={names} onPick={pick} label="Search for a division" />
        <div className="glass pill"><Tabs label="Hazard shown on the map" options={[["flood", "Floods"], ["landslide", "Landslides"]]} value={hazard} onChange={setHazard} /></div>
      </div>
      {day && <ul className="legend glass">
        {legend.map(l => <li key={l}><Chip level={l} />{LEVEL[l]}</li>)}
        {!day.live ? <li><Chip round colour="#fff" />A {hazard} started</li> : hazard === "flood" && !!gauges.length && <li><Chip round colour="#74c7f5" />River gauge</li>}
      </ul>}
      <aside className="panel glass" aria-label="Alerts">
        <section aria-live="polite">
          {error ? <><p className="error">{error}</p>{!date && <button className="ghost" onClick={() => setDate("2017-05-23")}>Open 23 May 2017</button>}</>
            : day && info ? <Summary day={day} hazard={hazard} info={info} /> : <p>{date ? "Calculating the risk for this day" : "Downloading today’s forecast"}</p>}
        </section>
        <div className="list">{day && (alerts.length ? <Rows items={alerts.slice(0, 120)} hazard={hazard} live={day.live} open={pick} /> : <p className="quiet">No alerts on this day.</p>)}</div>
        <section className="replay">
          <h3>Look at another day</h3>
          <div><button className="ghost" aria-pressed={!date} onClick={() => setDate("")}>Today</button><input type="date" aria-label="A past day" min={info?.first} max={info?.last} value={date} onChange={e => e.target.value && setDate(e.target.value)} /></div>
          <select aria-label="Example days" value={EXAMPLES.some(e => e[0] === date) ? date : ""} onChange={e => e.target.value && setDate(e.target.value)}><option value="">Example days</option>{EXAMPLES.map(([d, n]) => <option key={d} value={d}>{n}</option>)}</select>
        </section>
        <p className="phone quiet">Nimithi is a student project, not an official warning. In danger, call the DMC on <a href="tel:117">117</a>.</p>
      </aside>
      <p className="credit">Weather: Open-Meteo (CC BY 4.0). Rivers: Irrigation Department. Boundaries: Survey Department, OCHA</p>
    </main>
  );
}
