"use strict";

// Dashboard for the paper-trading engine. Session auth is an HttpOnly cookie;
// every mutating call sends the dashboard header the server requires (CSRF guard).

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
const inr = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2 });
const money = (v) => (v === null || v === undefined ? "असीमित" : "₹" + inr.format(v));

async function api(path, { method = "GET", body } = {}) {
  const headers = { "X-Akhand-Dashboard": "1" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const res = await fetch(path, {
    method,
    headers,
    credentials: "same-origin",
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  let data = null;
  try { data = await res.json(); } catch { data = null; }
  if (!res.ok) {
    const detail = data && data.detail;
    const text = Array.isArray(detail)
      ? detail.map((d) => `${(d.loc || []).slice(1).join(".")}: ${d.msg}`).join("; ")
      : detail || `HTTP ${res.status}`;
    const err = new Error(text);
    err.status = res.status;
    throw err;
  }
  return data;
}

function say(el, text, ok) {
  el.textContent = text;
  el.className = "msg " + (ok ? "ok" : "bad");
}

function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === "class") node.className = v;
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else node.setAttribute(k, v);
  }
  for (const c of children) node.append(c instanceof Node ? c : document.createTextNode(String(c)));
  return node;
}

/* ---------- session ---------- */

async function showApp() {
  $("#login-view").hidden = true;
  $("#app-view").hidden = false;
  $("#logout").hidden = false;
  $("#kill-badge").hidden = false;
  await refreshState();
}

function showLogin() {
  $("#login-view").hidden = false;
  $("#app-view").hidden = true;
  $("#logout").hidden = true;
  $("#kill-badge").hidden = true;
}

$("#login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const input = $("#login-token");
  try {
    await api("/v1/session", { method: "POST", body: { token: input.value } });
    input.value = "";
    $("#login-error").textContent = "";
    await showApp();
  } catch (err) {
    $("#login-error").textContent = err.status === 401 ? "Token ग़लत है।" : err.message;
  }
});

$("#logout").addEventListener("click", async () => {
  await api("/v1/session/close", { method: "POST" }).catch(() => {});
  showLogin();
});

/* ---------- tabs ---------- */

for (const tab of $$(".tab")) {
  tab.addEventListener("click", () => {
    for (const t of $$(".tab")) t.classList.toggle("active", t === tab);
    for (const p of $$(".panel")) p.hidden = p.dataset.panel !== tab.dataset.tab;
    if (tab.dataset.tab === "overview") refreshState();
    if (tab.dataset.tab === "agents") loadAgents();
  });
}

/* ---------- overview ---------- */

async function refreshState() {
  let s;
  try {
    s = await api("/v1/paper/state");
  } catch (err) {
    if (err.status === 401) showLogin();
    return;
  }
  $("#s-capital").textContent = money(s.capital);
  const r = $("#s-realised");
  r.textContent = money(s.realised_today);
  r.className = "value " + (s.realised_today >= 0 ? "pos" : "neg");
  $("#s-positions").textContent = s.positions.length;
  $("#s-audit").textContent = s.audit_intact ? "सुरक्षित ✓" : "छेड़छाड़!";
  const mode = $("#mode-badge");
  mode.textContent = s.practice_mode ? "PRACTICE · हाथ से डाले भाव" : "PAPER मोड";
  const badge = $("#kill-badge");
  badge.textContent = s.killed ? "KILLED — ट्रेड बंद" : "सक्रिय";
  badge.className = "badge " + (s.killed ? "badge-killed" : "badge-ok");

  const pb = $("#positions-body");
  pb.replaceChildren();
  if (!s.positions.length) pb.append(el("tr", {}, el("td", { colspan: "7", class: "muted" }, "कोई पोज़िशन नहीं")));
  for (const p of s.positions) {
    pb.append(el("tr", {},
      el("td", {}, p.id), el("td", {}, p.instrument),
      el("td", {}, p.side === "buy" ? "खरीद" : "बिक्री"),
      el("td", {}, inr.format(p.units)), el("td", {}, inr.format(p.average)), el("td", {}, inr.format(p.stop)),
      el("td", {}, el("button", { class: "btn btn-ghost", onclick: () => closePosition(p.id) }, "बंद करें")),
    ));
  }
  const ob = $("#orders-body");
  ob.replaceChildren();
  if (!s.orders.length) ob.append(el("tr", {}, el("td", { colspan: "5", class: "muted" }, "कोई order नहीं")));
  for (const o of s.orders) {
    ob.append(el("tr", {},
      el("td", {}, o.id), el("td", {}, o.instrument), el("td", {}, o.state),
      el("td", {}, inr.format(o.units)), el("td", {}, inr.format(o.filled)),
    ));
  }
}

async function closePosition(id) {
  if (!confirm(`पोज़िशन ${id} बंद करें?`)) return;
  try {
    await api(`/v1/paper/positions/${encodeURIComponent(id)}/close`, { method: "POST", body: { reason: "manual" } });
  } catch (err) {
    alert(err.message);
  }
  refreshState();
}

$("#kill-btn").addEventListener("click", async () => {
  const reason = $("#kill-reason").value.trim() || "dashboard kill switch";
  if (!confirm("सभी नए ट्रेड रोकें और काम कर रहे entry orders रद्द करें?")) return;
  try { await api("/v1/paper/kill", { method: "POST", body: { reason } }); } catch (err) { alert(err.message); }
  refreshState();
});

$("#resume-btn").addEventListener("click", async () => {
  try { await api("/v1/paper/resume", { method: "POST" }); } catch (err) { alert(err.message); }
  refreshState();
});

/* ---------- new trade ---------- */

let sequence = Date.now() % 1_000_000;

$("#quote-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = new FormData(e.target);
  const now = new Date().toISOString();
  const quote = {
    metadata: {
      instrument_id: f.get("instrument").trim(),
      venue: f.get("venue"),
      source_id: "dashboard-manual",
      sequence_id: ++sequence,
      event_time: now,
      received_at: now,
      provenance: "synthetic",
      entitled: false,
    },
    bid_price: Number(f.get("bid")),
    bid_quantity: Number(f.get("qty")),
    ask_price: Number(f.get("ask")),
    ask_quantity: Number(f.get("qty")),
  };
  try {
    await api("/v1/paper/quotes", { method: "POST", body: { quote } });
    say($("#quote-msg"), "भाव स्वीकार हुआ ✓", true);
  } catch (err) {
    say($("#quote-msg"), "अस्वीकार: " + err.message, false);
  }
});

let pending = null;

$("#proposal-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = new FormData(e.target);
  const body = {
    proposal_id: "p-" + Date.now().toString(36),
    instrument: f.get("instrument").trim(),
    side: f.get("side"),
    entry_price: Number(f.get("entry")),
    stop_price: Number(f.get("stop")),
    lot_size: Number(f.get("lot")),
    strategy: f.get("strategy"),
    strategy_version: "v1",
  };
  try {
    pending = await api("/v1/paper/proposals", { method: "POST", body });
    say($("#proposal-msg"), "प्रस्ताव तैयार — नीचे हाँ/ना चुनें", true);
    renderApproval(pending);
  } catch (err) {
    pending = null;
    $("#approval-card").hidden = true;
    say($("#proposal-msg"), "रिस्क engine ने मना किया: " + err.message, false);
  }
});

function renderApproval(out) {
  const p = out.proposal;
  const rows = [
    ["Instrument", p.instrument],
    ["दिशा", p.side === "buy" ? "खरीद (BUY)" : "बिक्री (SELL)"],
    ["Entry / Stop", `${inr.format(p.entry_price)} / ${inr.format(p.stop_price)}`],
    ["Lots × Lot size", `${p.lots} × ${inr.format(p.lot_size)} = ${inr.format(out.units)} units`],
    ["अनुमानित नुक़सान (stop पर, लागत सहित)", money(p.estimated_loss)],
    ["अधिकतम मंज़ूर नुक़सान", money(out.max_planned_loss)],
    ["Strategy", `${p.strategy} (${p.strategy_version})`],
    ["समाप्ति", new Date(p.expires_at).toLocaleTimeString("hi-IN")],
  ];
  const dl = $("#approval-details");
  dl.replaceChildren();
  for (const [k, v] of rows) dl.append(el("dt", {}, k), el("dd", {}, v));
  $("#approval-msg").textContent = "";
  $("#approval-card").hidden = false;
}

async function decide(decision) {
  if (!pending) return;
  const id = pending.proposal.proposal_id;
  try {
    const res = await api(`/v1/paper/proposals/${encodeURIComponent(id)}/decision`, {
      method: "POST",
      body: { proposal_hash: pending.proposal_hash, decision },
    });
    say($("#approval-msg"), decision === "yes" ? `Order बना: ${res.state || "ok"}` : "प्रस्ताव रद्द किया", true);
    pending = null;
    refreshState();
  } catch (err) {
    say($("#approval-msg"), err.message, false);
  }
}

$("#approve-yes").addEventListener("click", () => decide("yes"));
$("#approve-no").addEventListener("click", () => decide("no"));

/* ---------- options ---------- */

function normCdf(x) {
  // Abramowitz-Stegun approximation of the standard normal CDF.
  const t = 1 / (1 + 0.2316419 * Math.abs(x));
  const d = 0.3989423 * Math.exp((-x * x) / 2);
  const p = d * t * (0.3193815 + t * (-0.3565638 + t * (1.781478 + t * (-1.821256 + t * 1.330274))));
  return x > 0 ? 1 - p : p;
}

function bsPrice(kind, spot, strike, years = 7 / 365, vol = 0.14, rate = 0.065) {
  const d1 = (Math.log(spot / strike) + (rate + (vol * vol) / 2) * years) / (vol * Math.sqrt(years));
  const d2 = d1 - vol * Math.sqrt(years);
  const call = spot * normCdf(d1) - strike * Math.exp(-rate * years) * normCdf(d2);
  const price = kind === "call" ? call : call - spot + strike * Math.exp(-rate * years);
  return Math.max(0.05, Math.round(price * 20) / 20);
}

const TEMPLATES = {
  // [kind, side, strike offset in gaps]
  short_straddle: [["call", "sell", 0], ["put", "sell", 0]],
  short_strangle: [["call", "sell", 2], ["put", "sell", -2]],
  iron_condor: [["call", "sell", 2], ["call", "buy", 4], ["put", "sell", -2], ["put", "buy", -4]],
  iron_butterfly: [["call", "sell", 0], ["put", "sell", 0], ["call", "buy", 3], ["put", "buy", -3]],
  bull_put: [["put", "sell", -1], ["put", "buy", -3]],
  bear_call: [["call", "sell", 1], ["call", "buy", 3]],
  protective_put: [["future", "buy", 0], ["put", "buy", -1]],
  covered_call: [["future", "buy", 0], ["call", "sell", 2]],
  collar: [["future", "buy", 0], ["put", "buy", -2], ["call", "sell", 2]],
  hedged_straddle: [["call", "sell", 0], ["put", "sell", 0], ["call", "buy", 5], ["put", "buy", -5]],
  bull_call: [["call", "buy", 0], ["call", "sell", 2]],
  bear_put: [["put", "buy", 0], ["put", "sell", -2]],
  long_straddle: [["call", "buy", 0], ["put", "buy", 0]],
};

function legRow(leg) {
  const kind = el("select", {}, ...["call", "put", "future"].map((k) => el("option", { value: k }, k)));
  kind.value = leg.kind;
  const side = el("select", {}, el("option", { value: "buy" }, "buy"), el("option", { value: "sell" }, "sell"));
  side.value = leg.side;
  const num = (v, step) => { const i = el("input", { type: "number", step, min: "0" }); i.value = v; return i; };
  const tr = el("tr", {},
    el("td", {}, kind), el("td", {}, side),
    el("td", {}, num(leg.strike, "50")), el("td", {}, num(leg.price, "0.05")), el("td", {}, num(leg.units, "1")),
    el("td", {}, el("button", { class: "btn btn-ghost", onclick: () => tr.remove() }, "✕")),
  );
  return tr;
}

function readLegs() {
  return $$("#legs-body tr").map((tr) => {
    const [kind, side, strike, price, units] = $$("select, input", tr).map((i) => i.value);
    return { kind, side, strike: Number(strike), price: Number(price), units: Number(units) };
  });
}

function loadTemplate() {
  const spot = Number($("#opt-spot").value);
  const gap = Number($("#opt-gap").value);
  const units = Number($("#opt-units").value);
  const atm = Math.round(spot / gap) * gap;
  const body = $("#legs-body");
  body.replaceChildren();
  for (const [kind, side, off] of TEMPLATES[$("#opt-template").value]) {
    const strike = kind === "future" ? 0 : atm + off * gap;
    const price = kind === "future" ? spot : bsPrice(kind, spot, strike);
    body.append(legRow({ kind, side, strike, price, units }));
  }
}

$("#opt-load").addEventListener("click", loadTemplate);
$("#leg-add").addEventListener("click", () =>
  $("#legs-body").append(legRow({ kind: "call", side: "buy", strike: Number($("#opt-spot").value), price: 100, units: Number($("#opt-units").value) })));

function legPnl(leg, s) {
  const sign = leg.side === "buy" ? 1 : -1;
  let value;
  if (leg.kind === "future") value = s - leg.price;
  else value = (leg.kind === "call" ? Math.max(0, s - leg.strike) : Math.max(0, leg.strike - s)) - leg.price;
  return sign * value * leg.units;
}

function drawPayoff(legs, costs) {
  const svg = $("#payoff-chart");
  svg.replaceChildren();
  const spot = Number($("#opt-spot").value);
  const lo = spot * 0.9, hi = spot * 1.1, n = 200;
  const pts = [];
  for (let i = 0; i <= n; i++) {
    const s = lo + ((hi - lo) * i) / n;
    pts.push([s, legs.reduce((a, l) => a + legPnl(l, s), 0) - costs]);
  }
  const ys = pts.map((p) => p[1]);
  const ymin = Math.min(...ys, 0), ymax = Math.max(...ys, 0);
  const W = 640, H = 260, pad = 30;
  const x = (s) => pad + ((s - lo) / (hi - lo)) * (W - 2 * pad);
  const y = (v) => H - pad - ((v - ymin) / (ymax - ymin || 1)) * (H - 2 * pad);
  const ns = "http://www.w3.org/2000/svg";
  const mk = (tag, attrs) => { const e = document.createElementNS(ns, tag); for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v); return e; };
  svg.append(mk("line", { x1: pad, x2: W - pad, y1: y(0), y2: y(0), stroke: "#8b98a5", "stroke-dasharray": "4 4" }));
  svg.append(mk("line", { x1: x(spot), x2: x(spot), y1: pad, y2: H - pad, stroke: "#3b82f6", "stroke-dasharray": "2 4" }));
  const d = pts.map((p, i) => `${i ? "L" : "M"}${x(p[0]).toFixed(1)},${y(p[1]).toFixed(1)}`).join("");
  svg.append(mk("path", { d, fill: "none", stroke: "#4ade80", "stroke-width": "2" }));
  const label = (txt, lx, ly) => { const t = mk("text", { x: lx, y: ly, fill: "#8b98a5", "font-size": "11" }); t.textContent = txt; svg.append(t); };
  label(inr.format(Math.round(lo)), pad, H - 8);
  label(inr.format(Math.round(hi)), W - pad - 40, H - 8);
  label("Spot " + inr.format(spot), x(spot) + 4, pad + 10);
  label(money(Math.round(ymax)), 2, pad);
  label(money(Math.round(ymin)), 2, H - pad);
}

$("#payoff-btn").addEventListener("click", async () => {
  const legs = readLegs();
  const costs = Number($("#opt-costs").value) || 0;
  const out = $("#payoff-summary");
  out.replaceChildren();
  if (!legs.length) return;
  try {
    const p = await api("/v1/options/payoff", { method: "POST", body: { legs, costs } });
    const kv = (k, v, cls = "") => el("div", { class: "kv" }, el("div", { class: "k" }, k), el("div", { class: "v " + cls }, v));
    out.append(
      kv("अधिकतम मुनाफ़ा", money(p.max_profit), "pos"),
      kv("अधिकतम नुक़सान", money(p.max_loss), "neg"),
      kv("Breakeven", p.breakevens.length ? p.breakevens.map((b) => inr.format(b)).join(", ") : "—"),
    );
    if (p.max_loss === null) out.append(kv("चेतावनी", "असीमित जोखिम — hedge जोड़ें", "neg"));
    drawPayoff(legs, costs);
  } catch (err) {
    out.append(el("p", { class: "error" }, err.message));
  }
});

$("#greeks-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = new FormData(e.target);
  const body = {
    kind: f.get("kind"),
    spot: Number(f.get("spot")),
    strike: Number(f.get("strike")),
    years: Number(f.get("days")) / 365,
    rate: Number(f.get("rate")) / 100,
    vol: Number(f.get("vol")) / 100,
  };
  const out = $("#greeks-out");
  out.replaceChildren();
  try {
    const g = await api("/v1/options/greeks", { method: "POST", body });
    for (const [k, v] of Object.entries(g)) {
      out.append(el("div", { class: "kv" }, el("div", { class: "k" }, k), el("div", { class: "v" }, Number(v).toFixed(4))));
    }
  } catch (err) {
    out.append(el("p", { class: "error" }, err.message));
  }
});

/* ---------- view-based ideas, basket check, what-if, chain ---------- */

const pct = (v) => (v === null || v === undefined ? "—" : (v * 100).toFixed(1) + "%");
const kvBox = (k, v, cls = "") =>
  el("div", { class: "kv" }, el("div", { class: "k" }, k), el("div", { class: "v " + cls }, String(v)));

function fillBuilder(legs, spot) {
  $("#opt-spot").value = spot;
  const body = $("#legs-body");
  body.replaceChildren(...legs.map((leg) => legRow(leg)));
  drawPayoff(readLegs(), Number($("#opt-costs").value));
}

$("#suggest-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = new FormData(e.target);
  const out = $("#suggest-out");
  out.replaceChildren();
  const spot = Number(f.get("spot"));
  try {
    const state = await api("/v1/paper/state");
    const r = await api("/v1/options/suggest", {
      method: "POST",
      body: {
        view: f.get("view"), spot, strike_step: Number(f.get("step")),
        days_to_expiry: Number(f.get("days")), iv: Number(f.get("iv")) / 100,
        lot_size: Number(f.get("lot")), lots: Number(f.get("lots")), capital: state.capital,
      },
    });
    const rows = r.ideas.map((i) => el("tr", {},
      el("td", {}, i.name),
      el("td", {}, i.legs.map((l) => `${l.side === "buy" ? "B" : "S"} ${l.strike} ${l.kind === "call" ? "CE" : "PE"} @${l.price}`).join(", ")),
      el("td", { class: "pos" }, money(i.max_profit)),
      el("td", { class: "neg" }, money(i.max_loss)),
      el("td", {}, i.breakevens.map((b) => inr.format(b)).join(" / ")),
      el("td", {}, pct(i.probability_of_profit)),
      el("td", {}, i.fits_risk_rule ? "✓" : "✕ ज़्यादा जोखिम"),
      el("td", {}, el("button", { class: "btn btn-ghost", onclick: () => fillBuilder(i.legs, spot) }, "Builder में भरें")),
    ));
    out.append(el("table", {},
      el("thead", {}, el("tr", {}, ...["Strategy", "Legs", "अधिकतम मुनाफ़ा", "अधिकतम नुक़सान", "Breakeven", "मुनाफ़े की संभावना", "0.5% नियम", ""].map((h) => el("th", {}, h)))),
      el("tbody", {}, ...rows)));
  } catch (err) {
    out.append(el("p", { class: "error" }, err.message));
  }
});

$("#basket-btn").addEventListener("click", async () => {
  const out = $("#basket-out");
  out.replaceChildren();
  try {
    const state = await api("/v1/paper/state");
    const r = await api("/v1/options/basket", { method: "POST", body: { legs: readLegs(), capital: state.capital } });
    out.append(el("div", { class: "grid three" },
      kvBox("फ़ैसला", r.allowed ? "मंज़ूर ✓" : "मना ✕", r.allowed ? "pos" : "neg"),
      kvBox("Net premium", money(r.net_premium)), kvBox("अनुमानित लागत", money(r.estimated_costs)),
      kvBox("अधिकतम मुनाफ़ा", money(r.max_profit)), kvBox("अधिकतम नुक़सान", money(r.max_loss)),
      kvBox("सीमा (0.5%)", money(r.risk_limit))));
    out.append(el("p", { class: r.allowed ? "muted" : "warn" }, r.reason));
    out.append(el("p", { class: "muted" }, "Margin broker बताएगा (SPAN + exposure); यहाँ अनुमान नहीं लगाया जाता।"));
  } catch (err) {
    out.append(el("p", { class: "error" }, err.message));
  }
});

$("#whatif-btn").addEventListener("click", async () => {
  const out = $("#whatif-out");
  out.replaceChildren();
  try {
    const r = await api("/v1/options/what-if", {
      method: "POST",
      body: {
        legs: readLegs(), spot: Number($("#opt-spot").value),
        days_to_expiry: Number($("#wi-expiry").value), days_forward: Number($("#wi-days").value),
        iv: Number($("#wi-iv").value) / 100, iv_change: Number($("#wi-ivchg").value) / 100, points: 9,
      },
    });
    out.append(el("div", { class: "grid three" },
      kvBox("उस दिन P&L (spot वही)", money(r.pnl_now), r.pnl_now >= 0 ? "pos" : "neg"),
      ...Object.entries(r.greeks).map(([k, v]) => kvBox(k, Number(v).toFixed(2)))));
    out.append(el("table", {},
      el("thead", {}, el("tr", {}, el("th", {}, "Spot"), el("th", {}, "उस दिन P&L"), el("th", {}, "Expiry पर P&L"))),
      el("tbody", {}, ...r.curve.map((c) => el("tr", {},
        el("td", {}, inr.format(c.spot)),
        el("td", { class: c.pnl_on_date >= 0 ? "pos" : "neg" }, money(c.pnl_on_date)),
        el("td", { class: c.pnl_at_expiry >= 0 ? "pos" : "neg" }, money(c.pnl_at_expiry)))))));
  } catch (err) {
    out.append(el("p", { class: "error" }, err.message));
  }
});

const BUILDUP = {
  long_buildup: "Long buildup", short_buildup: "Short buildup", short_covering: "Short covering",
  long_unwinding: "Long unwinding", oi_added: "OI बढ़ा", oi_cut: "OI घटा", no_change: "—",
};

$("#chain-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = new FormData(e.target);
  const out = $("#chain-out");
  out.replaceChildren();
  const names = ["strike", "call_oi", "put_oi", "call_oi_change", "put_oi_change", "call_ltp_change", "put_ltp_change"];
  const rows = String(f.get("rows")).split("\n").map((line) => line.trim()).filter(Boolean).map((line) => {
    const cells = line.split(/[,\t]/).map((c) => c.trim().replace(/[^0-9.\-]/g, ""));
    const row = {};
    names.forEach((n, i) => { if (cells[i]) row[n] = Number(cells[i]); });
    return row;
  });
  try {
    const r = await api("/v1/options/chain", { method: "POST", body: { spot: Number(f.get("spot")), rows } });
    out.append(el("div", { class: "grid three" },
      kvBox("PCR (OI)", r.pcr_oi ?? "—"), kvBox("PCR (volume)", r.pcr_volume ?? "—"),
      kvBox("Max pain", r.max_pain), kvBox("Support (सबसे ज़्यादा Put OI)", r.support ?? "—"),
      kvBox("Resistance (सबसे ज़्यादा Call OI)", r.resistance ?? "—"), kvBox("ATM strike", r.atm_strike)));
    out.append(el("table", {},
      el("thead", {}, el("tr", {}, el("th", {}, "Strike"), el("th", {}, "Call"), el("th", {}, "Put"))),
      el("tbody", {}, ...r.buildup.map((b) => el("tr", {},
        el("td", {}, inr.format(b.strike)), el("td", {}, BUILDUP[b.call]), el("td", {}, BUILDUP[b.put]))))));
    out.append(el("p", { class: "muted" }, "ये आँकड़े बाज़ार की positioning बताते हैं, भविष्यवाणी नहीं।"));
  } catch (err) {
    out.append(el("p", { class: "error" }, err.message));
  }
});

/* ---------- risk ---------- */

$("#risk-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = new FormData(e.target);
  const entry = Number(f.get("entry")), stop = Number(f.get("stop"));
  const body = {
    capital: Number(f.get("capital")),
    risk_fraction: Number(f.get("risk")) / 100,
    entry_price: entry,
    stop_price: stop,
    side: stop < entry ? "buy" : "sell",
    quantity_multiplier: Number(f.get("lot")),
    estimated_round_trip_cost: Number(f.get("cost")),
  };
  const out = $("#risk-out");
  out.replaceChildren();
  try {
    const r = await api("/v1/risk", { method: "POST", body });
    const grid = el("div", { class: "grid three" });
    const kv = (k, v, cls = "") => el("div", { class: "kv" }, el("div", { class: "k" }, k), el("div", { class: "v " + cls }, v));
    grid.append(
      kv("फ़ैसला", r.allowed ? "मंज़ूर ✓" : "मना ✕", r.allowed ? "pos" : "neg"),
      kv("Lots", r.quantity), kv("Units", inr.format(r.units)),
      kv("अनुमानित नुक़सान", money(r.estimated_loss)), kv("अधिकतम मंज़ूर", money(r.max_planned_loss)),
    );
    out.append(grid);
    for (const reason of r.reasons) out.append(el("p", { class: "warn" }, "• " + reason));
  } catch (err) {
    out.append(el("p", { class: "error" }, err.message));
  }
});

/* ---------- agents ---------- */

async function loadAgents() {
  const out = $("#agents-out");
  try {
    const r = await api("/v1/agents/registry");
    out.replaceChildren();
    const rows = Object.entries(r.departments || {}).map(([d, n]) => el("tr", {}, el("td", {}, d), el("td", {}, n)));
    out.append(
      el("p", {}, `कुल roles: ${r.logical_roles} · runtime पर चालू roles: ${r.catalogue_enabled_roles} · अभी चल रहे विशेषज्ञ: ${(r.working_specialists || []).length}`),
      el("p", { class: "muted" }, "Broker order, live execution और risk override की अनुमति किसी भी एजेंट को नहीं है।"),
      el("table", {}, el("thead", {}, el("tr", {}, el("th", {}, "विभाग"), el("th", {}, "Roles"))), el("tbody", {}, ...rows)),
    );
  } catch (err) {
    out.textContent = err.message;
  }
}

/* ---------- live readiness ---------- */

const GATES = {
  broker_identity_verified: "Broker पहचान सत्यापित",
  broker_api_permissions_verified: "Broker API अनुमतियाँ जाँचीं",
  live_paper_environment_isolated: "Live और paper अलग-अलग",
  secret_storage_verified: "Keys सुरक्षित secret storage में",
  fresh_market_data_verified: "ताज़ा, लाइसेंस वाला market data",
  instrument_rules_verified: "Instrument नियम (lot, tick, freeze) जाँचे",
  risk_cost_model_verified: "रिस्क और लागत मॉडल जाँचा",
  approval_binding_verified: "हाँ/ना मंज़ूरी order से बंधी",
  duplicate_order_protection_verified: "दोहरे order से सुरक्षा",
  order_reconciliation_verified: "Order reconciliation जाँचा",
  kill_switch_verified: "Kill switch जाँचा",
  audit_logging_verified: "Audit log जाँचा",
  compliance_review_verified: "SEBI/broker नियम समीक्षा",
  failure_injection_tests_passed: "विफलता परीक्षण पास",
};

const gatesBox = $("#live-gates");
for (const [key, label] of Object.entries(GATES)) {
  gatesBox.append(el("label", {}, el("input", { type: "checkbox", name: key }), label));
}

$("#live-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const gates = {};
  for (const box of $$("#live-gates input")) gates[box.name] = box.checked;
  const out = $("#live-out");
  out.replaceChildren();
  try {
    const r = await api("/v1/live/readiness", {
      method: "POST",
      body: { broker_name: new FormData(e.target).get("broker"), gates },
    });
    out.append(el("p", { class: r.ready ? "pos" : "warn" },
      r.ready ? "सभी शर्तें पूरी। " + r.reason : `${r.missing_gates.length} शर्तें बाकी हैं।`));
    for (const g of r.missing_gates) out.append(el("p", { class: "muted" }, "• " + (GATES[g] || g)));
  } catch (err) {
    out.append(el("p", { class: "error" }, err.message));
  }
});

/* ---------- start ---------- */

api("/v1/session").then(showApp, showLogin);
setInterval(() => { if (!$("#app-view").hidden) refreshState(); }, 10_000);
