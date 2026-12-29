"use strict";
const $ = id => document.getElementById(id);
const COLOUR = { red: "#f0525a", amber: "#f58b3b", yellow: "#ffd83d", none: "#23455d", "no data": "#3a4a57", "not covered": "#14242f" };
const LEVEL = { red: "Red alert", amber: "Amber alert", yellow: "Yellow alert", none: "No alert", "no data": "No weather data", "not covered": "Not covered" };
const RANK = { red: 3, amber: 2, yellow: 1 };
const WORD = { flood: { one: "flood", did: "Flooded", not: "No flood recorded" }, landslide: { one: "landslide", did: "Landslide", not: "No landslide recorded" } };
const PART = {
  test: "Test month: the model never saw this day, so this is a fair check.",
  tune: "Tuning month: this day helped to set the alert levels, so it is not a fully fair check.",
  train: "Training month: the model learned from this day, so a good result here proves little."
};
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
let info, data, official = null, hazard = "flood", chosen = null, request = 0, page = "map";
const layers = {}, names = {}, live = new Map();

/* ---------- small helpers ---------- */
function el(tag, cls, ...kids) {
  const e = document.createElement(tag); if (cls) e.className = cls;
  e.append(...kids.filter(k => k !== null && k !== undefined)); return e;
}
function svg(html, cls = "", box = "0 0 24 24") { const t = document.createElement("template"); t.innerHTML = `<svg class="${cls}" viewBox="${box}" aria-hidden="true">${html}</svg>`; return t.content.firstChild; }
const chip = level => el("span", "chip " + (level === "not covered" || level === "no data" ? "off" : level));
const percent = (c, h = hazard) => c === null ? "–" : c < 0.001 ? "under 0.1%" : h === "landslide" && c > 0.02 ? "over 2%" : (c * 100).toFixed(1) + "%";   // tests: landslide chances above 2% cannot be trusted
const nice = (d, o = { day: "numeric", month: "long", year: "numeric" }) => new Date(d + "T00:00").toLocaleDateString("en-GB", o);
const clock = t => new Date(t).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", timeZone: "Asia/Colombo" });
const tone = l => COLOUR[RANK[l] ? l : "none"];
const deg = v => v === null || v === undefined ? "–" : Math.round(v) + "°";

async function get(url) {
  let r, body;
  try { r = await fetch(url); body = await r.json(); }
  catch { throw new Error("The app is not answering. Check that web_app.py is still running."); }
  if (!r.ok) throw new Error(body.error || "Something went wrong. Look at the window where web_app.py is running.");
  return body;
}
function weatherOf(id) {                    // kept for 10 minutes, so moving over the map does not ask again and again
  const k = live.get(id); if (k && Date.now() - k.at < 6e5) return k.answer;
  const answer = get("/api/weather?division=" + encodeURIComponent(id)); live.set(id, { at: Date.now(), answer }); answer.catch(() => live.delete(id)); return answer;
}

/* ---------- weather words, icons and sky ---------- */
function sky(code) {
  if (code <= 1) return ["clear", code ? "Mostly clear" : "Clear"]; if (code === 2) return ["partly", "Partly cloudy"]; if (code === 3) return ["cloud", "Cloudy"];
  if (code <= 48) return ["fog", "Fog"]; if (code <= 57) return ["rain", "Drizzle"]; if (code <= 67) return ["rain", code >= 65 ? "Heavy rain" : code === 63 ? "Rain" : "Light rain"];
  if (code <= 82) return ["rain", code === 82 ? "Violent showers" : code === 81 ? "Heavy showers" : "Showers"]; return ["storm", "Thunderstorm"];
}
const CLOUD = '<path class="c" d="M7 18.5a4 4 0 0 1-.4-8 5.5 5.5 0 0 1 10.5-1.2A4.6 4.6 0 0 1 17 18.5Z"/>', LOW = '<path class="c" d="M7 15.5a4 4 0 0 1-.4-8A5.5 5.5 0 0 1 17.1 6.3 4.6 4.6 0 0 1 17 15.5Z"/>';
function icon(code, day = 1) {
  const k = sky(code)[0], sun = '<g class="s"><circle cx="12" cy="12" r="4.2"/><path d="M12 3v2m0 14v2M3 12h2m14 0h2M5.6 5.6 7 7m10 10 1.4 1.4M18.4 5.6 17 7M7 17l-1.4 1.4"/></g>', moon = '<path class="s" d="M19 14.5A7.5 7.5 0 0 1 9.5 5a7.5 7.5 0 1 0 9.5 9.5Z"/>';
  return svg({ clear: day ? sun : moon, partly: (day ? '<g class="s"><path d="M8.5 9.5a3.6 3.6 0 0 1 6.3-2.9M9 2.5v1.3M3.6 5.2l1 .9M2.5 10.5h1.3M14.2 3.8l-.8 1"/></g>' : '<path class="s" d="M12 3.2a4.3 4.3 0 0 0 5 5"/>') + CLOUD, cloud: CLOUD,
    fog: LOW + '<path d="M5 18.5h14M8 21h8"/>', rain: LOW + '<path class="d" d="m8.5 18-1 2.5m5-2.5-1 2.5m5-2.5-1 2.5"/>', storm: LOW + '<path class="s" d="m12.8 13-2.6 4h3.4L11.5 21"/>' }[k], "wx");
}
function hills() {                          // five ridges, drawn from a few sine waves; the same every time
  let out = ""; for (let i = 0; i < 5; i++) {
    let d = ""; for (let x = 0; x <= 1600; x += 20) { const u = x / 1600, y = 120 + i * 62 - Math.max(0, Math.sin(u * 3.1 + i * 1.9)) * (120 - i * 16) - Math.sin(u * (9 + i * 3) + i * 2.3) * (26 - i * 2) - Math.sin(u * (31 + i * 7) + i) * 8; d += (x ? "L" : "M") + x + " " + y.toFixed(1); }
    out += `<path d="${d}L1600 520L0 520Z" fill="rgb(var(--hill) / ${.26 + i * .17})"/>`; }
  $("hills").innerHTML = out;
}
let drops = 0;
function rain(amount) {                     // 0 stops it
  const mine = ++drops, c = $("rainfall"), g = c.getContext("2d"); c.width = innerWidth; c.height = innerHeight; g.clearRect(0, 0, c.width, c.height); if (!amount || calm) return;
  const all = Array.from({ length: Math.round(70 + amount * 90) }, () => [Math.random() * c.width, Math.random() * c.height, 9 + Math.random() * 9]);
  (function step() { if (mine !== drops) return; if (!document.hidden) { g.clearRect(0, 0, c.width, c.height); g.strokeStyle = "rgba(205,228,245,.45)"; g.beginPath();
    for (const p of all) { p[1] += p[2]; p[0] -= p[2] * .16; if (p[1] > c.height) { p[1] = -20; p[0] = Math.random() * c.width * 1.1; } g.moveTo(p[0], p[1]); g.lineTo(p[0] - p[2] * .22, p[1] + p[2] * 1.4); } g.stroke(); } requestAnimationFrame(step); })();
}
function setScene(w) {
  if (page !== "dash") { $("scene").className = "map"; rain(0); return; }
  if (!w || !data.live) { $("scene").className = "cloud"; rain(0); return; }
  const c = w.current, k = sky(c.weather_code)[0], t = +new Date(c.time), near = s => Math.abs(t - new Date(s)) < 45 * 6e4, wet = k === "rain" || k === "storm";
  const base = wet ? "rain" : k === "cloud" || k === "fog" ? "cloud" : near(w.daily.sunrise[0]) || near(w.daily.sunset[0]) ? "dusk" : "clear";
  $("scene").className = c.is_day || base === "dusk" ? base : "night " + base.replace("clear", ""); rain(wet ? (k === "storm" ? 1.5 : Math.min(1.5, .4 + c.precipitation / 3)) : 0);
}

/* ---------- map ---------- */
const map = L.map("map", { zoomSnap: 0.25, minZoom: 6.5, maxZoom: 13, zoomControl: false });
L.control.zoom({ position: "bottomright" }).addTo(map);
map.attributionControl.setPrefix(false).addAttribution("Weather: Open-Meteo (CC BY 4.0). Rivers: Irrigation Department. Boundaries: Survey Department, OCHA. Leaflet");
const island = L.latLngBounds([5.88, 79.5], [9.88, 81.95]), small = matchMedia("(max-width: 860px)");
const fit = () => {
  map.setMinZoom(5); map.fitBounds(island, { animate: false, ...(small.matches ? { paddingTopLeft: [10, 112], paddingBottomRight: [10, 14] } : { paddingTopLeft: [20, 74], paddingBottomRight: [366, 20] }) }); map.setMinZoom(map.getZoom() - .25);
}; fit();
const dots = L.layerGroup().addTo(map), gauges = L.layerGroup().addTo(map);

function drawLegend() {
  const ul = el("ul"), add = (c, t) => ul.append(el("li", "", c, t));
  for (const l of hazard === "flood" ? ["red", "amber", "yellow", "none"] : ["amber", "yellow", "none", "not covered"]) add(chip(l), LEVEL[l]);
  if (!data.live) add(el("span", "chip happened"), `A ${WORD[hazard].one} started`); else if (hazard === "flood" && official?.rivers) add(el("span", "chip gauge"), "River gauge");
  $("legend").replaceChildren(ul);
}
function paint() {
  dots.clearLayers(); gauges.clearLayers(); drop();
  for (const d of data.divisions) {
    const r = d[hazard], hot = RANK[r.level];
    layers[d.id].setStyle({ fillColor: COLOUR[r.level], fillOpacity: hot ? .88 : .72, color: hot ? "#0b1c2c" : "#7fa3bb", weight: hot ? .9 : .55, opacity: hot ? 1 : .55 });
    if (r.happened === 1) L.circleMarker([d.lat, d.lon], { radius: 3.5, color: "#0b1c2c", weight: 1.2, fillColor: "#fff", fillOpacity: 1, interactive: false }).addTo(dots);
  }
  if (data.live && hazard === "flood") for (const g of official?.rivers || []) L.circleMarker([g.lat, g.lon], { radius: 4, color: "#07111d", weight: 1.5, fillColor: GAUGE[g.state][1], fillOpacity: 1 }).bindTooltip(`${g.gauge}, ${g.basin}: ${g.level} m, ${GAUGE[g.state][0].toLowerCase()}`).addTo(gauges);
}
const GAUGE = { normal: ["Normal level", "#6cb8e6"], alert: ["Alert level", COLOUR.yellow], "minor flood": ["Minor flood level", COLOUR.amber], "major flood": ["Major flood level", COLOUR.red], unknown: ["No flood limits set", "#8ea1b1"] };

/* pointing at a division makes it grow, and a small card shows its weather and risk */
let lifted = null, card = 0, wait;
function drop() { lifted?.remove(); lifted = null; $("hover").hidden = true; card++; clearTimeout(wait); }
function lift(id) {
  drop(); const d = data?.divisions.find(x => x.id === id); if (!d || small.matches) return;
  const p = layers[id].getElement(), b = p.getBBox(), big = Math.max(b.width, b.height), k = Math.min(3.4, Math.max(1.22, 120 / big));
  lifted = p.cloneNode(); lifted.setAttribute("class", "lift");      // without Leaflet's class, so it never catches the pointer
  lifted.style.transformOrigin = `${b.x + b.width / 2}px ${b.y + b.height / 2}px`;
  lifted.setAttribute("stroke", "#f4efe6"); lifted.setAttribute("stroke-width", 1.6 / k); lifted.setAttribute("stroke-opacity", 1); lifted.setAttribute("fill-opacity", 1); p.parentNode.append(lifted);
  lifted.getBBox(); lifted.style.transform = `scale(${k})`;
  const box = $("hover"), at = map.latLngToContainerPoint([d.lat, d.lon]), now = el("div", "live", el("span", "note", data.live ? "Reading the weather" : nice(data.date)));
  const line = h => el("p", "risk", chip(d[h].level), `${h === "flood" ? "Flood" : "Landslide"}: ${LEVEL[d[h].level].toLowerCase()}${d[h].chance === null ? "" : ", " + percent(d[h].chance, h)}`);
  box.replaceChildren(el("h2", "", d.name), el("p", "note", [names[id].si, d.district + " District"].filter(Boolean).join(" · ")), now, line("flood"), line("landslide")); box.hidden = false;
  const half = big * k / 2 + 16, left = at.x > half + 260; box.style.left = (left ? at.x - half - 236 : at.x + half) + "px"; box.style.top = Math.max(76, Math.min(map.getSize().y - box.offsetHeight - 20, at.y - box.offsetHeight / 2)) + "px";
  if (!data.live) return; const mine = card;
  wait = setTimeout(async () => { let w; try { w = (await weatherOf(id)).weather; } catch { /* shown below */ } if (mine !== card) return;
    if (w) now.replaceChildren(icon(w.current.weather_code, w.current.is_day), el("b", "", deg(w.current.temperature_2m)), sky(w.current.weather_code)[1]); else now.replaceChildren(el("span", "note", "Live weather is not available")); }, 350);
}
map.on("zoomstart movestart", drop);

/* ---------- side panel ---------- */
const alerts = () => data.divisions.filter(d => RANK[d[hazard].level]).sort((a, b) => RANK[b[hazard].level] - RANK[a[hazard].level] || b[hazard].chance - a[hazard].chance);
function row(d, h = hazard, extra) {
  const r = d[h], known = !data.live && r.happened !== null;
  const b = el("button", "", chip(r.level), el("span", "", d.name, el("small", "", extra || d.district)), el("span", "right", percent(r.chance, h), known ? el("small", "", r.happened ? WORD[h].did : WORD[h].not) : null));
  b.onclick = () => open(d.id); return el("li", "", b);
}
function drawSummary() {
  const a = alerts(), w = WORD[hazard].one, box = $("summary"), counts = el("div", "counts");
  for (const l of ["red", "amber", "yellow"]) { const n = a.filter(d => d[hazard].level === l).length; if (l === "red" && hazard === "landslide") continue; const b = el("b", "", String(n)); if (n) b.style.color = COLOUR[l]; counts.append(el("div", "", b, el("span", "", LEVEL[l].split(" ")[0]))); }
  box.replaceChildren(el("h2", "", data.live ? "Today" : nice(data.date)), el("p", "note", `Divisions where a ${w} may start in the next 3 days${data.live ? ", " + nice(data.date) : ""}`), counts);
  if (data.live) box.append(el("p", "note", "“No alert” does not mean safe. Most alerts are false alarms."));
  else if (data.date > info.records_until) box.append(el("p", "note", "There are no disaster records for this day, so the result cannot be checked."));
  else {
    const hit = a.filter(d => d[hazard].happened === 1).length, all = data.divisions.filter(d => d[hazard].happened === 1).length, unknown = a.filter(d => d[hazard].happened === null).length;
    box.append(el("p", "", all ? `A ${w} started in ${all} divisions. The alerts found ${hit} and missed ${all - hit}.` : `No new ${w} was recorded in the next 3 days.`));
    if (unknown) box.append(el("p", "note", `${unknown} alerts cannot be checked, because a ${w} was already happening or the record is unclear.`));
    if (data.part) box.append(el("p", "note", PART[data.part]));
  }
  if (hazard === "landslide") box.append(el("p", "note", "Landslide alerts are experimental: only about 1 to 3 in 100 were right in our tests."));
  if (data.note) box.append(el("p", "error", data.note));
  const a2 = alerts().slice(0, 120); $("list").replaceChildren(a2.length ? el("ul", "rows", ...a2.map(d => row(d))) : el("p", "note", "No alerts on this day."));
}

/* ---------- search ---------- */
function makeSearch(box, label) {
  const input = el("input"), list = el("ul", "found"), id = box.id + "-list"; let hits = [], at = 0; list.hidden = true; list.id = id; list.setAttribute("role", "listbox");
  Object.assign(input, { type: "text", placeholder: label, autocomplete: "off", spellcheck: false }); for (const [k, v] of Object.entries({ role: "combobox", "aria-label": label, "aria-expanded": "false", "aria-controls": id, "aria-autocomplete": "list" })) input.setAttribute(k, v);
  const close = () => { list.hidden = true; input.setAttribute("aria-expanded", "false"); }, pick = d => { input.value = ""; close(); input.blur(); open(d.id); };
  const mark = () => [...list.children].forEach((li, i) => { li.setAttribute("aria-selected", String(i === at)); if (i === at && hits.length) { input.setAttribute("aria-activedescendant", li.id); li.scrollIntoView({ block: "nearest" }); } });
  const fill = () => { const q = input.value.trim().toLowerCase(); if (!q || !data) return close();
    const score = d => { const n = names[d.id], a = [d.name.toLowerCase(), n.si || "", n.ta || ""]; return a.some(x => x.startsWith(q)) ? 0 : a.some(x => x.includes(q)) ? 1 : d.district.toLowerCase().startsWith(q) ? 2 : 9; };
    hits = data.divisions.map(d => [score(d), d]).filter(x => x[0] < 9).sort((a, b) => a[0] - b[0] || a[1].name.localeCompare(b[1].name)).slice(0, 40).map(x => x[1]); at = 0;
    list.replaceChildren(...(hits.length ? hits.map((d, i) => { const li = el("li", "", el("span", "", d.name, " ", el("small", "", names[d.id].si || "")), el("small", "", d.district)); li.id = `${id}-${i}`; li.setAttribute("role", "option"); li.onmousedown = e => { e.preventDefault(); pick(d); }; return li; }) : [el("li", "none-found", "No division found. Check the spelling.")]));
    list.hidden = false; input.setAttribute("aria-expanded", "true"); mark(); };
  input.oninput = fill; input.onfocus = fill; input.onblur = close;
  input.onkeydown = e => { if (e.key === "Escape") { input.value = ""; close(); } if (!hits.length || list.hidden) return; if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); at = (at + (e.key === "ArrowDown" ? 1 : -1) + hits.length) % hits.length; mark(); } if (e.key === "Enter") { e.preventDefault(); pick(hits[at]); } };
  box.append(svg('<circle cx="10.5" cy="10.5" r="6.5"/><path d="m15.5 15.5 5 5"/>'), input, list);
}

/* ---------- charts ---------- */
function chart(points, { bars = false, unit, colour, floor = null, label, mark = null, ticks, tall = 210 }) {
  const box = el("div", "chart"), H = small.matches ? 210 : tall, tip = el("div", "tip"); tip.hidden = true; let W = 0;
  const draw = () => {
    W = Math.max(280, box.clientWidth || 600); const l = 38, r = 8, t = 26, b = 26, v = points.map(p => p.v).filter(x => x !== null); if (!v.length) { box.replaceChildren(el("p", "note", "No data")); return; }
    let lo = floor ?? Math.floor(Math.min(...v) - 1), hi = Math.max(...v); const raw = (Math.max(hi, floor === null ? hi : 10) - lo) / 4, mag = 10 ** Math.floor(Math.log10(raw || 1)), step = [1, 2, 5, 10].map(x => x * mag).find(x => x >= raw) || 1;
    lo = Math.floor(lo / step) * step; hi = Math.max(lo + step * 2, Math.ceil(Math.max(hi, floor === null ? hi : 10) / step) * step);
    const n = points.length, w = (W - l - r) / n, x = i => l + (i + .5) * w, y = a => t + (hi - a) / (hi - lo) * (H - t - b), id = "g" + Math.random().toString(36).slice(2); let s = "";
    for (let a = lo; a <= hi + 1e-9; a += step) s += `<line class="grid-line" x1="${l}" x2="${W - r}" y1="${y(a)}" y2="${y(a)}"/><text x="${l - 8}" y="${y(a) + 4}" text-anchor="end">${+a.toFixed(1)}</text>`;
    const every = Math.ceil(ticks.length / Math.max(3, Math.floor((W - l) / 74))); ticks.forEach(([i, name], k) => { if (k % every === 0) s += `<text x="${Math.min(W - 22, Math.max(l + 8, x(i)))}" y="${H - 6}" text-anchor="middle">${name}</text>`; });
    if (bars) points.forEach((p, i) => { if (p.v) { const h = Math.max(1.5, y(lo) - y(p.v)), g = Math.min(2, w * .2), q = Math.min(3, (w - g) / 2, h); s += `<path d="M${x(i) - w / 2 + g / 2} ${y(lo)}v${-(h - q)}q0 ${-q} ${q} ${-q}h${w - g - 2 * q}q${q} 0 ${q} ${q}v${h - q}z" fill="${p.colour || colour}"/>`; } });
    else { const d = points.map((p, i) => (i ? "L" : "M") + x(i).toFixed(1) + " " + y(p.v).toFixed(1)).join(""); s += `<defs><linearGradient id="${id}" x2="0" y2="1"><stop stop-color="${colour}" stop-opacity=".5"/><stop offset="1" stop-color="${colour}" stop-opacity=".03"/></linearGradient></defs><path d="${d}L${x(n - 1)} ${y(lo)}L${x(0)} ${y(lo)}Z" fill="url(#${id})"/><path d="${d}" fill="none" stroke="${colour}" stroke-width="2" stroke-linejoin="round"/>`; }
    if (mark !== null) s += `<line x1="${mark.edge ? x(mark.i) + w / 2 : x(mark.i)}" x2="${mark.edge ? x(mark.i) + w / 2 : x(mark.i)}" y1="${t - 6}" y2="${y(lo)}" stroke="#f4efe6" stroke-dasharray="3 4" opacity=".7"/><text x="${(mark.edge ? x(mark.i) + w / 2 : x(mark.i)) - (mark.end ? 6 : 0)}" y="${t - 11}" text-anchor="${mark.end ? "end" : "middle"}">${mark.name}</text>`;
    const g = svg(s + `<g class="at"></g>`, "", `0 0 ${W} ${H}`); g.removeAttribute("aria-hidden"); g.setAttribute("role", "img"); g.setAttribute("aria-label", label); g.style.height = H + "px"; box.replaceChildren(g, tip); tip.hidden = true;
    g.onpointermove = e => { const i = Math.min(n - 1, Math.max(0, Math.floor((e.offsetX * W / box.clientWidth - l) / w))), p = points[i]; tip.hidden = false; tip.textContent = `${p.name}: ${p.v === null ? "no data" : p.v + unit}`; tip.style.left = Math.min(W - 70, Math.max(70, x(i))) + "px"; g.querySelector(".at").innerHTML = p.v === null ? "" : bars ? `<rect x="${x(i) - w / 2}" y="${t}" width="${w}" height="${y(lo) - t}" fill="#fff" opacity=".07"/>` : `<line x1="${x(i)}" x2="${x(i)}" y1="${t}" y2="${y(lo)}" stroke="#fff" opacity=".3"/><circle cx="${x(i)}" cy="${y(p.v)}" r="4.5" fill="#07111d" stroke="${colour}" stroke-width="2"/>`; };
    g.onpointerleave = () => { tip.hidden = true; g.querySelector(".at").innerHTML = ""; };
  };
  new ResizeObserver(() => { if (box.clientWidth && Math.abs(box.clientWidth - W) > 1) draw(); }).observe(box); return box;
}

/* ---------- division page ---------- */
const cardBox = (cls, title, ...kids) => el("section", "card glass " + cls, el("h3", "", title), ...kids);
const sum = a => a.some(v => v === null) ? "–" : Math.round(a.reduce((s, v) => s + v, 0)) + " mm";
function riskCard(d, h) {
  const r = d[h], title = h === "flood" ? "Flood risk, next 3 days" : "Landslide risk, next 3 days", steps = el("div", "steps" + (h === "landslide" ? " three" : "")), order = h === "flood" ? ["none", "yellow", "amber", "red"] : ["none", "yellow", "amber"];
  if (r.level === "not covered") return cardBox("", title, el("p", "say small", "Not covered"), el("p", "note", "Too few landslides are recorded in this district to train the model."));
  if (r.chance === null) return cardBox("", title, el("p", "say small", "No weather data"));
  order.forEach((_, i) => steps.append(el("i", i <= order.indexOf(r.level) ? "on" : ""))); steps.style.setProperty("--tone", RANK[r.level] ? COLOUR[r.level] : "#8fb0c4");
  const times = r.chance / info.usual[h], say = h === "landslide" && r.chance > .02 ? "Chances above 2% cannot be told apart." : times >= 1.5 ? `About ${Math.round(times)} times the average day.` : times <= .67 ? "Below the average day." : "Close to the average day.";
  const c = cardBox("", title, el("p", "say", LEVEL[r.level]), steps, el("p", "", `Chance ${percent(r.chance, h)}`), el("p", "note", say + (h === "landslide" ? " Experimental." : "")));
  if (!data.live && r.happened !== null) c.append(el("p", "", r.happened ? `A ${WORD[h].one} did start here.` : `No new ${WORD[h].one} was recorded.`)); return c;
}
function gaugeCard(x) {
  const g = x.gauge, title = "River level"; if (!g) return cardBox("", title, el("p", "say small", x.rivers_ok ? "No gauge nearby" : "Not available"), el("p", "note", x.rivers_ok ? "The closest official gauge is more than 30 km away." : "The Irrigation Department’s readings could not be loaded."));
  const c = cardBox("", title, el("p", "say", `${g.level.toFixed(2)} m`)); if (g.major) { const bar = el("div", "level"), top = Math.max(g.major * 1.08, g.level), s = el("span"); s.style.width = Math.max(1, g.level / top * 100) + "%"; bar.style.setProperty("--tone", GAUGE[g.state][1]); bar.append(s); for (const k of ["alert", "minor", "major"]) { const i = el("i"); i.style.left = g[k] / top * 100 + "%"; i.title = `${k}: ${g[k]} m`; bar.append(i); } c.append(bar); }
  c.append(el("p", "", GAUGE[g.state][0] + (g.major ? `. Alert at ${g.alert} m, major flood at ${g.major} m` : "")), el("p", "note", `${g.gauge} gauge, ${g.basin}, ${Math.round(g.km)} km away. ${g.old ? "Old reading: " + new Date(g.time).toLocaleDateString("en-GB") : "Read at " + clock(g.time)}.`)); return c;
}
function officialCard(x) {
  const w = x.warning, title = "Official landslide warning"; if (!w) return cardBox("", title, el("p", "say small", "Not available"), el("p", "note", "The DMC bulletin could not be loaded. Check dmc.gov.lk."));
  const text = ["Not listed", "Level 1, watch", "Level 2, alert", "Level 3, evacuate"][w.level], s = el("p", "say small", text); if (w.level) s.style.color = [0, COLOUR.yellow, COLOUR.amber, COLOUR.red][w.level];
  return cardBox("", title, s, el("p", "note", `Newest DMC bulletin found: ${nice(w.date)}${w.days > 1 ? `, ${w.days} days old. It may have ended, so check dmc.gov.lk` : ""}.`));
}
function banner(d, x) {
  const g = data.live && x?.gauge && !x.gauge.old && ["alert", "minor flood", "major flood"].includes(x.gauge.state) ? x.gauge : null, w = data.live && x?.warning && x.warning.days <= 1 && x.warning.level ? x.warning.level : 0, l = d.flood.level, out = [];
  const add = (t, title, text) => { const b = el("div", "banner", svg('<path d="M12 4 2.8 20h18.4L12 4Zm0 6v5m0 2.6v.1"/>'), el("b", "", title), el("p", "", text)); b.style.setProperty("--tone", t); b.setAttribute("role", "alert"); out.push(b); };
  if (g) add(GAUGE[g.state][1], `${g.gauge} river gauge is at ${GAUGE[g.state][0].toLowerCase()}`, `Official reading, ${Math.round(g.km)} km away: ${g.level} m. Follow the DMC, call 117.`);
  if (w) add([0, COLOUR.yellow, COLOUR.amber, COLOUR.red][w], `Official landslide warning, level ${w}`, "Issued by the DMC. Follow their instructions, call 117.");
  if (l === "red" || l === "amber") add(COLOUR[l], `${LEVEL[l]} for floods`, `Nimithi’s model, not an official warning. About ${l === "red" ? 17 : 14} in 100 alerts like this were right in our tests. ${data.live ? "Watch the DMC’s messages." : ""}`); return out;
}
function trend(w) {
  const box = el("section", "card glass wide"), holder = el("div"), tabs = (list, now, set) => { const t = el("div", "tabs"); for (const [k, n] of list) { const b = el("button", "", n); b.setAttribute("aria-pressed", String(k === now())); b.onclick = () => { set(k); [...t.children].forEach(c => c.setAttribute("aria-pressed", String(c === b))); draw(); }; t.append(b); } return t; };
  let what = "temp", days = 1; const h = w.hourly, first = h.time.findIndex(t => t.slice(0, 13) === w.current.time.slice(0, 13));
  function draw() { const n = days * 24, pts = h.time.slice(0, n).map((t, i) => ({ v: what === "temp" ? h.temperature_2m[i] : h.precipitation[i], name: `${new Date(t).toLocaleDateString("en-GB", { weekday: "short" })} ${t.slice(11)}` })), ticks = [];
    h.time.slice(0, n).forEach((t, i) => { if (days === 1 ? i % 3 === 0 : i % 24 === 12) ticks.push([i, days === 1 ? t.slice(11) : new Date(t).toLocaleDateString("en-GB", { weekday: "short" })]); });
    holder.replaceChildren(chart(pts, { bars: what === "rain", unit: what === "temp" ? " °C" : " mm", colour: what === "temp" ? "#e9c48a" : "#6cb8e6", floor: what === "rain" ? 0 : null, tall: 306, ticks, mark: first >= 0 ? { i: first, name: "now" } : null, label: `Hourly ${what === "temp" ? "temperature in °C" : "rain in mm"}, ${days === 1 ? "today" : days + " days"}` })); }
  box.append(el("div", "head", el("h3", "", "Hour by hour"), el("span", "", tabs([["temp", "Temperature, °C"], ["rain", "Rain, mm"]], () => what, k => what = k), tabs([[1, "Today"], [3, "3 days"], [7, "Week"]], () => days, k => days = k))), holder); draw(); return box;
}
function rainHistory(d) {
  const day = i => { const t = new Date(data.date + "T00:00"); t.setDate(t.getDate() + i - 29); return t.toLocaleDateString("en-GB", { day: "numeric", month: "short" }); }, pts = d.rain.map((v, i) => ({ v, name: day(i), colour: i < 30 ? "#6cb8e6" : "#e9c48a" }));
  const dl = el("dl"); for (const [k, v] of [["Last 3 days", sum(d.rain.slice(27, 30))], ["Last 30 days", sum(d.rain.slice(0, 30))], [data.live ? "Expected, next 3 days" : "Fell in the next 3 days", sum(d.rain.slice(30))]]) dl.append(el("dt", "", k), el("dd", "", v));
  return cardBox("wide", "Rain the model used, mm a day", chart(pts, { bars: true, unit: " mm", colour: "#6cb8e6", floor: 0, tall: 320, ticks: [0, 5, 10, 15, 20, 25, 29, 32].map(i => [i, day(i)]), mark: { i: 29, edge: true, end: true, name: data.live ? "today" : "chosen day" }, label: "Daily rain, 30 days before and 3 days after" }), dl);
}
function nearby(d) {
  const near = data.divisions.filter(x => x !== d).map(x => [111 * Math.hypot(x.lat - d.lat, x.lon - d.lon), x]).sort((a, b) => a[0] - b[0]).slice(0, 6);
  return cardBox("side", "Nearby divisions, flood risk", el("ul", "rows", ...near.map(([km, x]) => row(x, "flood", `${x.district}, ${Math.round(km)} km`))));
}
let drawn = 0;
async function drawDash() {
  const box = $("dash"), d = data?.divisions.find(x => x.id === chosen), mine = ++drawn; if (!d) { box.replaceChildren(el("p", "note", "Search for a division, or choose one on the map.")); return; }
  const n = names[d.id], name = el("div", "", el("h1", "", d.name)), other = el("p", "names", [n.si, n.ta].filter(Boolean).join(" · ")); name.append(other, el("p", "", `${d.district} District, ${nice(data.date, { weekday: "long", day: "numeric", month: "long", year: "numeric" })}`));
  const hero = el("header", "hero", name), top = el("div"), grid = el("div", "grid"), history = rainHistory(d), dl = el("dl"); document.title = `${d.name} | Nimithi`;
  for (const [k, v] of [["Floods since 2003", d.flood.past], ["Landslides since 2003", d.landslide.past]]) dl.append(el("dt", "", k), el("dd", "", String(v)));
  const past = cardBox(data.live ? "side" : "", data.live ? "Recorded here" : "Recorded before this day", dl), foot = el("p", "note foot", "Nimithi is a student project, not an official warning. Most of its alerts are false alarms, and “no alert” does not mean safe. In danger, call the DMC on 117.");
  const start = [riskCard(d, "flood"), riskCard(d, "landslide")];
  if (!data.live) { setScene(); hero.append(el("p", "", "A replay of a past day. Live weather is hidden.")); top.replaceChildren(...banner(d)); grid.append(...start, past, history, nearby(d)); start.concat(past).forEach(c => c.classList.add("side")); box.replaceChildren(hero, top, grid, foot); return; }
  const waiting = cardBox("full", "Live weather", el("p", "note", "Reading the live weather and river levels")); grid.append(...start, waiting, history, nearby(d)); top.replaceChildren(...banner(d)); box.replaceChildren(hero, top, grid, foot);
  let x; try { x = await weatherOf(d.id); } catch (e) { if (mine === drawn) waiting.replaceChildren(el("h3", "", "Live weather"), el("p", "error", e.message)); return; } if (mine !== drawn) return;
  top.replaceChildren(...banner(d, x)); const w = x.weather; setScene(w); const cards = [...start, gaugeCard(x), officialCard(x)];
  if (!w) { live.delete(d.id); waiting.replaceChildren(el("h3", "", "Live weather"), el("p", "error", "The live weather could not be downloaded. Check the internet connection and open this division again.")); grid.replaceChildren(...cards, waiting, history, el("div", "side"), nearby(d)); return; }
  const c = w.current, D = w.daily, word = sky(c.weather_code)[1]; hero.append(el("div", "now", icon(c.weather_code, c.is_day), el("b", "", deg(c.temperature_2m)), el("p", "", `${word}. High ${deg(D.temperature_2m_max[0])}, low ${deg(D.temperature_2m_min[0])}. Updated ${c.time.slice(11)}`)));
  const days = el("section", "days glass full"); days.setAttribute("aria-label", "Seven day forecast");
  D.time.forEach((t, i) => { const r = D.precipitation_sum[i]; days.append(el("div", "", el("span", "", i ? nice(t, { weekday: "short", day: "numeric" }) : "Today"), icon(D.weather_code[i]), el("b", "", deg(D.temperature_2m_max[i])), el("small", "", `Low ${deg(D.temperature_2m_min[i])}`), el("small", "wet", `${r >= 10 ? Math.round(r) : r} mm`))); });
  const wind = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"][Math.round(c.wind_direction_10m / 45) % 8], facts = el("dl");
  for (const [k, v] of [["Feels like", deg(c.apparent_temperature)], ["Humidity", c.relative_humidity_2m + "%"], ["Wind", `${Math.round(c.wind_speed_10m)} km/h from ${wind}`], ["Gusts", Math.round(c.wind_gusts_10m) + " km/h"], ["UV index", String(Math.round(c.uv_index))], ["Visibility", c.visibility === null ? "–" : (c.visibility / 1000).toFixed(0) + " km"], ["Pressure", Math.round(c.pressure_msl) + " hPa"], ["Sunrise, sunset", `${D.sunrise[0].slice(11)}, ${D.sunset[0].slice(11)}`]]) facts.append(el("dt", "", k), el("dd", "", v));
  const right = el("div", "side"); right.style.cssText = "display:grid;gap:14px;align-content:start"; right.append(nearby(d), past);
  grid.replaceChildren(...cards, days, trend(w), cardBox("side", "Weather now", facts), history, right);
}

/* ---------- moving between pages ---------- */
function show(name) {
  page = name; drop(); for (const n of ["map", "dash", "results"]) $("page-" + n).hidden = n !== name;
  document.querySelectorAll(".go").forEach(b => b.dataset.page === name ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current")); setScene(); scrollTo(0, 0);
  if (name === "map") { document.title = "Nimithi: flood and landslide early signs"; map.invalidateSize(); fit(); } if (name === "dash") drawDash(); if (name === "results") { document.title = "Model results | Nimithi"; drawResults(); }
}
function route() {
  const h = decodeURIComponent(location.hash.slice(1)); if (h === "results") return show("results");
  if (layers[h]) { chosen = h; return show("dash"); } show("map");
}
function open(id) {                         // the map flies to the division first, then its page opens
  drop(); const go = () => { location.hash = encodeURIComponent(id); }; if (page !== "map" || calm) return go();
  layers[id].setStyle({ color: "#f4efe6", weight: 2.5, opacity: 1 }).bringToFront(); let done = false; const once = () => { if (!done) { done = true; go(); paint(); } };
  map.flyToBounds(layers[id].getBounds(), { maxZoom: 11, duration: .9, ...(small.matches ? {} : { paddingBottomRight: [366, 0] }) }); map.once("moveend", () => setTimeout(once, 160)); setTimeout(once, 1600);
}
function drawMap() { drawLegend(); paint(); drawSummary(); }

async function load(date) {
  const mine = ++request; $("today").setAttribute("aria-pressed", String(!date)); $("date").value = date || ""; $("examples").value = [...$("examples").options].some(o => o.value === date) ? date : "";
  if (!document.body.classList.contains("loading")) $("summary").replaceChildren(el("p", "", date ? "Calculating the risk for this day" : "Downloading today’s forecast"));
  try { const got = await get("/api/risk" + (date ? "?date=" + date : "")); if (mine !== request) return; data = got; drawMap(); if (page === "dash") drawDash(); }
  catch (e) {
    if (mine !== request) return; const again = el("button", "", "Open 23 May 2017"); again.id = "again"; again.style.cssText = "margin-top:12px;padding:8px 14px;border:1px solid var(--gold);border-radius:10px"; again.onclick = () => load("2017-05-23");
    data = null; $("summary").replaceChildren(el("p", "error", e.message), date ? "" : again); dots.clearLayers(); gauges.clearLayers(); $("legend").replaceChildren(); $("list").replaceChildren(); $("dash").replaceChildren(el("p", "error", e.message)); for (const l of Object.values(layers)) l.setStyle({ fillColor: COLOUR["no data"], fillOpacity: .7 });
  }
}

/* ---------- model results ---------- */
function table(head, rows) {
  const t = el("table"), tr = (cells, tag) => el("tr", "", ...cells.map(c => el(tag, "", c)));
  t.append(el("thead", "", tr(head, "th")), el("tbody", "", ...rows.map(r => tr(r, "td")))); return el("div", "scroll", t);
}
async function drawResults() {
  const page = $("page-results"); let r;
  try { r = await get("/api/results"); } catch (e) { page.replaceChildren(el("p", "error", e.message)); return; }
  const f = r.flood, l = r.landslide, p0 = v => Math.round(v * 100) + "%", p1 = v => v === null ? "–" : (v * 100).toFixed(1) + "%";
  const lv = (x, h) => ["yellow", "amber", "red"].filter(k => x.by_level[k].alerts).map(k => [`${h}, ${k}${k === "red" ? "" : " or higher"}`, x.by_level[k].alerts.toLocaleString("en-GB"), p1(x.by_level[k].right), p1(x.by_level[k].caught)]);
  page.replaceChildren(
    el("h2", "", "Does it find more than a simple rain rule?"),
    el("p", "", `Both methods mark the riskiest 5% of cases in the test months. The flood model finds ${p0(f.model.caught_in_top_5pct)} of flood days there; a rain limit finds ${p0(f.simple_rule.caught_in_top_5pct)}.`),
    table(["Disaster days found", "Nimithi", "Rain rule"], [["Floods", p0(f.model.caught_in_top_5pct), p0(f.simple_rule.caught_in_top_5pct)], ["Landslides", p0(l.model.caught_in_top_5pct), p0(l.simple_rule.caught_in_top_5pct)]]),
    ...(r.years ? [el("h2", "", "Does it work on years it never saw?"),
      el("p", "", "The same model was trained again without the years it is tested on. The flood model stays ahead of the rain rule. The landslide model is weaker, so its alerts are experimental."),
      table(["Disaster days found in the riskiest 5%", "Nimithi", "Rain rule"], [["Floods, tested on 2023–2026", "flood", "later"], ["Floods, each block of years in turn", "flood", "blocks"], ["Landslides, tested on 2023–2026", "landslide", "later"], ["Landslides, each block of years in turn", "landslide", "blocks"]]
        .map(([n, h, t]) => [n, p0(r.years[h][t].model), p0(r.years[h][t].rule)]))] : []),
    el("h2", "", "How often are the alerts right?"),
    el("p", "", "Higher levels are right more often but catch fewer disasters. Most alerts are still false alarms."),
    table(["Level", "Alerts in test months", "Were right", "Disaster days caught"], [...lv(f, "Flood"), ...lv(l, "Landslide")]),
    el("h2", "", "Error scores on the test months"),
    table(["Hazard", "MAE", "RMSE", "R²"], [["Floods", f], ["Landslides", l]].map(([n, x]) => [n, ...["mae", "rmse", "r2"].map(k => x.errors.test[k].toFixed(3))])),
    el("p", "note", "MAE and RMSE look small because disasters are rare. The tests used rain that really fell, so results with a real forecast will be lower."));
}

/* ---------- start ---------- */
const stage = (text, part) => { $("loader-text").textContent = text; $("loader-fill").style.transform = `scaleX(${part})`; };
document.querySelectorAll(".go").forEach(b => b.onclick = () => { const p = b.dataset.page; if (p === "map") location.hash = ""; else if (p === "results") location.hash = "results"; else { const id = chosen || (data && (alerts()[0] || data.divisions[0]).id); if (id) location.hash = encodeURIComponent(id); } });
$("brand").onclick = $("back").onclick = () => { location.hash = ""; };
$("today").onclick = () => load(""); $("date").onchange = e => e.target.value && load(e.target.value); $("examples").onchange = e => e.target.value && load(e.target.value);
document.querySelectorAll("[data-hazard]").forEach(b => b.onclick = () => { hazard = b.dataset.hazard; document.querySelectorAll("[data-hazard]").forEach(x => x.setAttribute("aria-pressed", String(x === b))); if (data) drawMap(); });
addEventListener("hashchange", route); small.addEventListener("change", () => page === "map" && fit());
let sized; addEventListener("resize", () => { clearTimeout(sized); sized = setTimeout(() => { if (page === "map") { map.invalidateSize(); fit(); } }, 200); });
async function readOfficial() { try { official = await get("/api/official"); if (data && page === "map" && data.live) { drawLegend(); paint(); } } catch { official = null; } }
setInterval(() => { if (document.hidden || !data?.live) return; readOfficial(); if (page === "dash" && scrollY < 200) drawDash(); }, 6e5);

(async () => {
  hills(); makeSearch($("search-map"), "Search for a division"); makeSearch($("search-dash"), "Search for another division"); const began = Date.now();
  try {
    const [i, shapes] = await Promise.all([get("/api/info"), get("/web/divisions.geojson")]); info = i; $("date").min = i.first; $("date").max = i.last; stage("Reading today’s forecast", .45);
    L.geoJSON(shapes, { style: { fillColor: COLOUR.none, fillOpacity: .7, color: "#7fa3bb", weight: .55 }, onEachFeature: (f, layer) => { const id = f.properties.id; layers[id] = layer; names[id] = f.properties; layer.on({ click: () => data && open(id), mouseover: () => lift(id), mouseout: drop }); } }).addTo(map);
    fit(); readOfficial(); await load(new URLSearchParams(location.search).get("date") || ""); stage("330 divisions ready", 1);
  } catch (e) { $("summary").replaceChildren(el("p", "error", e.message)); }
  route(); setTimeout(() => document.body.classList.remove("loading"), Math.max(350, (calm ? 0 : 2600) - (Date.now() - began)));
})();
