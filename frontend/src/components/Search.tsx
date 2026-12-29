import { useMemo, useState } from "react";
import { Search as Glass } from "lucide-react";
import type { Division, Shape } from "../api";

export default function Search({ divisions, names, onPick, label }: { divisions: Division[]; names: Map<string, Shape>; onPick: (id: string) => void; label: string }) {
  const [text, setText] = useState(""), [on, setOn] = useState(false), [at, setAt] = useState(0);
  const q = text.trim().toLowerCase();
  const hits = useMemo(() => {
    if (!q) return [];
    const score = (d: Division) => {
      const n = names.get(d.id), all = [d.name.toLowerCase(), n?.si ?? "", n?.ta ?? ""];
      return all.some(x => x.startsWith(q)) ? 0 : all.some(x => x.includes(q)) ? 1 : d.district.toLowerCase().startsWith(q) ? 2 : 9;
    };
    return divisions.map(d => [score(d), d] as const).filter(x => x[0] < 9).sort((a, b) => a[0] - b[0] || a[1].name.localeCompare(b[1].name)).slice(0, 40).map(x => x[1]);
  }, [q, divisions, names]);
  const pick = (d?: Division) => { if (d) { setText(""); setOn(false); (document.activeElement as HTMLElement)?.blur(); onPick(d.id); } };
  const show = on && !!q;
  return (
    <div className="search glass">
      <Glass size={19} aria-hidden="true" />
      <input type="text" role="combobox" aria-label={label} aria-expanded={show} aria-controls="found" aria-autocomplete="list" aria-activedescendant={show && hits.length ? `found-${at}` : undefined}
        placeholder={label} autoComplete="off" spellCheck={false} value={text} onFocus={() => setOn(true)} onBlur={() => setOn(false)}
        onChange={e => { setText(e.target.value); setAt(0); setOn(true); }}
        onKeyDown={e => {
          if (e.key === "Escape") setText("");
          if (e.key === "Enter") pick(hits[at]);
          if ((e.key === "ArrowDown" || e.key === "ArrowUp") && hits.length) {
            e.preventDefault(); const n = (at + (e.key === "ArrowDown" ? 1 : -1) + hits.length) % hits.length; setAt(n);
            document.getElementById(`found-${n}`)?.scrollIntoView({ block: "nearest" });
          }
        }} />
      {show && (
        <ul className="found" id="found" role="listbox">
          {hits.map((d, i) => (
            <li key={d.id} id={`found-${i}`} role="option" aria-selected={i === at} onMouseDown={e => { e.preventDefault(); pick(d); }}>
              <span>{d.name} <small lang="si">{names.get(d.id)?.si}</small></span><small>{d.district}</small>
            </li>
          ))}
          {!hits.length && <li className="nothing">No division found. Check the spelling.</li>}
        </ul>
      )}
    </div>
  );
}
