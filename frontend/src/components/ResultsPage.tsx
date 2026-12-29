import { useEffect, useState } from "react";
import { motion } from "motion/react";
import { get, type HazardResult, type Results } from "../api";
import { COLOUR } from "../lib";
import { Card, Chip } from "./Bits";

const p0 = (v: number) => Math.round(v * 100) + "%", p1 = (v: number | null) => v === null ? "–" : (v * 100).toFixed(1) + "%";
function Pair({ name, model, rule }: { name: string; model: number; rule: number }) {
  return (
    <div className="pair"><p>{name}</p>
      {([["Nimithi", model, "gold"], ["Rain rule", rule, ""]] as const).map(([k, v, c]) => <div key={k}><span>{k}</span><i><motion.b className={c} initial={{ width: 0 }} animate={{ width: v * 100 + "%" }} transition={{ duration: 0.8, delay: 0.2 }} /></i><em>{p0(v)}</em></div>)}
    </div>
  );
}
const levels = (x: HazardResult, h: string) => (["yellow", "amber", "red"] as const).filter(k => x.by_level[k].alerts).map(k => (
  <tr key={h + k}><td><Chip colour={COLOUR[k]} /> {h}, {k}{k !== "red" && " or higher"}</td><td>{x.by_level[k].alerts.toLocaleString("en-GB")}</td><td>{p1(x.by_level[k].right)}</td><td>{p1(x.by_level[k].caught)}</td></tr>));

export default function ResultsPage() {
  const [r, setR] = useState<Results | null>(null), [error, setError] = useState("");
  useEffect(() => { get<Results>("/api/results").then(setR, e => setError(e.message)); }, []);
  return (
    <main className="page-results">
      <header><h1>How good is the model?</h1><p>Disaster days found when Nimithi and a simple rain rule each mark the riskiest 5% of cases.</p></header>
      {error && <p className="error">{error}</p>}
      {r && <div className="grid">
        <Card title="On the test months" className="six"><Pair name="Floods" model={r.flood.model.caught_in_top_5pct} rule={r.flood.simple_rule.caught_in_top_5pct} /><Pair name="Landslides" model={r.landslide.model.caught_in_top_5pct} rule={r.landslide.simple_rule.caught_in_top_5pct} /></Card>
        {r.years && <Card title="On years it never saw, 2023 to 2026" className="six" i={1}><Pair name="Floods" {...r.years.flood.later} /><Pair name="Landslides" {...r.years.landslide.later} /></Card>}
        {r.years && <Card title="On each block of years in turn" className="six" i={2}><Pair name="Floods" {...r.years.flood.blocks} /><Pair name="Landslides" {...r.years.landslide.blocks} /><p className="quiet">The model was trained again without the years it is tested on. The landslide model is weaker here, so its alerts are experimental.</p></Card>}
        <Card title="Error scores on the test months" className="six" i={3}>
          <div className="scroll"><table><thead><tr><th>Hazard</th><th>MAE</th><th>RMSE</th><th>R²</th></tr></thead><tbody>{([["Floods", r.flood], ["Landslides", r.landslide]] as const).map(([n, x]) => <tr key={n}><td>{n}</td><td>{x.errors.test.mae.toFixed(3)}</td><td>{x.errors.test.rmse.toFixed(3)}</td><td>{x.errors.test.r2.toFixed(3)}</td></tr>)}</tbody></table></div>
          <p className="quiet">MAE and RMSE look small because disasters are rare. The tests used rain that really fell, so results with a real forecast will be lower.</p>
        </Card>
        <Card title="How often are the alerts right?" className="full" i={4}>
          <p className="quiet">Higher levels are right more often but catch fewer disasters. Most alerts are still false alarms.</p>
          <div className="scroll"><table><thead><tr><th>Level</th><th>Alerts in test months</th><th>Were right</th><th>Disaster days caught</th></tr></thead><tbody>{levels(r.flood, "Flood")}{levels(r.landslide, "Landslide")}</tbody></table></div>
        </Card>
      </div>}
    </main>
  );
}
