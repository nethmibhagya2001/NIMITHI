import { motion } from "motion/react";

export const ISLAND = "M7.7,33.7 11.2,32.1 15.9,33.3 19.3,38.7 23.7,35.6 26.8,27.5 24.1,20.7 29.4,16.7 24.1,10.2 21.5,12.3 17.4,11.4 16.1,13.5 12.6,12.7 12.5,11.6 16.2,10.7 16.5,5.6 31.9,2.9 36.5,9.6 54.5,24.7 60.9,37.5 71.0,50.6 71.8,54.9 70.0,57.8 76.1,57.0 81.1,75.8 84.1,77.4 85.2,83.3 93.4,93.3 96.6,104.6 97.2,116.9 90.2,138.0 75.0,150.3 45.7,161.6 31.7,158.1 24.5,150.5 14.9,120.0 16.8,118.7 14.0,89.9 9.7,68.7 13.4,61.6 12.5,65.4 14.1,64.6 14.4,67.3 20.3,47.6 16.9,37.2 11.9,33.8Z";

export function Mark({ size = 44 }: { size?: number }) {
  return (
    <svg className="mark" width={size * 0.68} height={size} viewBox="0 0 105 165" aria-hidden="true">
      <path d={ISLAND} /><path d="M30 104a22 22 0 0 1 44 0" /><path d="M17 104a35 35 0 0 1 70 0" opacity=".55" /><circle cx="52" cy="106" r="6" />
    </svg>
  );
}

export default function Loader({ text, part }: { text: string; part: number }) {
  return (
    <motion.div className="loader" role="status" exit={{ opacity: 0, scale: 1.06, filter: "blur(10px)" }} transition={{ duration: 0.7 }}>
      <i className="blob a" /><i className="blob b" /><i className="blob c" />
      <motion.div className="loader-card glass" initial={{ opacity: 0, y: 18 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.6 }}>
        <div className="loader-mark" aria-hidden="true">
          {[0, 1, 2].map(i => <motion.i key={i} initial={{ scale: 0.05, opacity: 0 }} animate={{ scale: 1, opacity: [0, 0.7, 0] }} transition={{ duration: 2.8, delay: 1 + i * 0.93, repeat: Infinity, ease: "easeOut" }} />)}
          <svg viewBox="0 0 105 165">
            <motion.path d={ISLAND} initial={{ pathLength: 0, fillOpacity: 0 }} animate={{ pathLength: 1, fillOpacity: 0.14 }} transition={{ pathLength: { duration: 1.5, ease: "easeInOut" }, fillOpacity: { delay: 1.1, duration: 0.6 } }} />
            <motion.circle cx="50" cy="100" r="3.4" initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 1 }} />
          </svg>
        </div>
        <p className="loader-name"><span lang="si">නිමිති</span><b>Nimithi</b></p>
        <div className="bar"><motion.span animate={{ scaleX: part }} transition={{ duration: 0.6 }} /></div>
        <p className="quiet">{text}</p>
      </motion.div>
    </motion.div>
  );
}
