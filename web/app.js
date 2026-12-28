"use strict";
const $ = id => document.getElementById(id);
const COLOUR = { red: "#A81E1E", amber: "#DE7A1C", yellow: "#F2C531", none: "#EDF2F1", "no data": "#A9B8BD", "not covered": "#D3DEDF" };
const LEVEL = { red: "Red alert", amber: "Amber alert", yellow: "Yellow alert", none: "No alert", "no data": "No weather data", "not covered": "Not covered for landslides" };
const RANK = { red: 3, amber: 2, yellow: 1 };
const WORD = { flood: { one: "flood", did: "Flooded", not: "No flood recorded" }, landslide: { one: "landslide", did: "Landslide", not: "No landslide recorded" } };
const PART = {
  test: "Test month: the model never saw this day, so this is a fair check.",
  tune: "Tuning month: this day helped to set the alert levels, so it is not a fully fair check.",
  train: "Training month: the model learned from this day, so a good result here proves little."
};
let info, data, hazard = "flood", chosen = null, request = 0;
const layers = {}, names = {};

/* small helper: el("p", "class", "text" or children) */
function el(tag, cls, ...kids) {
  const e = document.createElement(tag); if (cls) e.className = cls;
  e.append(...kids.filter(k => k !== null && k !== undefined)); return e;
}
const chip = level => el("span", "chip " + (COLOUR[level] ? level.split(" ")[0] : ""));
const percent = c => c === null ? "–" : c < 0.001 ? "under 0.1%" : hazard === "landslide" && c > 0.02 ? "over 2%" : (c * 100).toFixed(1) + "%";   // tests: landslide chances above 2% cannot be trusted
const nice = d => new Date(d + "T00:00").toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });

async function get(url) {
  let r, body;
  try { r = await fetch(url); body = await r.json(); }
  catch { throw new Error("The app is not answering. Check that web_app.py is still running."); }
  if (!r.ok) throw new Error(body.error || "Something went wrong. Look at the window where web_app.py is running.");
  return body;
}

/* ---------- map ---------- */
const map = L.map("map", { zoomSnap: 0.25, minZoom: 7, maxZoom: 13, attributionControl: true });
map.attributionControl.setPrefix(false).addAttribution("Weather: Open-Meteo (CC BY 4.0). Boundaries: Survey Department of Sri Lanka, OCHA. Map: Leaflet");
const island = L.latLngBounds([5.88, 79.5], [9.88, 81.95]);
const fit = () => map.fitBounds(island, { padding: [12, 12] }); fit();
const dots = L.layerGroup().addTo(map);
const key = L.control({ position: "topright" });
key.onAdd = () => { key.box = el("div", "map-key"); return key.box; };
key.addTo(map);

function drawKey() {
  const ul = el("ul", "key");
  for (const l of hazard === "flood" ? ["red", "amber", "yellow", "none"] : ["amber", "yellow", "none"]) ul.append(el("li", "", chip(l), LEVEL[l]));
  if (hazard === "landslide") { const c = el("span", "chip"); c.style.background = COLOUR["not covered"]; ul.append(el("li", "", c, "Not covered")); }
  if (!data.live) ul.append(el("li", "", el("span", "chip dot"), `A ${WORD[hazard].one} started within 3 days`));
  key.box.replaceChildren(ul);
}

function paint() {
  dots.clearLayers();
  for (const d of data.divisions) {
    const layer = layers[d.id], r = d[hazard], on = d.id === chosen;
    layer.setStyle({ fillColor: COLOUR[r.level], fillOpacity: 1, color: on ? "#14303A" : "#93A8AF", weight: on ? 3 : 0.7 });
    if (on) layer.bringToFront();
    layer.setTooltipContent(`<b>${d.name}</b><br>${LEVEL[r.level]}${r.chance === null ? "" : ", chance " + percent(r.chance)}`);
    if (r.happened === 1) L.circleMarker([d.lat, d.lon], { radius: 4, stroke: true, color: "#fff", weight: 1, fillColor: "#14303A", fillOpacity: 1, interactive: false }).addTo(dots);
  }
}

/* ---------- side panel ---------- */
const alerts = () => data.divisions.filter(d => RANK[d[hazard].level])
  .sort((a, b) => RANK[b[hazard].level] - RANK[a[hazard].level] || b[hazard].chance - a[hazard].chance);

function drawSummary() {
  const a = alerts(), box = $("summary"), w = WORD[hazard].one;
  const n = l => a.filter(d => d[hazard].level === l).length;
  const parts = ["red", "amber", "yellow"].filter(n).map(l => `${n(l)} ${l}`).join(", ");
  box.replaceChildren(el("h2", "", data.live ? `Today, ${nice(data.date)}` : nice(data.date)),
    el("p", "big", a.length ? `${a.length} divisions have a ${w} alert for the next 3 days: ${parts}.` : `No division has a ${w} alert for the next 3 days.`));
  if (data.live) box.append(el("p", "note", "Made from the live Open-Meteo forecast. “No alert” does not mean safe."));
  else if (data.date > info.records_until) box.append(el("p", "note", "There are no disaster records for this day, so the result cannot be checked."));
  else {
    const hit = a.filter(d => d[hazard].happened === 1).length, all = data.divisions.filter(d => d[hazard].happened === 1).length;
    const unknown = a.filter(d => d[hazard].happened === null).length;
    box.append(el("p", "", all ? `What happened: a ${w} started in ${all} divisions. The alerts found ${hit} of them and missed ${all - hit}.`
                               : `What happened: no new ${w} was recorded in the next 3 days.`));
    if (unknown) box.append(el("p", "note", `${unknown} alerts cannot be checked, because a ${w} was already happening or the record is unclear.`));
    if (data.part) box.append(el("p", "note", PART[data.part]));
  }
  if (hazard === "landslide") box.append(el("p", "note", "Landslide alerts are experimental: in our tests only about 1 to 3 in 100 were right. Use them only to compare areas."));
  if (data.note) box.append(el("p", "error", data.note));
}

function drawList() {
  const box = $("list"), find = el("input", "find"); find.type = "search"; find.placeholder = "Find a division or district"; find.setAttribute("aria-label", find.placeholder);
  const title = el("h3", ""), ul = el("ul", "rows");
  const fill = () => {
    const q = find.value.trim().toLowerCase(), rows = q ? data.divisions.filter(d => d.id.toLowerCase().includes(q))
      .sort((a, b) => b.name.toLowerCase().startsWith(q) - a.name.toLowerCase().startsWith(q)) : alerts();
    title.textContent = q ? (rows.length ? "Search results" : "No division found. Check the spelling.") : rows.length ? "Alerts, highest risk first" : "";
    ul.replaceChildren(...rows.slice(0, 120).map(d => {
      const r = d[hazard], known = !data.live && r.happened !== null;
      const b = el("button", "", chip(r.level), el("span", "", d.name, el("small", "", d.district)),
        el("span", "right", percent(r.chance), known ? el("small", "", r.happened ? WORD[hazard].did : WORD[hazard].not) : null));
      b.onclick = () => choose(d.id, true); return el("li", "", b);
    }));
  };
  find.oninput = fill; box.replaceChildren(find, title, ul); fill();
}

function rainChart(rain) {
  const W = 370, H = 150, base = 118, top = 18, step = W / 33, max = Math.max(20, ...rain.map(v => v || 0));
  const bars = rain.map((v, i) => { const h = (v || 0) / max * (base - top);
    return `<rect x="${(i * step + 1).toFixed(1)}" y="${(base - h).toFixed(1)}" width="${(step - 2).toFixed(1)}" height="${h.toFixed(1)}" fill="${i < 30 ? "#7FA3AF" : "#0E5A6B"}"><title>${v === null ? "no data" : v + " mm"}</title></rect>`; }).join("");
  const peak = rain.indexOf(Math.max(...rain.map(v => v || 0))), px = Math.min(W - 24, Math.max(24, (peak + .5) * step));
  const box = el("div"); box.innerHTML = `<svg viewBox="0 0 ${W} ${H}" width="100%" role="img" aria-label="Daily rain, 30 days before and 3 days after">
    ${bars}<line x1="0" x2="${W}" y1="${base}" y2="${base}" stroke="#93A8AF"/>
    ${rain[peak] ? `<text x="${px}" y="${base - rain[peak] / max * (base - top) - 5}" text-anchor="middle">${Math.round(rain[peak])} mm</text>` : ""}
    <text x="0" y="137">30 days ago</text><text x="${30 * step - 5}" y="137" text-anchor="end">${data.live ? "today" : "chosen day"}</text><text x="${W}" y="137" text-anchor="end">+3</text></svg>`;
  return box;
}

function drawDetail() {
  const box = $("detail"), d = data.divisions.find(x => x.id === chosen);
  box.hidden = !d; $("list").hidden = !!d; if (!d) return;
  const r = d[hazard], n = names[d.id], sum = a => a.some(v => v === null) ? "–" : Math.round(a.reduce((s, v) => s + v, 0)) + " mm";
  const back = el("button", "back", "Back to the list"); back.onclick = () => choose(null);
  const other = [n.si, n.ta].filter(Boolean).join(" · "), times = r.chance === null ? null : r.chance / info.usual[hazard];
  const dl = el("dl"); const add = (k, v) => dl.append(el("dt", "", k), el("dd", "", v));
  add("Rain, last 3 days", sum(d.rain.slice(27, 30))); add("Rain, last 30 days", sum(d.rain.slice(0, 30)));
  add(data.live ? "Rain expected, next 3 days" : "Rain that fell, next 3 days", sum(d.rain.slice(30)));
  add(`${hazard === "flood" ? "Floods" : "Landslides"} recorded here since 2003`, String(r.past));
  box.replaceChildren(back, el("h2", "", d.name), el("p", "note", `${d.district} District${other ? " · " + other : ""}`),
    el("p", "big", chip(r.level), LEVEL[r.level]));
  if (r.chance !== null) box.append(el("p", "", `Chance of a ${WORD[hazard].one} starting in the next 3 days: ${percent(r.chance)}. ` +
    (hazard === "landslide" && r.chance > 0.02 ? "Our tests showed that higher landslide chances cannot be told apart." : times >= 1.5 ? `That is about ${Math.round(times)} times the average day.` : times <= 0.67 ? "That is below the average day." : "That is close to the average day.")));
  if (!data.live && r.happened !== null) box.append(el("p", "", `What happened: ${r.happened ? `a ${WORD[hazard].one} started here` : `no new ${WORD[hazard].one} was recorded here`} in the next 3 days.`));
  box.append(el("h3", "", "Daily rain"), rainChart(d.rain), dl);
}

function choose(id, zoom) {
  chosen = id; paint(); drawDetail();
  if (id) $("detail").scrollIntoView({ block: "start" });
  if (id && zoom) map.flyToBounds(layers[id].getBounds(), { maxZoom: 9.5, duration: matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 0.6 });
  if (!id) fit();
}
function draw() { drawKey(); paint(); drawSummary(); drawList(); drawDetail(); }

async function show(date) {
  const mine = ++request;
  $("today").setAttribute("aria-pressed", String(!date)); $("date").value = date || "";
  $("examples").value = [...$("examples").options].some(o => o.value === date) ? date : "";
  $("summary").replaceChildren(el("p", "", date ? "Calculating the risk for this day…" : "Downloading today’s forecast…"));
  try {
    const got = await get("/api/risk" + (date ? "?date=" + date : "")); if (mine !== request) return;
    data = got; draw();
  } catch (e) {
    if (mine !== request) return;
    const again = el("button", "back", "Open 23 May 2017 instead"); again.onclick = () => show("2017-05-23");
    $("summary").replaceChildren(el("p", "error", e.message), date ? "" : again);
    data = null; dots.clearLayers(); key.box.replaceChildren(); $("list").replaceChildren(); $("detail").hidden = true;
    for (const l of Object.values(layers)) l.setStyle({ fillColor: COLOUR["no data"], fillOpacity: 1, color: "#93A8AF", weight: .7 }).setTooltipContent("No prediction yet");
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
function page(name) {
  for (const n of ["map", "results"]) { $("page-" + n).hidden = n !== name; $("tab-" + n).setAttribute("aria-pressed", String(n === name)); }
  if (name === "results") drawResults(); else map.invalidateSize();
}
$("tab-map").onclick = () => page("map"); $("tab-results").onclick = () => page("results");
$("today").onclick = () => show("");
$("date").onchange = e => e.target.value && show(e.target.value);
$("examples").onchange = e => e.target.value && show(e.target.value);
document.querySelectorAll("[data-hazard]").forEach(b => b.onclick = () => {
  hazard = b.dataset.hazard; document.querySelectorAll("[data-hazard]").forEach(x => x.setAttribute("aria-pressed", String(x === b)));
  if (data) draw();
});

(async () => {
  try {
    const [i, shapes] = await Promise.all([get("/api/info"), get("/web/divisions.geojson")]);
    info = i; $("date").min = i.first; $("date").max = i.last;
    L.geoJSON(shapes, { style: { fillColor: COLOUR.none, fillOpacity: 1, color: "#93A8AF", weight: .7 }, onEachFeature: (f, layer) => {
      layers[f.properties.id] = layer; names[f.properties.id] = f.properties;
      layer.bindTooltip("", { sticky: true }).on("click", () => data && choose(f.properties.id));
    } }).addTo(map);
    fit(); show(new URLSearchParams(location.search).get("date") || "");
  } catch (e) { $("summary").replaceChildren(el("p", "error", e.message)); }
})();
