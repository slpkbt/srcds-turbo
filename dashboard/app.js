"use strict";

const byId = id => document.getElementById(id);
const list = value => Array.isArray(value) ? value : [];
const unknown = "—";
const text = value => ["number", "string"].includes(typeof value) ? String(value) : unknown;
const finite = Number.isFinite;
const t = key => Object.hasOwn(messages, key) ? messages[key][language === "ru" ? 1 : 0] : text(key);
const fmt = (value, places = 2) => finite(value) ? value.toFixed(places).replace(".", language === "ru" ? "," : ".") : unknown;
const unit = (value, key, places) => finite(value) ? fmt(value, places) + " " + t(key) : unknown;
const stamp = ms => new Date(ms).toTimeString().slice(0, 8);
let language = navigator.language.toLowerCase().startsWith("ru") ? "ru" : "en";
try { language = localStorage.getItem("language") || language; } catch {}
let sample = {state: "loading"}, paused = false, duration = 60, selected = null, pinned = null;
let report = {state: "loading"}, page = 0;
const filters = ["variant", "scene", "bots"];

function el(tag, value, cls) {
  const node = document.createElement(tag);
  if (value !== undefined) node.textContent = text(value);
  if (cls) node.className = cls;
  return node;
}

function field(label, value, hint, cls) {
  const row = el("div");
  const val = el("dd", value, cls);
  if (hint) val.append(el("small", hint));
  row.append(el("dt", t(label)), val);
  return row;
}

function table(columns, data) {
  const tbl = el("table");
  const head = tbl.createTHead().insertRow();
  columns.forEach(label => head.append(el("th", label)));
  const body = tbl.createTBody();
  for (const values of data) {
    const row = body.insertRow();
    for (const value of values) row.append(value instanceof Node ? value : el("td", text(value)));
  }
  return tbl;
}

function translate() {
  document.documentElement.lang = language;
  document.querySelectorAll("[data-t]").forEach(node => node.textContent = t(node.dataset.t));
  document.querySelectorAll("[data-lang]").forEach(btn => btn.setAttribute("aria-pressed", btn.dataset.lang === language));
  document.querySelectorAll("[data-window]").forEach(btn => btn.textContent = unit(+btn.dataset.window / 60, "min", 0));
  byId("scope").setAttribute("aria-label", t("chartMetric"));
  byId("graph").title = t("pinHelp");
  byId("runs").setAttribute("aria-label", t("benchmarks"));
  render();
  renderResults();
}

// Keep the plot in real time. A long gap between exports breaks each path.
function samples() {
  const history = list(sample.history);
  const end = history.at(-1)?.[0];
  return history.filter(row => end - row[0] <= duration * 1000);
}

function svg(tag, attrs, value) {
  const item = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [key, val] of Object.entries(attrs)) item.setAttribute(key, val);
  if (value !== undefined) item.textContent = value;
  return item;
}

function plot() {
  const data = samples();
  const graph = byId("graph"), chart = byId("chart");
  if (!data.length || !chart.clientWidth) return;
  const width = chart.clientWidth, height = chart.clientHeight;
  const rate = byId("scope").value === "rate";
  const tracks = rate ? [4, 5] : [1, 2, 3];
  const labels = ["", "average", "P95", "P99", "tickrate", "target"];
  const inks = ["", "var(--accent)", "var(--blue)", "var(--amber)", "var(--mute)"];
  const color = col => col === 4 ? 1 : col === 5 ? 4 : col;
  const value = (row, col) => col === 5 ? sample.stats.target : row[col];
  const units = rate ? "hz" : "ms";
  if (pinned != null && !data.some(row => row[0] === pinned)) pinned = null;
  const focus = pinned ?? selected;
  const index = focus == null ? data.length - 1 : data.reduce((best, row, i) =>
    Math.abs(row[0] - focus) < Math.abs(data[best][0] - focus) ? i : best, 0);
  const current = data[index];
  const legends = tracks.map(col => {
    const item = el("span");
    item.append(el("i", undefined, "line-" + color(col)), t(labels[col]), el("b", unit(value(current, col), units)));
    return item;
  });
  byId("legend").replaceChildren(...legends);
  const count = current[6] ?? (index === data.length - 1 ? sample.stats.samples : null);
  byId("readout").textContent = (finite(count) ? t("intervalCount") + " " + count + " · " : "") + stamp(current[0]);
  byId("history-help").textContent = t((rate ? "tickrate" : sample.stats.timing === "cpu" ? "cpu" : "interval") + "Info") +
    " " + t(pinned == null ? "pointHelp" : "pinned");
  graph.setAttribute("aria-label", byId("scope").selectedOptions[0].textContent);
  graph.setAttribute("aria-valuemax", data.length - 1);
  graph.setAttribute("aria-valuenow", index);
  graph.setAttribute("aria-valuetext", [stamp(current[0]), ...tracks.map(c => t(labels[c]) + " " + unit(value(current, c), units))].join(", "));
  const values = data.flatMap(row => tracks.map(col => value(row, col))).filter(finite);
  if (!values.length) return chart.replaceChildren();
  const min = Math.min(...values), max = Math.max(...values);
  const step = Math.max(Math.ceil((max - min) / 3 * 10) / 10, rate ? .5 : .2);
  const low = Math.max(0, Math.floor(((min + max) / 2 - 2 * step) / step + .5) * step);
  const left = 48, right = width - 6, top = 10, bottom = height - 27;
  const start = data[0][0], end = data.at(-1)[0];
  const x = time => start === end ? right : left + (time - start) / (end - start) * (right - left);
  const y = v => bottom - (v - low) / (4 * step) * (bottom - top);
  const nodes = [];
  for (let i = 0; i <= 4; i++) {
    const n = low + step * i;
    nodes.push(svg("path", {d: "M" + left + " " + y(n) + "H" + right, class: "grid"}));
    nodes.push(svg("text", {x: left - 9, y: y(n) + 4, "text-anchor": "end"}, fmt(n, 1)));
  }
  const ticks = Math.min(Math.floor((right - left) / 88), Math.floor((end - start) / 1000));
  for (let i = 0; i <= ticks; i++) {
    const time = ticks ? start + (end - start) * i / ticks : end;
    nodes.push(svg("text", {x: x(time), y: height - 4, "text-anchor": i === ticks ? "end" : i ? "middle" : "start"}, stamp(time)));
  }
  for (const col of tracks.slice().reverse()) {
    const ink = inks[color(col)];
    const path = [];
    let previous;
    for (const row of data) {
      const v = value(row, col);
      if (!finite(v)) { previous = undefined; continue; }
      const move = previous == null || row[0] - previous > 3500;
      path.push((move ? "M" : "L") + x(row[0]).toFixed(2) + " " + y(v).toFixed(2));
      previous = row[0];
    }
    nodes.push(svg("path", {d: path.join(""), fill: "none", stroke: ink, "stroke-width": col === 5 ? 1.5 : 2,
                              "stroke-linejoin": "round", "stroke-dasharray": col === 5 ? "6 4" : "none"}));
  }
  nodes.push(svg("line", {x1: x(current[0]), x2: x(current[0]), y1: top, y2: bottom, class: "cursor"}));
  for (const col of tracks) {
    if (finite(value(current, col))) nodes.push(svg("circle", {
      cx: x(current[0]), cy: y(value(current, col)), r: 3.5, stroke: "var(--base)", fill: inks[color(col)]
    }));
  }
  chart.replaceChildren(...nodes);
}

function inspect(event) {
  if (event.type === "pointermove" && pinned != null) return;
  const data = samples();
  if (!data.length) return;
  const box = byId("graph").getBoundingClientRect();
  const fraction = Math.min(1, Math.max(0, (event.clientX - box.left - 48) / (box.width - 54)));
  selected = data[0][0] + (data.at(-1)[0] - data[0][0]) * fraction;
  if (event.type === "pointerdown") {
    const time = data.reduce((best, row) =>
      Math.abs(row[0] - selected) < Math.abs(best - selected) ? row[0] : best, data[0][0]);
    pinned = pinned === time ? null : time;
    selected = null;
  }
  plot();
}

byId("graph").addEventListener("pointermove", inspect);
byId("graph").addEventListener("pointerdown", inspect);
byId("graph").addEventListener("pointerleave", e => {
  if (e.pointerType === "mouse") { selected = null; plot(); }
});
byId("graph").addEventListener("keydown", e => {
  const data = samples();
  if (e.key === "Escape") {
    selected = pinned = null;
    plot();
    return;
  }
  const current = +e.currentTarget.getAttribute("aria-valuenow");
  const keys = {ArrowLeft: current - 1, ArrowRight: current + 1, Home: 0, End: data.length - 1};
  if (!data.length || !Object.hasOwn(keys, e.key)) return;
  e.preventDefault();
  pinned = data[Math.min(data.length - 1, Math.max(0, keys[e.key]))][0];
  selected = null;
  plot();
});
new ResizeObserver(plot).observe(byId("graph"));
byId("scope").addEventListener("change", plot);

function resources() {
  const info = sample.resources;
  byId("system").hidden = sample.state !== "live";
  byId("process").hidden = !info;
  byId("process").replaceChildren(
    field("process", finite(info?.cpu) ? fmt(info.cpu, 1) + "%" : unknown),
    field("memory", unit(info?.rss, "mib", 1))
  );
  byId("host-caption").textContent = sample.psutil ? t("host") : t("noResources");
  byId("cores").replaceChildren(...list(info?.cores).map((usage, i) => {
    const bar = el("div"), label = el("span");
    label.append("CPU " + i, el("b", fmt(usage, 0) + "%"));
    const meter = svg("svg", {"aria-hidden": true});
    meter.append(svg("rect", {width: usage + "%", height: 5, fill: usage >= 95 ? "var(--amber)" : "var(--blue)"}));
    bar.append(label, meter);
    return bar;
  }));
}

function diagnostics(stats) {
  const mods = stats.modules || {};
  byId("version").textContent = text(stats.version);
  const keys = ["workers", "queries", "compression", "precision", "guard", "profiler", "telemetry"]
    .filter(key => Object.hasOwn(mods, key));
  byId("modules").replaceChildren(...keys.map(key => {
    const value = mods[key];
    if (typeof value !== "boolean") return field(key, t(value));
    const flag = value ? "on" : "off";
    const count = key === "workers" && value && finite(stats.worker_count) ? " · " + stats.worker_count : "";
    return field(key, t(flag) + count, "", "flag " + flag);
  }));
  const counters = ["queue", "completed", "dropped", "work_ms", "hits", "misses", "cpu_avg_ms", "overhead_us", "export_us",
    "snapshots", "write_ms", "write_errors", "skipped_exports"];
  const active = counters.filter(k => finite(stats[k]));
  byId("worker-detail").hidden = !active.length;
  byId("worker-extra").replaceChildren(...active.map(k =>
    field(k, k === "cpu_avg_ms" && stats[k] === 0 ? t("belowResolution")
      : k.endsWith("_us") ? unit(stats[k], "us") : k.endsWith("_ms") ? unit(stats[k], "ms", 3) : stats[k])));
  const phys = stats.physics || {};
  byId("guard").dataset.state = phys.state;
  byId("guard").textContent = t(phys.state);
  const enabled = phys.state && !["off", "unsupported"].includes(phys.state);
  byId("physics").hidden = byId("guard-detail").hidden = !enabled;
  byId("physics").replaceChildren(field("mode", t(phys.mode)), field("simulation", unit(phys.ms, "ms", 3)),
    field("peak_ms", unit(phys.peak_ms, "ms", 3)), field("active", phys.active), field("limits", phys.limited));
  const extra = ["props", "constrained", "contacts", "warnings", "actions", "overruns"];
  byId("physics-extra").replaceChildren(field("avg_ms", unit(phys.avg_ms, "ms", 3)),
    ...extra.map(k => field(k, phys[k])), field("cost_us", unit(phys.cost_us, "us")));
  const events = list(stats.events).filter(Boolean).map(event => {
    const line = el("li");
    line.append(el("time", event.time), text(event.message ?? event));
    return line;
  });
  byId("events").replaceChildren(...(events.length ? events : [el("li", t("quiet"), "muted")]));
  const top = list(stats.addons).filter(Boolean);
  byId("prof-window").textContent = mods.profiler ? unit(stats.profiler_elapsed_s, "s", 0) : "";
  byId("prof-info").textContent = top.length ? t("profInfo") : t(mods.profiler ? "profilerWaiting" : "profilerOff");
  byId("top-addons").replaceChildren();
  if (top.length) {
    byId("top-addons").append(table(["addon", "calls", "total", "max"].map(t),
      top.map(row => [row.name, row.calls, unit(row.total_ms, "ms"), unit(row.max_ms, "ms")])));
  }
}

function render() {
  const status = paused ? "paused" : sample.state;
  const stats = sample.stats;
  byId("state").textContent = t(status);
  byId("state").dataset.state = status;
  byId("notice").hidden = sample.state === "live";
  byId("notice").textContent = t(sample.state + "Info");
  byId("pause").disabled = !paused && sample.state !== "live";
  byId("pause").setAttribute("aria-pressed", paused);
  byId("pause").querySelector("span").textContent = t(paused ? "resume" : "pause");
  byId("contents").hidden = !stats;
  byId("map").textContent = text(stats?.map || "SRCDS Turbo");
  byId("mode").textContent = text(stats?.mode || "");
  byId("profile").textContent = t(stats?.profile || "");
  byId("stamp").textContent = stats ? new Date(sample.history.at(-1)[0]).toLocaleString(language, {
    hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false,
    ...(sample.state !== "live" ? {day: "2-digit", month: "short"} : {})
  }) : "";
  if (!stats) return;
  byId("summary").replaceChildren(
    field("currentRate", unit(stats.tickrate, "hz"), t("target") + " " + fmt(stats.target)),
    field("interval", unit(stats.interval_ms, "ms")),
    field("players", (finite(stats.players) && finite(stats.bots) ? stats.players - stats.bots : unknown)
      + " / " + text(stats.bots)),
    field("entities", stats.entities)
  );
  byId("scope").options[0].textContent = t(stats.timing === "cpu" ? "cpu" : "interval");
  byId("scope").options[1].textContent = t("tickrate");
  document.querySelectorAll("[data-window]").forEach(btn => btn.setAttribute("aria-pressed", +btn.dataset.window === duration));
  plot();
  resources();
  diagnostics(stats);
}

function renderResults(reset = false) {
  byId("results").hidden = report.state !== "ok";
  byId("refresh").disabled = report.state === "loading";
  byId("result-info").textContent = t(({ok: "benchOk", invalid: "benchInvalid", none: "benchNone",
                                        lost: "benchLost", loading: "loadingInfo"})[report.state]);
  if (report.state !== "ok") return;
  for (const key of filters) {
    const select = byId(key), before = reset ? "" : select.value;
    const items = [...new Set(report.rows.map(row => row[key]).filter(value => value != null))];
    if (key === "bots") items.sort((a,b) => a - b);
    select.replaceChildren(new Option(t("all"), ""),
      ...items.map(s => new Option(key === "scene" ? t(s) : text(s), text(s), false, text(s) === before)));
  }
  showPage();
}

function showPage() {
  const rows = report.rows.filter(row => filters.every(key =>
    !byId(key).value || byId(key).value === text(row[key])));
  const size = 25;
  page = Math.max(0, Math.min(page, Math.ceil(rows.length / size) - 1));
  const first = page * size, last = Math.min(rows.length, first + size);
  byId("count").textContent = t("runs") + " · " + rows.length;
  byId("page").hidden = rows.length <= size;
  byId("prev").disabled = page === 0;
  byId("next").disabled = last === rows.length;
  byId("range").textContent = (first + 1) + "–" + last + " / " + rows.length;
  const labelled = (name, suffix) => t(name) + ", " + t(suffix);
  const headers = [...["variant", "status", "bots", "moving", "round", "scene", "mode", "map"].map(t),
    labelled("actual", "hz"), labelled("target", "hz"), labelled("average", "ms"),
    labelled("P95", "ms"), labelled("P99", "ms"), labelled("P99.9", "ms"), labelled("max", "ms"),
    labelled("perTick", "ms"), labelled("threadCpu", "%"), labelled("processCpu", "%"),
    labelled("rss", "mib"), labelled("startup", "s"), labelled("duration", "s"),
    ...[50,100,250].map(n => "> " + unit(n, "ms", 0)), t("cpus")];
  byId("runs").replaceChildren(table(headers, rows.slice(first, last).map(row => [
    "#" + (report.rows.indexOf(row) + 1) + " · " + row.variant,
    el("td", t(row.status), row.status === "ok" ? "on" : "bad"),
    row.bots, row.moving_bots, row.round, t(row.scene), row.mode, row.map, fmt(row.actual_hz), fmt(row.target_hz),
    fmt(row.interval_avg_ms), fmt(row.interval_p95_ms), fmt(row.interval_p99_ms),
    fmt(row.interval_p999_ms), fmt(row.interval_max_ms), fmt(row.thread_avg_ms), fmt(row.thread_pct, 1),
    fmt(row.process_pct, 1), fmt(row.rss_peak_mib, 1), fmt(row.startup_s), fmt(row.seconds),
    row.over_50ms, row.over_100ms, row.over_250ms,
    list(row.cpus).join(", ") || unknown
  ])));
}

async function read(url) {
  const response = await fetch(url, {cache: "no-store", signal: AbortSignal.timeout(5000)});
  if (!response.ok) throw new Error("HTTP " + response.status);
  return response.json();
}

async function loadResults() {
  byId("refresh").disabled = true;
  try { report = await read("/results"); }
  catch { report = {state: "lost"}; }
  renderResults();
}

let reading = false;
async function update() {
  if (reading || paused || document.hidden || byId("monitor").hidden) return;
  reading = true;
  try {
    const latest = await read("/snapshot");
    if (!paused) sample = latest;
  } catch {
    if (!paused) sample = {...sample, state: "lost"};
  } finally {
    reading = false;
  }
  if (!paused) render();
}

function route() {
  const bench = location.hash === "#benchmarks";
  byId("monitor").hidden = bench;
  byId("benchmarks").hidden = !bench;
  document.querySelectorAll("nav a").forEach(anchor => {
    if (anchor.hash === (bench ? "#benchmarks" : "#monitor")) anchor.setAttribute("aria-current", "page");
    else anchor.removeAttribute("aria-current");
  });
  if (bench) loadResults();
  else { render(); update(); }
}

document.querySelectorAll("[data-lang]").forEach(btn => btn.addEventListener("click", () => {
  language = btn.dataset.lang;
  try { localStorage.setItem("language", language); } catch {}
  translate();
}));
document.querySelectorAll("[data-window]").forEach(btn => btn.addEventListener("click", () => {
  duration = +btn.dataset.window;
  selected = null;
  render();
}));
byId("pause").addEventListener("click", () => {
  paused = !paused;
  selected = null;
  if (paused) render();
  else update();
});
byId("refresh").addEventListener("click", loadResults);
filters.forEach(key => byId(key).addEventListener("change", () => { page = 0; showPage(); }));
byId("prev").addEventListener("click", () => { page--; showPage(); });
byId("next").addEventListener("click", () => { page++; showPage(); });
window.addEventListener("hashchange", route);
document.addEventListener("visibilitychange", update);
translate();
route();
setInterval(update, 1000);
