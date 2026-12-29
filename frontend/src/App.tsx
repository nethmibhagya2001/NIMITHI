import { useCallback, useEffect, useMemo, useState } from "react";
import { AnimatePresence, MotionConfig, motion } from "motion/react";
import { BarChart3, LayoutDashboard, Map as MapIcon } from "lucide-react";
import { get, shapes as readShapes, type Hazard, type Info, type Official, type RiskDay, type Shape } from "./api";
import { alertsOf } from "./lib";
import Dashboard from "./components/Dashboard";
import Loader, { Mark } from "./components/Loader";
import MapPage from "./components/MapPage";
import ResultsPage from "./components/ResultsPage";
import Scene from "./components/Scene";

const readHash = () => { try { return decodeURIComponent(location.hash.slice(1)); } catch { return ""; } };
const go = (to: string) => { location.hash = encodeURIComponent(to); };

export default function App() {
  const [ready, setReady] = useState(false), [step, setStep] = useState({ text: "Opening the map", part: 0.05 });
  const [info, setInfo] = useState<Info | null>(null), [shapes, setShapes] = useState<Shape[]>([]), [official, setOfficial] = useState<Official | null>(null);
  const [day, setDay] = useState<RiskDay | null>(null), [error, setError] = useState("");
  const [date, setDate] = useState(() => new URLSearchParams(location.search).get("date") ?? "");
  const [hazard, setHazard] = useState<Hazard>("flood"), [hash, setHash] = useState(readHash), [last, setLast] = useState(""), [scene, setScene] = useState("cloud"), [tick, setTick] = useState(0);
  const names = useMemo(() => new Map(shapes.map(s => [s.id, s])), [shapes]);

  useEffect(() => {
    const f = () => { setHash(readHash()); scrollTo(0, 0); }; addEventListener("hashchange", f);
    const t = setInterval(() => { if (!document.hidden) setTick(n => n + 1); }, 6e5);       // fresh weather and river levels every 10 minutes
    return () => { removeEventListener("hashchange", f); clearInterval(t); };
  }, []);
  useEffect(() => {
    Promise.all([get<Info>("/api/info"), readShapes()]).then(([i, s]) => { setInfo(i); setShapes(s); setStep(p => p.part < 1 ? { text: "Reading the forecast", part: 0.6 } : p); }, e => setError(e.message));
  }, []);
  useEffect(() => { get<Official>("/api/official").then(setOfficial, () => setOfficial(null)); }, [tick]);
  useEffect(() => {
    let on = true; setDay(null); setError("");
    get<RiskDay>("/api/risk" + (date ? "?date=" + encodeURIComponent(date) : "")).then(r => on && setDay(r), e => on && setError(e.message));
    return () => { on = false; };
  }, [date]);
  const loaded = !!shapes.length && !!day;
  useEffect(() => {
    if (ready || !(loaded || error)) return;
    if (loaded) setStep({ text: "330 divisions ready", part: 1 });
    const t = setTimeout(() => setReady(true), Math.max(400, 2700 - performance.now())); return () => clearTimeout(t);
  }, [loaded, error, ready]);

  const chosen = names.has(hash) ? hash : "", page = hash === "results" ? "results" : chosen ? "dash" : "map";
  useEffect(() => { if (chosen) setLast(chosen); }, [chosen]);
  useEffect(() => { document.title = page === "dash" ? `${day?.divisions.find(d => d.id === chosen)?.name ?? "Division"} | Nimithi` : page === "results" ? "Model results | Nimithi" : "Nimithi: flood and landslide early signs"; }, [page, chosen, day]);
  const open = useCallback((id: string) => go(id), []);
  const nav = [["map", "Map", MapIcon, () => go("")], ["dash", "Division", LayoutDashboard, () => { const id = last || (day && (alertsOf(day, "flood")[0] ?? day.divisions[0]).id); if (id) go(id); }], ["results", "Model results", BarChart3, () => go("results")]] as const;

  return (
    <MotionConfig reducedMotion="user">
      <Scene name={page === "dash" ? scene : "map"} />
      <AnimatePresence>{!ready && <Loader key="loader" {...step} />}</AnimatePresence>
      {ready && (
        <div className="app">
          <nav className="rail glass" aria-label="Pages">
            <button className="brand" aria-label="Nimithi, open the map" onClick={() => go("")}><Mark size={50} /><span><b lang="si">නිමිති</b><small>Nimithi</small></span></button>
            {nav.map(([k, name, I, f]) => <button key={k} className="go" aria-current={page === k ? "page" : undefined} onClick={f}>{page === k && <motion.i layoutId="nav" className="go-on" transition={{ type: "spring", stiffness: 380, damping: 32 }} />}<I size={20} strokeWidth={1.6} /><span>{name}</span></button>)}
            <div className="help"><p>In danger, call the Disaster Management Centre</p><a href="tel:117">117</a><p>Nimithi is a student project, not an official warning.</p></div>
          </nav>
          {page === "map" && <MapPage {...{ shapes, names, day, info, hazard, setHazard, date, setDate, error, open }} gauges={official?.rivers ?? []} />}
          {page === "dash" && (day && info ? <Dashboard key={chosen} id={chosen} {...{ day, info, names, open, setScene, tick }} back={() => go("")} /> : <main className="page-dash"><p className={error ? "error" : "quiet"}>{error || "Calculating the risk"}</p></main>)}
          {page === "results" && <ResultsPage />}
        </div>
      )}
    </MotionConfig>
  );
}
