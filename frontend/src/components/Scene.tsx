import { useEffect, useRef } from "react";
import type { Weather } from "../api";
import { sky } from "../lib";

/** The hill country, drawn from a few sine waves. It is the same every time. */
const HILLS = Array.from({ length: 5 }, (_, i) => {
  let d = "";
  for (let x = 0; x <= 1600; x += 20) {
    const u = x / 1600;
    const y = 120 + i * 62 - Math.max(0, Math.sin(u * 3.1 + i * 1.9)) * (120 - i * 16) - Math.sin(u * (9 + i * 3) + i * 2.3) * (26 - i * 2) - Math.sin(u * (31 + i * 7) + i) * 8;
    d += `${x ? "L" : "M"}${x} ${y.toFixed(1)}`;
  }
  return d + "L1600 520L0 520Z";
});

export function sceneOf(w: Weather | null | undefined): string {
  if (!w) return "cloud";
  const c = w.current, k = sky(c.weather_code)[0], now = +new Date(c.time);
  const near = (t: string) => Math.abs(now - +new Date(t)) < 45 * 6e4;
  const base = k === "rain" || k === "storm" ? "rain" : k === "cloud" || k === "fog" ? "cloud" : near(w.daily.sunrise[0]) || near(w.daily.sunset[0]) ? "dusk" : "clear";
  return c.is_day || base === "dusk" ? base : `night ${base}`;
}

export default function Scene({ name }: { name: string }) {
  return (
    <div className={`scene ${name}`} aria-hidden="true">
      <i className="blob a" /><i className="blob b" /><i className="blob c" /><div className="sun" />
      <svg viewBox="0 0 1600 520" preserveAspectRatio="none">{HILLS.map((d, i) => <path key={i} d={d} fill={`rgb(var(--hill) / ${0.24 + i * 0.16})`} />)}</svg>
    </div>
  );
}

/** Falls only behind the page heading, where there is no glass to blur again on every frame. */
export function Rain({ amount }: { amount: number }) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const c = ref.current!, g = c.getContext("2d")!;
    if (!amount || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let frame = 0;
    const size = () => { c.width = c.clientWidth; c.height = c.clientHeight; };
    size(); addEventListener("resize", size);
    const drops = Array.from({ length: Math.round(50 + amount * 70) }, () => [Math.random() * c.width, Math.random() * c.height, 8 + Math.random() * 8]);
    const step = () => {
      g.clearRect(0, 0, c.width, c.height); g.strokeStyle = "rgba(215,235,250,.42)"; g.beginPath();
      for (const p of drops) {
        p[1] += p[2]; p[0] -= p[2] * 0.16;
        if (p[1] > c.height) { p[1] = -20; p[0] = Math.random() * c.width * 1.1; }
        g.moveTo(p[0], p[1]); g.lineTo(p[0] - p[2] * 0.22, p[1] + p[2] * 1.4);
      }
      g.stroke(); frame = requestAnimationFrame(step);
    };
    step();
    return () => { cancelAnimationFrame(frame); removeEventListener("resize", size); };
  }, [amount]);
  return <canvas ref={ref} className="rainfall" aria-hidden="true" />;
}
