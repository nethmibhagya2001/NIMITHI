import { memo, useCallback, useEffect, useImperativeHandle, useMemo, useRef, useState, type Ref } from "react";
import { AnimatePresence, motion } from "motion/react";
import { select } from "d3-selection";
import "d3-transition";
import { zoom, zoomIdentity, type ZoomBehavior } from "d3-zoom";
import { Minus, Plus, Maximize } from "lucide-react";
import { localWeather, project, type Gauge, type Hazard, type RiskDay, type Shape, type Weather } from "../api";
import { COLOUR, GAUGE, LEVEL, RANK, deg, nice, percent, sky, useMedia } from "../lib";
import { Chip, WeatherIcon } from "./Bits";

const WORLD = { w: 606, h: 1000 };
export interface MapHandle { fly: (id: string) => Promise<void> }

const Land = memo(function Land({ shapes, colours, hot }: { shapes: Shape[]; colours: Map<string, string>; hot: Set<string> }) {
  return <>{shapes.map(s => <path key={s.id} data-id={s.id} d={s.path} fill={colours.get(s.id) ?? COLOUR["no data"]} className={hot.has(s.id) ? "div hot" : "div"} />)}</>;
});

function HoverCard({ shape, day, x, y, half }: { shape: Shape; day: RiskDay; x: number; y: number; half: number }) {
  const d = day.divisions.find(v => v.id === shape.id)!;
  const [w, setW] = useState<Weather | null | undefined>(undefined);
  useEffect(() => {
    if (!day.live) return;
    let on = true;                       // a short wait, so sweeping over the map asks for nothing
    const t = setTimeout(() => localWeather(d.id).then(a => on && setW(a.weather), () => on && setW(null)), 300);
    return () => { on = false; clearTimeout(t); };
  }, [d.id, day.live]);
  const left = x > half + 502;
  return (
    <motion.div className="hover glass" style={{ left: left ? x - half - 252 : x + half, top: y }} initial={{ opacity: 0, x: left ? 12 : -12 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.18 }}>
      <h2>{d.name}</h2>
      <p className="quiet"><span lang="si">{shape.si}</span>{shape.si && " · "}{d.district} District</p>
      <div className="live">
        {!day.live ? <span className="quiet">{nice(day.date)}</span> : w === undefined ? <span className="quiet">Reading the weather</span> : w === null ? <span className="quiet">Live weather is not available</span>
          : <><WeatherIcon code={w.current.weather_code} day={w.current.is_day} size={30} /><b>{deg(w.current.temperature_2m)}</b>{sky(w.current.weather_code)[1]}</>}
      </div>
      {(["flood", "landslide"] as const).map(h => <p key={h} className="risk"><Chip level={d[h].level} />{h === "flood" ? "Flood" : "Landslide"}: {LEVEL[d[h].level].toLowerCase()}{d[h].chance !== null && `, ${percent(d[h].chance, h)}`}</p>)}
    </motion.div>
  );
}

export default function SriLankaMap({ shapes, day, hazard, gauges, onPick, ref }: { shapes: Shape[]; day: RiskDay | null; hazard: Hazard; gauges: Gauge[]; onPick: (id: string) => void; ref: Ref<MapHandle> }) {
  const box = useRef<HTMLDivElement>(null), svg = useRef<SVGSVGElement>(null), g = useRef<SVGGElement>(null);
  const small = useMedia("(max-width: 900px)"), touch = useMedia("(hover: none)");
  const [over, setOver] = useState<{ shape: Shape; x: number; y: number; k: number; scale: number; half: number } | null>(null);
  const [size, setSize] = useState<[number, number]>([0, 0]);
  const flying = useRef(false), behaviour = useRef<ZoomBehavior<SVGSVGElement, unknown>>(null), now = useRef(zoomIdentity), home = useRef(zoomIdentity);
  const byId = useMemo(() => new Map(shapes.map(s => [s.id, s])), [shapes]);
  const pad = useMemo(() => small ? { l: 14, r: 14, t: 122, b: 34 } : { l: 256, r: 384, t: 84, b: 34 }, [small]);
  const { colours, hot } = useMemo(() => ({
    colours: new Map(day?.divisions.map(d => [d.id, COLOUR[d[hazard].level]])), hot: new Set(day?.divisions.filter(d => RANK[d[hazard].level]).map(d => d.id)),
  }), [day, hazard]);
  const outline = useMemo(() => shapes.map(s => s.path).join(""), [shapes]);

  useEffect(() => {                      // drag, wheel and pinch
    const s = select(svg.current!);
    const z = zoom<SVGSVGElement, unknown>()
      // one finger scrolls the page until the map is zoomed in; two fingers always zoom
      .filter(e => (!e.ctrlKey || e.type === "wheel") && !e.button && !(e.type === "touchstart" && e.touches.length < 2 && now.current.k < home.current.k * 1.05))
      .on("start", () => setOver(null)).on("zoom", e => {
      now.current = e.transform; g.current!.setAttribute("transform", e.transform.toString()); g.current!.style.setProperty("--k", e.transform.k);
    });
    behaviour.current = z; s.call(z).on("dblclick.zoom", null);
    const o = new ResizeObserver(([e]) => setSize([e.contentRect.width, e.contentRect.height])); o.observe(box.current!);
    return () => { o.disconnect(); s.on(".zoom", null); };
  }, []);
  useEffect(() => {
    const [w, h] = size, z = behaviour.current; if (!w || !z) return;
    const k = Math.min((w - pad.l - pad.r) / WORLD.w, (h - pad.t - pad.b) / WORLD.h);
    home.current = zoomIdentity.translate(pad.l + (w - pad.l - pad.r - WORLD.w * k) / 2, pad.t + (h - pad.t - pad.b - WORLD.h * k) / 2).scale(k);
    z.extent([[0, 0], [w, h]]).scaleExtent([k * 0.9, k * 14]).translateExtent([[-WORLD.w, -WORLD.h * 0.5], [WORLD.w * 2.2, WORLD.h * 1.5]]);
    z.transform(select(svg.current!), home.current);
  }, [size, pad]);

  const smooth = (ms: number) => select(svg.current!).transition().duration(matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : ms);
  const fly = useCallback(async (id: string) => {
    const s = byId.get(id), z = behaviour.current; if (!s || !z) return;
    const [w, h] = size, [x0, y0, x1, y1] = s.box, cw = w - pad.l - pad.r, ch = h - pad.t - pad.b;
    const k = Math.min(cw / (x1 - x0) * 0.55, ch / (y1 - y0) * 0.55, home.current.k * 9);
    flying.current = true; setOver(null);
    const t = smooth(850); z.transform(t, zoomIdentity.translate(pad.l + cw / 2, pad.t + ch / 2).scale(k).translate(-(x0 + x1) / 2, -(y0 + y1) / 2));
    await Promise.race([t.end().catch(() => {}), new Promise(r => setTimeout(r, 1300))]); flying.current = false;
  }, [byId, size, pad]);
  useImperativeHandle(ref, () => ({ fly }), [fly]);

  const point = (id?: string) => {
    if (!id) return setOver(null);
    if (over?.shape.id === id || !day || flying.current || touch || small) return;
    const s = byId.get(id)!, t = now.current, [x0, y0, x1, y1] = s.box, big = Math.max(x1 - x0, y1 - y0) * t.k;
    const scale = Math.min(3.6, Math.max(1.22, 135 / big)), [x, y] = t.apply([(x0 + x1) / 2, (y0 + y1) / 2]);
    setOver({ shape: s, x, y: Math.max(84, Math.min(size[1] - 210, y - 92)), k: t.k, scale, half: big * scale / 2 + 14 });
  };
  const step = (f: number) => behaviour.current!.scaleBy(smooth(250), f);

  return (
    <div className="island" ref={box} onPointerLeave={() => setOver(null)}>
      <svg ref={svg} role="img" aria-label="Map of the 330 divisions of Sri Lanka, coloured by alert level. Use the search to choose a division."
        onPointerMove={e => { if (!e.buttons) point((e.target as SVGElement).dataset?.id); }}
        onClick={e => { const id = (e.target as SVGElement).dataset?.id; if (id && day) onPick(id); }}>
        <g ref={g}>
          <path className="slab" d={outline} transform="translate(5 11)" /><path className="slab two" d={outline} transform="translate(2.5 5.5)" />
          <Land shapes={shapes} colours={colours} hot={hot} />
          {day?.live && hazard === "flood" && gauges.map(x => { const [cx, cy] = project(x.lon, x.lat); return <circle key={x.gauge} className="gauge" cx={cx} cy={cy} fill={GAUGE[x.state][1]}><title>{`${x.gauge}, ${x.basin}: ${x.level} m, ${GAUGE[x.state][0].toLowerCase()}`}</title></circle>; })}
          {!day?.live && day?.divisions.filter(d => d[hazard].happened === 1).map(d => { const [cx, cy] = project(d.lon, d.lat); return <circle key={d.id} className="started" cx={cx} cy={cy} />; })}
          {over && <motion.path key={over.shape.id + hazard} className="lift" d={over.shape.path} fill={colours.get(over.shape.id)} initial={{ scale: 1 }} animate={{ scale: over.scale }} transition={{ type: "spring", stiffness: 380, damping: 24 }} />}
        </g>
      </svg>
      <AnimatePresence>{over && day && <HoverCard key={over.shape.id} shape={over.shape} day={day} x={over.x} y={over.y} half={over.half} />}</AnimatePresence>
      <div className="zoom glass">
        <button aria-label="Zoom in" onClick={() => step(1.7)}><Plus size={18} /></button>
        <button aria-label="Zoom out" onClick={() => step(1 / 1.7)}><Minus size={18} /></button>
        <button aria-label="Show the whole island" onClick={() => behaviour.current!.transform(smooth(500), home.current)}><Maximize size={16} /></button>
      </div>
    </div>
  );
}
