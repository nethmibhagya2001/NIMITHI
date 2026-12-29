import { Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

export interface Point { name: string; tick: string; v: number | null; colour?: string }
const axis = { stroke: "transparent", tick: { fill: "#c6d3de", fontSize: 12 }, tickLine: false } as const;

/** Round, evenly spaced axis values. */
function scale(data: Point[], bars?: boolean, percent?: boolean) {
  if (percent) return [0, 25, 50, 75, 100];
  const v = data.flatMap(p => p.v === null ? [] : [p.v]); if (!v.length) return [0, 1];
  const lo = bars ? 0 : Math.min(...v) - 0.5, hi = bars ? Math.max(...v, 4) : Math.max(...v) + 0.5;
  const raw = (hi - lo) / 4, mag = 10 ** Math.floor(Math.log10(raw)), step = Math.max(1, [1, 2, 5, 10].map(x => x * mag).find(x => x >= raw)!), out = [];
  for (let x = Math.floor(lo / step) * step; x < hi + step; x += step) out.push(x);
  return out;
}

/** One measure at a time, so there is never a second axis. */
export function Chart({ data, unit, colour, bars, height = 270, mark, ticks, label }: { data: Point[]; unit: string; colour: string; bars?: boolean; height?: number; mark?: { at: string; name: string }; ticks: string[]; label: string }) {
  const y = scale(data, bars, unit === "%");
  const tip = <Tooltip cursor={bars ? { fill: "rgba(255,255,255,.08)" } : { stroke: "rgba(255,255,255,.4)" }} content={({ active, payload }) => active && payload?.length ? <div className="tip">{(payload[0].payload as Point).name}<b>{(payload[0].payload as Point).v}{unit}</b></div> : null} />;
  const shared = [
    <CartesianGrid key="g" vertical={false} stroke="rgba(255,255,255,.12)" />,
    <XAxis key="x" dataKey="name" ticks={ticks} tickFormatter={(n: string) => data.find(p => p.name === n)?.tick ?? ""} interval="preserveStartEnd" minTickGap={14} {...axis} />,
    <YAxis key="y" width={34} domain={[y[0], y[y.length - 1]]} ticks={y} interval={0} {...axis} />,
    mark && <ReferenceLine key="m" x={mark.at} stroke="#fff" strokeOpacity={0.65} strokeDasharray="3 4" label={{ value: mark.name, position: "top", fill: "#e8eef4", fontSize: 12 }} />,
  ];
  const margin = { top: 22, right: 10, bottom: 0, left: 0 };
  return (
    <div role="img" aria-label={label}>
      <ResponsiveContainer width="100%" height={height}>
        {bars ? <BarChart data={data} margin={margin} barCategoryGap="12%">{shared}{tip}<Bar dataKey="v" radius={[4, 4, 0, 0]} isAnimationActive={false}>{data.map(p => <Cell key={p.name} fill={p.colour ?? colour} />)}</Bar></BarChart>
          : <AreaChart data={data} margin={margin}>
            <defs><linearGradient id="fade" x2="0" y2="1"><stop stopColor={colour} stopOpacity={0.55} /><stop offset="1" stopColor={colour} stopOpacity={0.02} /></linearGradient></defs>
            {shared}{tip}<Area type="monotone" dataKey="v" stroke={colour} strokeWidth={2.4} fill="url(#fade)" activeDot={{ r: 5, stroke: "#0b1c2c", strokeWidth: 2 }} isAnimationActive={false} />
          </AreaChart>}
      </ResponsiveContainer>
    </div>
  );
}
