import type { CSSProperties, ReactNode } from "react";
import { motion } from "motion/react";
import { Cloud, CloudFog, CloudLightning, CloudMoon, CloudRain, CloudSun, Moon, Sun } from "lucide-react";
import type { Division, Hazard, Level } from "../api";
import { COLOUR, percent, sky } from "../lib";

export const Chip = ({ level, round, colour }: { level?: Level; round?: boolean; colour?: string }) =>
  <i className={"chip" + (round ? " round" : "")} style={{ background: colour ?? COLOUR[level!] }} />;

export function WeatherIcon({ code, day = 1, size = 34 }: { code: number; day?: number; size?: number }) {
  const k = sky(code)[0];
  const I = { clear: day ? Sun : Moon, partly: day ? CloudSun : CloudMoon, cloud: Cloud, fog: CloudFog, rain: CloudRain, storm: CloudLightning }[k];
  return <I size={size} strokeWidth={1.4} className={`wx ${k}`} aria-hidden="true" />;
}

export function Card({ title, children, className = "", i = 0, side, style }: { title?: string; children: ReactNode; className?: string; i?: number; side?: ReactNode; style?: CSSProperties }) {
  return (
    <motion.section className={`card glass ${className}`} style={style} initial={{ opacity: 0, y: 22 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.45, delay: i * 0.05, ease: [0.2, 0.7, 0.2, 1] }}>
      {title && <div className="head"><h3>{title}</h3>{side}</div>}
      {children}
    </motion.section>
  );
}

export function Tabs<T extends string>({ options, value, onChange, label }: { options: [T, string][]; value: T; onChange: (v: T) => void; label: string }) {
  return (
    <div className="tabs" role="group" aria-label={label}>
      {options.map(([k, name]) => (
        <button key={k} aria-pressed={k === value} onClick={() => onChange(k)}>
          {k === value && <motion.i layoutId={label} className="tab-on" transition={{ type: "spring", stiffness: 420, damping: 34 }} />}<span>{name}</span>
        </button>
      ))}
    </div>
  );
}

const DID = { flood: ["No flood recorded", "Flooded"], landslide: ["No landslide recorded", "Landslide"] };
export function Rows({ items, hazard, live, note, open }: { items: Division[]; hazard: Hazard; live: boolean; note?: (d: Division) => string; open: (id: string) => void }) {
  return (
    <ul className="rows">
      {items.map(d => (
        <li key={d.id}><button onClick={() => open(d.id)}>
          <Chip level={d[hazard].level} />
          <span>{d.name}<small>{note ? note(d) : d.district}</small></span>
          <span className="right">{percent(d[hazard].chance, hazard)}{!live && d[hazard].happened !== null && <small>{DID[hazard][d[hazard].happened!]}</small>}</span>
        </button></li>
      ))}
    </ul>
  );
}
