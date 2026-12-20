"use strict";
const $ = (q, el = document) => el.querySelector(q);
const page = $("#page"),
  dialog = $("#modal");
const money = (n) =>
  n == null
    ? "—"
    : n.toLocaleString("en-IN", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      });
const percent = (n) => (n == null ? "—" : (n > 0 ? "+" : "") + money(n) + "%");
const esc = (text) =>
  String(text).replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const fmtDate = (d, year = true) =>
  new Date(d.slice(0, 10) + "T00:00:00").toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: year ? "numeric" : undefined,
  });
const icon = (name, size = 18, weight = 1.8) =>
  `<svg width="${size}" height="${size}" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="${weight}" stroke-linecap="round" stroke-linejoin="round">${paths[name]}</svg>`;
const sparkles = (size = 20) =>
  `<svg width="${size}" height="${size}" viewBox="0 0 28 28" fill="currentColor" aria-hidden="true"><path d="M11.4 4.2c.3-1.2 1.8-1.2 2.1 0l1.2 5.2c.4 1.9 1.9 3.5 3.8 4.1l4.1 1.2c1.2.3 1.2 1.8 0 2.1l-4.1 1.1c-2 .6-3.4 2.1-3.9 4.1l-1.1 4.4c-.3 1.1-1.8 1.1-2.1 0l-1.2-4.5c-.5-2-1.9-3.5-3.9-4l-4-1.1c-1.3-.3-1.3-1.8 0-2.1l4-1.2c2-.6 3.4-2.1 3.9-4.1Z"/><path d="m22 0 1.1 3.3c.3.9.8 1.4 1.7 1.7L28 6l-3.2 1.1q-1.3.5-1.7 1.7L22 12l-1.1-3.2q-.4-1.2-1.7-1.7L16 6l3.2-1q1.3-.4 1.7-1.7Z"/></svg>`;
const tabs = {
  dashboard: ["Dashboard", "layout-dashboard"],
  screener: ["Screener", "sliders-horizontal"],
  watchlist: ["Watchlist", "star"],
  portfolio: ["Portfolio", "briefcase-business"],
  news: ["News", "newspaper"],
  models: ["Models", "flask-conical"],
};
const prompts = [
  "Which stocks rank highest in IT?",
  "Compare TCS and Infosys",
  "What are the risks for Reliance?",
];
const emptyFilters = () => ({
  sector: "",
  tone: "",
  score: 0,
  risk: "",
  criteria: {},
  q: "",
  sort: "score",
  dir: -1,
  p: 1,
});
const views = {
  dashboard: emptyFilters(),
  screener: emptyFilters(),
  watchlist: emptyFilters(),
};
let data,
  stocks,
  lookup,
  sectors,
  headlines,
  tab,
  detail,
  noticeTimer,
  chat = [],
  busy = false,
  saved = new Set(),
  newsView = { q: "", tone: "", p: 1 };
try {
  saved = new Set(JSON.parse(localStorage.getItem("bharat-list") || "[]"));
} catch {}
const api = async (url, opts) => {
  const r = await fetch("/api/" + url, opts);
  if (!r.ok) throw Error("Unable to load data");
  return r.json();
};
const cn = (n) => (n > 0 ? "pos" : n < 0 ? "neg" : "");
const move = (n, full = false) =>
  n == null
    ? "—"
    : `<span class="move ${cn(n)}">${n ? icon(n > 0 ? "arrow-up-right" : "arrow-down-right", 16, 2.15) : ""}${full || n <= 0 ? "" : "+"}${money(full ? Math.abs(n) : n)}%</span>`;
const toneName = (n) => ({ 1: "Bullish", 0: "Neutral", "-1": "Bearish" })[n];
const tag = (n) =>
  n == null
    ? '<span class="dim">N/A</span>'
    : `<span class="tag ${n > 0 ? "bull" : n < 0 ? "bear" : "flat"}">${icon(n > 0 ? "trending-up" : n < 0 ? "trending-down" : "arrow-right", 14, 2)}${toneName(n)}</span>`;
const logo = (s) =>
  `<span class="logo">${s.logo ? `<img alt="" src="/static/logos/${encodeURIComponent(s.logo)}">` : esc(s.symbol.slice(0, 2))}</span>`;
const security = (s) =>
  `${logo(s)}<span><strong>${esc(s.symbol)}</strong><small>${esc(s.company)}</small></span>`;
const star = (s) =>
  `<button class="star ${saved.has(s.symbol) ? "saved" : ""}" data-save="${esc(s.symbol)}" title="${saved.has(s.symbol) ? "Remove from" : "Add to"} watchlist" aria-label="${saved.has(s.symbol) ? "Remove" : "Save"} ${esc(s.symbol)} ${saved.has(s.symbol) ? "from" : "to"} watchlist" aria-pressed="${saved.has(s.symbol)}">${icon("star", 19)}</button>`;
const score = (s) =>
  `<div class="score"><span>${s.score.toFixed(1)}</span><div class="bar"><i style="width:${s.score}%"></i></div></div>`;
const info = (txt) =>
  `<button data-action="method" class="info" aria-label="${txt}" title="${txt}">${icon("info", 16)}</button>`;
const status = () =>
  `<div class="status" title="${esc("Market status checked " + (data.feed.checked || "unavailable"))}"><span class="dot ${data.feed.status === "Open" ? "on" : ""}"></span><span>Market ${data.feed.status.toLowerCase()}</span><span class="vline"></span><span class="date">${icon("calendar-days", 15)} ${fmtDate(data.date)} · 15:30 IST</span></div>`;
const heading = (title) =>
  `<div class="heading"><h1>${title}</h1>${status()}</div>`;
const select = (id, value, values, label, attr = "") =>
  `<label class="select"><span>${esc(values[value] ?? value)}</span>${icon("chevron-down", 15)}<select aria-label="${label}" id="${id}" ${attr}>${Object.entries(
    values,
  )
    .map(
      ([k, v]) =>
        `<option value="${esc(k)}" ${String(value) === k ? "selected" : ""}>${esc(v)}</option>`,
    )
    .join("")}</select></label>`;
const find = (s, q) =>
  [s.symbol, s.company, s.name].some((x) =>
    x.toLowerCase().includes(q.trim().toLowerCase()),
  );
const urlFor = (s) => "#stock/" + encodeURIComponent(s.symbol);
$("#search").innerHTML =
  icon("search", 18) + "<span>Search stocks...</span><kbd>/</kbd>";
$("#askNav").innerHTML = sparkles(18) + "Ask AI";

function message(txt) {
  const el = $("#toast");
  el.textContent = txt;
  el.classList.add("show");
  clearTimeout(noticeTimer);
  noticeTimer = setTimeout(() => el.classList.remove("show"), 2300);
}
function mark(s) {
  const remove = saved.has(s.symbol);
  remove ? saved.delete(s.symbol) : saved.add(s.symbol);
  try {
    savePrefs();
  } catch {
    message("Watchlist is available for this session only.");
    return;
  }
  if (tab === "watchlist") updateTable();
  else
    document.querySelectorAll("[data-save]").forEach((b) => {
      if (b.dataset.save === s.symbol) b.outerHTML = star(s);
    });
  message(
    s.symbol + (remove ? " removed from watchlist" : " added to watchlist"),
  );
}
function spark(s, id) {
  const prices = s.history.slice(-63).map((p) => p[1]);
  const low = Math.min(...prices),
    high = Math.max(...prices);
  const points = prices.map((p, i) => [
    (i * 130) / (prices.length - 1),
    53 - (47 * (p - low)) / (high - low || 1),
  ]);
  const path = points
    .map(([x, y], i) => (i ? "L" : "M") + x.toFixed(2) + " " + y.toFixed(2))
    .join("");
  return `<svg class="spark ${cn(s.change)}" viewBox="0 0 130 66" preserveAspectRatio="none" role="img" aria-label="${"63-session"} chart">
 <defs><linearGradient id="sp${id}" x2="0" y2="1"><stop offset="0" stop-color="currentColor" stop-opacity=".21"/><stop offset="1" stop-color="currentColor" stop-opacity="0"/></linearGradient></defs>
 <path fill="url(#sp${id})" d="${path} L130 66H0Z"/><path d="${path}" fill="none" stroke="currentColor" stroke-linejoin="round" stroke-linecap="round" stroke-width="1.9" vector-effect="non-scaling-stroke"/>
 </svg>`;
}
function indices() {
  return (
    '<div class="indices">' +
    data.indices
      .slice(0, 4)
      .map(
        (
          s,
          i,
        ) => `<button class="index" title="63-session close chart" data-index="${i}"><span class="ticker">${s.company}</span><strong>${money(s.price)}</strong>
 <span class="move ${cn(s.change)}">${icon(s.change < 0 ? "arrow-down-right" : "arrow-up-right", 16, 2.3)}${s.change > 0 ? "+" : ""}${money(s.change)} <span>(${money(Math.abs(s.pct))}%)</span></span>${spark(s, i)}</button>`,
      )
      .join("") +
    "</div>"
  );
}
function art() {
  let waves = "";
  for (let i = 0; i < 34; i++) {
    const t = i / 33;
    waves += `<path d="M-5,${92 - t * 6} C55,${120 - 105 * t} 76,${-12 + t * 47} 126,${49 + t * 27} S192,${60 - t * 108} 249,${4 + t * 66}"/>`;
  }
  return `<svg class="art" viewBox="0 0 230 136" preserveAspectRatio="none" aria-hidden="true"><defs><linearGradient id="fade"><stop stop-color="#386ffc" stop-opacity="0"/><stop offset=".5" stop-color="#386ffc" stop-opacity=".28"/><stop offset="1" stop-color="#386ffc" stop-opacity=".56"/></linearGradient></defs><g stroke="url(#fade)" stroke-width=".8" fill="none">${waves}</g></svg>`;
}
const promptList = (qs = prompts) =>
  `<div class="prompts">${qs.map((q) => `<button data-prompt="${esc(q)}">${esc(q)}${icon("arrow-up-right", 16)}</button>`).join("")}</div>`;
const askForm = (inChat = false) =>
  `<form class="askForm"><input name="question" aria-label="Ask Bharat AI" maxlength="500" placeholder="${inChat ? "Ask a research question..." : "Ask about a stock..."}" autocomplete="off" required><button aria-label="Send question" ${inChat && busy ? "disabled" : ""}>${icon("arrow-up", 19, 2.3)}</button></form>`;
function assistant() {
  return `<section class="research panel">${art()}<h2>${sparkles(25)}Ask Bharat AI</h2><p>Explore stocks with answers backed by sources.</p>${askForm()}${promptList()}</section>`;
}
function sentiment() {
  let counts = [1, 0, -1].map((n) => data.sentiment[n] || 0),
    total = counts.reduce((a, b) => a + b);
  const portions = counts.map((n) => (100 * n) / total);
  const pct = portions.map((n) => Math.floor(n));
  const remainder = 100 - pct.reduce((a, b) => a + b);
  portions
    .map((n, i) => i)
    .sort((a, b) => portions[b] - pct[b] - (portions[a] - pct[a]))
    .slice(0, remainder)
    .forEach((i) => pct[i]++);
  const value = Math.round(50 + (50 * (counts[0] - counts[2])) / total),
    colors = ["#14b680", "#f5b73d", "#f16a6d"];
  const state = value >= 60 ? 0 : value <= 40 ? 2 : 1;
  let arc = "";
  for (let i = 0; i < 50; i++) {
    const t = i / 49;
    const color =
      t < 0.28
        ? "#f36a68"
        : t < 0.4
          ? "#ff9860"
          : t < 0.6
            ? "#f7bf49"
            : t < 0.72
              ? "#89ce85"
              : "#19b982";
    arc += `<path transform="rotate(${-90 + t * 180} 140 132)" d="M140 12v22" stroke="${color}" stroke-width="4.4" stroke-linecap="round"/>`;
  }
  return `<section class="panel sentiment">
 <div class="panelhead"><div class="flex"><h2>Market sentiment</h2>${info("How sentiment is measured")}</div></div>
 <div class="sentbody">
 <svg class="gauge" viewBox="0 0 280 159" role="img" aria-label="Sentiment score ${value} out of 100">
 ${arc}<g transform="rotate(${-90 + value * 1.8} 140 132)"><rect x="135.5" y="5" width="9" height="37" rx="4.5" fill="#14223c" stroke="#fff" stroke-width="2"/></g>
 <text x="140" y="104" class="gaugeText" text-anchor="middle">${value}<tspan fill="#7d899f" font-size="16" letter-spacing="-.5" font-weight="500"> / 100</tspan></text>
 <text x="140" y="132" font-weight="650" text-anchor="middle" font-size="17" fill="${state === 0 ? "#079969" : state === 1 ? "#b78816" : "#e7485c"}">${toneName(1 - state)}</text></svg>
 <div class="toneList">${counts.map((n, i) => `<div><span><b class="dot" style="background:${colors[i]}"></b>${toneName(1 - i)}</span><strong>${pct[i]}%</strong></div>`).join("")}</div></div>
 <a href="#news" class="sentFooter">Based on ${total} financial headlines</a></section>`;
}
function filtered() {
  const v = views[tab];
  const list = stocks.filter(
    (s) =>
      (tab !== "watchlist" || saved.has(s.symbol)) &&
      (!v.sector || s.sector === v.sector) &&
      (v.tone === "" || (s.tone != null && s.tone == v.tone)) &&
      s.score >= v.score &&
      (!v.risk || s.vol <= Number(v.risk)) &&
      find(s, v.q) &&
      passes(s, v.criteria),
  );
  return list.sort((a, b) => {
    const x = metric(a, v.sort),
      y = metric(b, v.sort);
    if (x == null || y == null) return Number(x == null) - Number(y == null);
    return (
      v.dir * (v.sort === "symbol" ? a.symbol.localeCompare(b.symbol) : x - y)
    );
  });
}
function pager(p, size, len) {
  const pages = Math.ceil(len / size);
  if (!pages) return "";
  return `<div class="pager between"><span>Showing ${(p - 1) * size + 1}–${Math.min(len, p * size)} of ${len}</span><div class="flex"><button class="iconBtn" data-p="${p - 1}" aria-label="Previous page" ${p === 1 ? "disabled" : ""}>${icon("chevron-left")}</button>${p} / ${pages}<button class="iconBtn" data-p="${p + 1}" aria-label="Next page" ${p >= pages ? "disabled" : ""}>${icon("chevron-right")}</button></div></div>`;
}
function tableBody() {
  const v = views[tab],
    dash = tab === "dashboard",
    list = filtered(),
    size = dash ? 8 : 15;
  if (!list.length) {
    const empty = tab === "watchlist" && !saved.size;
    return `<div class="empty">${icon(empty ? "star" : "search", 32)}<h3>${empty ? "Your watchlist is empty" : "No stocks match these filters"}</h3>${empty ? '<p>Use the star beside a stock to save it here.</p><a href="#screener" class="link">Explore the screener →</a>' : '<button class="link" data-action="reset">Clear filters</button>'}</div>`;
  }
  const sortField = !dash && Object.hasOwn(fields, v.sort);
  const hdr = (name, label) =>
    `<th ${name === v.sort ? `aria-sort="${v.dir > 0 ? "ascending" : "descending"}"` : ""}><button class="${name === v.sort ? "sorted" : ""}" data-sort="${name}">${label}${name === v.sort ? icon(v.dir > 0 ? "arrow-up" : "arrow-down", 14, 2.1) : ""}</button></th>`;
  v.p = Math.min(v.p, Math.ceil(list.length / size));
  return `<div class="tableScroll"><table><thead><tr>${hdr("rank", "Rank")}${hdr("symbol", "Stock")}${hdr("price", "Price")}${hdr("pct", "1D change")}${hdr("score", "AI score")}${sortField ? hdr(v.sort, fields[v.sort]) : hdr("tone", "Sentiment")}<th aria-label="Watchlist"></th></tr></thead>
 <tbody>${list
   .slice((v.p - 1) * size, v.p * size)
   .map(
     (
       s,
     ) => `<tr data-stock="${esc(s.symbol)}" title="${esc(currentStamp(s))}"><td>${s.rank}</td><td><a class="security" href="${urlFor(s)}" title="${esc(s.name)}">${security(s)}</a></td>
 <td data-move="${percent(s.pct)}" style="--trend:var(${s.pct < 0 ? "--red" : "--green"})">₹${money(s.price)}</td><td>${move(s.pct)}</td><td>${score(s)}</td><td>${sortField ? money(metric(s, v.sort)) : tag(s.tone)}</td><td>${star(s)}</td></tr>`,
   )
   .join("")}</tbody></table></div>
 ${dash ? '<a href="#screener" class="link bottomLink" data-all>View all rankings ' + icon("arrow-right", 16) + "</a>" : pager(v.p, size, list.length)}`;
}
function table() {
  const v = views[tab],
    dash = tab === "dashboard",
    active =
      Object.keys(v.criteria).length || v.risk || v.tone !== "" || v.score;
  return `<section class="panel rankPanel">
 <div class="panelhead">${dash ? `<div class="flex"><h2>Stock rankings</h2>${info("About AI scores")}</div>` : `<label class="field">${icon("search", 16)}<input aria-label="Filter stocks" value="${esc(v.q)}" id="tableSearch" placeholder="Filter by name or symbol"></label>`}
 <div class="ctrl">${select("sector", v.sector, { "": "All sectors", ...Object.fromEntries(sectors.map((x) => [x, x])) }, "Filter by sector")}
 <button class="outline ${active ? "active" : ""}" data-action="filters" aria-label="Filters">${icon("sliders-horizontal", 15)}<span>Filters${active ? " •" : ""}</span></button>
 ${dash ? "" : `<button class="iconBtn" title="Export filtered stocks" aria-label="Export CSV" data-action="export">${icon("download", 16)}</button>`}</div></div>
 <div id="results">${tableBody()}</div></section>`;
}
function updateTable() {
  if ($(".rankPanel")) $(".rankPanel").outerHTML = table();
  if ($("#screens")) $("#screens").outerHTML = screenTools();
}
function dashboard() {
  return `<div class="heading marketHeader"><div class="flex"><h1>Market overview</h1><button class="allIndices" data-more="indices">All indices ${icon("chevron-down", 14)}</button></div><div class="flex benchmarkActions">${status()}<a class="outline compareLink" href="#compare/TCS,INFY/63">${icon("chart-line",16)} Compare</a></div></div>${indices()}<div class="dashboard focus"><div id="terminalChart" class="panel"><div class="loading">Loading chart…</div></div><aside id="movers" class="panel">${movers()}</aside></div>
 <div class="dashboard"><div class="side">${table()}${heatmap()}</div><aside class="side">${assistant()}${sentiment()}${breadth()}</aside></div>`;
}
function exportCsv() {
  const list = filtered(),
    keys = [
      "rank",
      "symbol",
      "company",
      "sector",
      "price",
      "pct",
      "score",
      "tone",
      "vol",
      "beta",
      "month",
      "quarter",
      ...Object.keys(fields),
    ];
  const rows = [
    [
      "Rank",
      "Ticker",
      "Company",
      "Sector",
      "Price INR",
      "Change %",
      "AI score",
      "Sentiment",
      "Volatility %",
      "Beta",
      "21D %",
      "63D %",
      ...Object.values(fields),
    ],
    ...list.map((s) =>
      keys.map((k) =>
        k === "tone" ? (toneName(s.tone) ?? "") : (metric(s, k) ?? ""),
      ),
    ),
  ];
  const csv = rows
    .map((r) =>
      r.map((v) => '"' + String(v).replaceAll('"', '""') + '"').join(","),
    )
    .join("\r\n");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
  a.download = "Bharat-Value-" + data.date + ".csv";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
function newsCard(n) {
  return `<article class="newsitem"><div class="newsMeta">${tag(n.tone)}<span>${esc(n.source)} · ${fmtDate(n.date)}</span><span class="event">${esc(n.event || "News")}${n.impact != null ? " · 5D " + percent(n.impact) : ""}</span></div>
 <a href="${esc(n.url)}" target="_blank" rel="noopener noreferrer">${esc(n.title)} ${icon("arrow-up-right", 16)}</a>
 ${n.symbols ? `<div class="newsStocks">${n.symbols.map((sym) => `<a href="${urlFor(lookup[sym])}">${esc(sym)}</a>`).join("")}</div>` : ""}</article>`;
}
function newsResults() {
  const { q, tone, p } = newsView;
  const list = headlines.filter(
    (n) =>
      (tone === "" || (n.tone != null && n.tone == tone)) &&
      (!q ||
        [
          n.title,
          n.source,
          n.event,
          ...n.symbols.map((sym) => lookup[sym].name + " " + sym),
        ]
          .join(" ")
          .toLowerCase()
          .includes(q.toLowerCase())),
  );
  return list.length
    ? list
        .slice((p - 1) * 12, p * 12)
        .map(newsCard)
        .join("") + pager(p, 12, list.length)
    : '<div class="empty">No headlines found.<button data-action="reset" class="link">Clear filters</button></div>';
}
function newsPage() {
  return (
    heading("Market news") +
    `<div class="dashboard"><section class="panel newsPanel"><div class="panelhead"><label class="field">${icon("search", 17)}<input autocomplete="off" id="newsSearch" placeholder="Search company, event or news" value="${esc(newsView.q)}" aria-label="Search news"></label>${select("newsTone", newsView.tone, { "": "All sentiment", 1: "Bullish", 0: "Neutral", "-1": "Bearish" }, "News sentiment")}</div><div id="results">${newsResults()}</div></section><aside class="side">${sentiment()}${assistant()}</aside></div>`
  );
}
function lineChart(s, period) {
  const points =
    period === "1D"
      ? s.intra
      : s.history.slice(
          -{ "1W": 5, "1M": 22, "3M": 64, "6M": 127, "1Y": 253 }[period],
        );
  const prices = points.map((x) => x[1]);
  const high = Math.max(...prices),
    low = Math.min(...prices),
    range = high - low || 1;
  const ret = period === "1D" ? s.pct : (prices.at(-1) / prices[0] - 1) * 100;
  const pos = (i) => [
    (i * 640) / (points.length - 1),
    216 - ((prices[i] - low) / range) * 200,
  ];
  const coords = points.map((_, i) => pos(i).join(",")).join(" ");
  const date = (i) =>
    period === "1D" ? points[i][0] : fmtDate(points[i][0], false);
  return `<div class="between chartControls"><strong class="${cn(ret)}">${percent(ret)} <small>${period}</small></strong>
 <div class="periods">${(s.intra?.length ? ["1D"] : [])
   .concat(["1W", "1M", "3M", "6M", "1Y"])
   .map(
     (p) =>
       `<button class="${period === p ? "active" : ""}" data-period="${p}">${p}</button>`,
   )
   .join("")}</div></div>
 <div class="plot" data-total="${points.length}"><svg class="${cn(ret)}" viewBox="0 0 640 245" width="100%" height="100%" preserveAspectRatio="none">
 <defs><linearGradient id="area" x2="0" y2="1"><stop stop-color="currentColor" stop-opacity=".17"/><stop offset="1" stop-color="currentColor" stop-opacity="0"/></linearGradient></defs>
 ${[16, 66, 116, 166, 216].map((y) => `<path stroke="#dde4ed" stroke-dasharray="4 5" d="M0 ${y}h640"/>`).join("")}
 <polygon points="0,238 ${coords} 640,238" fill="url(#area)"/><polyline points="${coords}" fill="none" stroke="currentColor" stroke-width="2.4" vector-effect="non-scaling-stroke" stroke-linejoin="round"/></svg>
 ${[0, 1, 2, 3, 4].map((i) => `<span class="yMark" style="top:${((16 + i * 50) * 100) / 245}%">${money(high - (i * range) / 4)}</span>`).join("")}
 <div class="cross"></div><div class="plotTip"></div></div>
 <div class="xMarks">${[0, 0.25, 0.5, 0.75, 1].map((a) => `<span>${date(Math.round((points.length - 1) * a))}</span>`).join("")}</div>`;
}
function chartData(s, period) {
  return `<div class="chart" data-period-current="${period}">${lineChart(s, period)}</div>`;
}
function metrics(obj) {
  return Object.entries(obj)
    .map(
      ([k, v]) =>
        `<div class="dataLine"><span>${k}</span><strong>${v}</strong></div>`,
    )
    .join("");
}
const figure = (n, u = "") => (n == null ? "—" : money(n) + u);
function stockView(s) {
  return companyPage(s);
}
function modal(content, kind = "") {
  dialog.className = kind;
  dialog.innerHTML = content;
  if (!dialog.open) dialog.showModal();
}
const modalHead = (title) =>
  `<div class="panelhead"><h2>${title}</h2><button class="close" aria-label="Close" data-action="close">${icon("x", 20)}</button></div>`;
function searchModal() {
  modal(
    `<div class="searchRow">${icon("search", 21)}<input id="stockSearch" placeholder="Search by stock name or NSE symbol" aria-label="Search stocks by name or ticker" autofocus autocomplete="off"><button data-action="close" aria-label="Close">${icon("x")}</button></div><div id="matches"></div>`,
    "finder",
  );
  searchRows("");
}
function searchRows(q) {
  const query = q.trim().toUpperCase();
  const priority = (s) => s.symbol === query ? 2 : Number(s.symbol.startsWith(query));
  const matches = stocks
    .filter((s) => find(s, q) && (!dialog.classList.contains("comparePick") || !compareCodes.includes(s.symbol)))
    .sort((a, b) => priority(b) - priority(a));
  $("#matches").innerHTML =
    `<div class="dim">${q ? matches.length + " matches" : "Top ranked stocks"}</div>` +
    (matches
      .slice(0, 12)
      .map(
        (s) =>
          `<a class="searchResult" href="${urlFor(s)}"><div class="security">${security(s)}</div><span>₹${money(s.price)}</span>${move(s.pct)}</a>`,
      )
      .join("") ||
      '<div class="empty">No matching stocks in the Nifty 100 sample.</div>');
}
function filters() {
  advancedFilters();
}
function method() {
  methodology();
}
function chatBody() {
  const qs =
    tab === "stock" && detail
      ? [
          "How is " + detail.symbol + " valued?",
          "What are the risks for " + detail.symbol + "?",
          "Latest news on " + detail.symbol,
        ]
      : prompts;
  return chat.length
    ? chat
        .map(
          (turn) =>
            `<div class="question">${esc(turn.q)}</div><div class="answer">${turn.a ? `<div class="researchLabel">${esc(turn.a.engine)} · ${fmtDate(turn.a.date)}</div>` + turn.a.sections.map((sec) => `<p class="${sec.summary ? "highlight" : ""}">${esc(sec.text)} ${sec.cites.map((i) => ref(turn.a, i, true)).join(" ")}</p>`).join("") + `<div class="refs">${turn.a.sources.map((_, i) => ref(turn.a, i + 1)).join("")}</div>` : turn.error ? "Unable to load the answer. Please try again." : "Reviewing the sources…"}</div>`,
        )
        .join("")
    : `<div class="intro">${sparkles(38)}<h2>What would you like to research?</h2><p>Explore valuations, risk, rankings and financial news across 500 Indian stocks.</p>${promptList(qs)}</div>`;
}
function ref(ans, i, short = false) {
  const s = ans.sources[i - 1];
  return `<a href="${esc(s.url)}" ${s.url.startsWith("/") ? "" : 'target="_blank" rel="noopener noreferrer"'} title="${esc(s.name)}">${short ? "[" + i + "]" : i + ". " + esc(s.name) + (s.date ? " · " + (s.dateType || "as of") + " " + fmtDate(s.date) : " · publication date unavailable") + icon("arrow-up-right", 13)}</a>`;
}
function chatModal() {
  modal(
    `<div class="chatHead panelhead"><h2>${sparkles(22)}Ask Bharat AI</h2><div class="ctrl">${chat.length && !busy ? '<button data-action="clear-chat" class="info" title="New chat" aria-label="New chat">' + icon("plus", 21) + "</button>" : ""}<button class="close" aria-label="Close" data-action="close">${icon("x", 20)}</button></div></div><div class="messages" aria-live="polite">${chatBody()}</div><div class="composer">${askForm(true)}<small>${esc(data.engine)} · ${fmtDate(data.date)} · Verify answers with linked sources.</small></div>`,
    "chat",
  );
  const box = $(".messages");
  box.scrollTop = box.scrollHeight;
  $(".askForm input", dialog).focus();
}
async function ask(q) {
  q = q.trim();
  if (!q || busy) return;
  const turn = { q };
  chat.push(turn);
  busy = true;
  chatModal();
  try {
    const prev = chat.at(-2)?.a?.symbols;
    const symbol =
      prev?.length === 1
        ? prev[0]
        : tab === "stock"
          ? detail?.symbol
          : undefined;
    turn.a = await api("ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        question: q,
        symbol,
        history: chat.slice(-5, -1).map((t) => t.q),
      }),
    });
  } catch {
    turn.error = true;
  } finally {
    busy = false;
    if (dialog.open && dialog.classList.contains("chat")) {
      chatModal();
      const msgs = $(".messages");
      msgs.scrollTop =
        msgs.scrollHeight - $(".answer:last-child", msgs).offsetHeight - 90;
    }
  }
}
let lastTab = "dashboard",
  chartIndex,
  requestId = 0;
async function route() {
  const seq = ++requestId;
  clearCharts();
  const [next, key, windowSize] = location.hash.slice(1).split("/");
  let symbol;
  try {
    symbol = decodeURIComponent(key);
  } catch {}
  if (dialog.open) dialog.close();
  if (next === "method") {
    if (!tab || (!detail && tab === "stock")) {
      tab = "dashboard";
      page.innerHTML = dashboard();
    }
    method();
    history.replaceState(
      null,
      "",
      "#" +
        tab +
        (tab === "stock" ? "/" + encodeURIComponent(detail.symbol) : tab === "compare" ? comparisonLink(compareCodes, compareSize).slice(8) : ""),
    );
  } else {
    if (tabs[tab]) lastTab = tab;
    tab =
      next === "stock" && Object.hasOwn(lookup, symbol)
        ? "stock"
        : next === "compare" ? "compare" : Object.hasOwn(tabs, next)
          ? next
          : "dashboard";
    window.scrollTo(0, 0);
    if (tab === "dashboard") {
      page.innerHTML = dashboard();
      loadChart("RELIANCE", seq);
    } else if (tab === "compare") {
      await renderComparison(seq, symbol, Number(windowSize));
      if (seq !== requestId) return;
    } else if (tab === "models") {
      await renderModels(seq);
    } else if (tab === "portfolio") {
      await renderPortfolio(seq);
    } else if (tab === "news") {
      page.innerHTML = '<div class="loading">Loading news…</div>';
      headlines ??= await api("news");
      if (seq !== requestId) return;
      page.innerHTML = newsPage();
    } else if (tab === "stock") {
      page.innerHTML = '<div class="loading">Loading company research…</div>';
      const item = await api("stocks/" + key);
      if (seq !== requestId) return;
      detail = item;
      page.innerHTML = stockView(item);
      mountChart(item);
    } else
      page.innerHTML =
        heading(tab === "screener" ? "Stock screener" : "Watchlist") +
        (tab === "screener" ? screenTools() : "") +
        table();
  }
  if (!$("#notices"))
    page.insertAdjacentHTML(
      "afterbegin",
      '<div id="notices">' + quoteNotice() + "</div>",
    );
  $("nav").innerHTML = Object.entries(tabs)
    .map(
      ([id, [title, ic]]) =>
        `<a href="#${id}" class="${id === (tab === "stock" ? lastTab : tab) ? "active" : ""}">${icon(ic, 17, 1.9)}${title}</a>`,
    )
    .join("");
  document.title =
    (tab === "compare" ? "Compare stocks" : tab === "stock" ? detail.company : tabs[tab][0]) + " · Bharat Value AI";
}
function reset() {
  dialog.close();
  if (tab === "news") {
    newsView = { q: "", tone: "", p: 1 };
    page.innerHTML = newsPage();
  } else {
    views[tab] = emptyFilters();
    updateTable();
  }
}
const actions = {
  close: () => dialog.close(),
  method,
  chat: chatModal,
  "clear-chat": () => {
    chat = [];
    chatModal();
  },
  search: searchModal,
  filters,
  reset,
  back: () => (location.hash = lastTab),
  export: exportCsv,
};
document.addEventListener("click", (e) => {
  const el = e.target.closest("button,a,tr[data-stock]");
  if (!el || !data) return;
  const d = el.dataset;
  if (d.action) {
    if (d.action === "chat" && tab === "stock" && el.id !== "askNav" && !busy)
      chat = [];
    actions[d.action]();
    return;
  }
  if (d.save) {
    mark(lookup[d.save]);
    return;
  }
  if (d.stock) {
    location.hash = urlFor(lookup[d.stock]);
    return;
  }
  if ("all" in d) views.screener = { ...views.dashboard, p: 1 };
  if (d.prompt) ask(d.prompt);
  if (d.sort) {
    const v = views[tab];
    v.dir =
      v.sort === d.sort ? -v.dir : ["rank", "symbol"].includes(d.sort) ? 1 : -1;
    v.sort = d.sort;
    v.p = 1;
    updateTable();
  }
  if (d.p) {
    if (tab === "news") {
      newsView.p = +d.p;
      $("#results").innerHTML = newsResults();
    } else {
      views[tab].p = +d.p;
      updateTable();
    }
    window.scrollTo(0, 0);
  }
  if ("index" in d) {
    const s = (chartIndex = data.indices[+d.index]);
    modal(
      modalHead(s.company) +
        `<div class="padded"><div class="between"><h1>${money(s.price)}</h1>${status()}</div>${chartData(s, s.intra.length ? "1D" : "1M")}<span class="dim">Source · NSE / Yahoo Finance</span></div>`,
      "indexModal",
    );
  }
  if (d.period)
    el.closest(".chart").outerHTML = chartData(
      el.closest("dialog") ? chartIndex : detail,
      d.period,
    );
  if (
    el.tagName === "A" &&
    el.hash &&
    el.origin === location.origin &&
    dialog.open
  ) {
    dialog.close();
    if (el.hash === "#method") {
      e.preventDefault();
      method();
    }
  }
});
document.addEventListener("submit", (e) => {
  e.preventDefault();
  if (e.target.id === "filters") {
    Object.assign(views[tab], {
      criteria: readCriteria(),
      score: +$("#minScore").value,
      tone: $("#tone").value,
      risk: $("#risk").value,
      p: 1,
    });
    dialog.close();
    updateTable();
  } else if (e.target.matches(".askForm")) {
    const input = e.target.question;
    ask(input.value);
    input.value = "";
  }
});
document.addEventListener("change", (e) => {
  const t = e.target;
  if (t.id === "sector") {
    Object.assign(views[tab], { sector: t.value, p: 1 });
    updateTable();
  } else if (t.id === "newsTone") {
    Object.assign(newsView, { tone: t.value, p: 1 });
    page.innerHTML = newsPage();
  } else if (t.tagName === "SELECT")
    $("span", t.closest("label.select")).textContent =
      t.selectedOptions[0].textContent;
});
document.addEventListener("input", (e) => {
  const t = e.target;
  if (t.id === "minScore") $("output", dialog).textContent = t.value;
  if (t.id === "stockSearch") searchRows(t.value);
  if (t.id === "tableSearch") {
    Object.assign(views[tab], { q: t.value, p: 1 });
    $("#results").innerHTML = tableBody();
  }
  if (t.id === "newsSearch") {
    Object.assign(newsView, { q: t.value, p: 1 });
    $("#results").innerHTML = newsResults();
  }
});
document.addEventListener("keydown", (e) => {
  if (!data) return;
  if (
    e.key === "/" &&
    !dialog.open &&
    !["INPUT", "SELECT"].includes(e.target.tagName)
  ) {
    e.preventDefault();
    searchModal();
  }
  if (e.target.id === "stockSearch" && e.key === "Enter")
    $(".searchResult")?.click();
  if (e.target.id === "stockSearch" && e.key === "ArrowDown") {
    $(".searchResult")?.focus();
    e.preventDefault();
  }
});
dialog.addEventListener("click", (e) => {
  if (e.target === dialog) {
    const b = dialog.getBoundingClientRect();
    if (
      e.clientX < b.left ||
      e.clientX > b.right ||
      e.clientY < b.top ||
      e.clientY > b.bottom
    )
      dialog.close();
  }
});
document.addEventListener("pointermove", (e) => {
  const plot = e.target.closest(".plot");
  if (!plot) return;
  const s = plot.closest("dialog") ? chartIndex : detail,
    period = plot.closest(".chart").dataset.periodCurrent;
  const points =
    period === "1D" ? s.intra : s.history.slice(-Number(plot.dataset.total));
  const rect = plot.getBoundingClientRect(),
    f = Math.min(1, Math.max(0, (e.clientX - rect.left) / rect.width));
  const i = Math.round(f * (points.length - 1)),
    [d, p] = points[i];
  $(".cross", plot).style.left = (i * 100) / (points.length - 1) + "%";
  const tip = $(".plotTip", plot);
  tip.style.left =
    Math.max(0, Math.min(rect.width - 150, rect.width * f - 66)) + "px";
  tip.textContent =
    (period === "1D" ? d : fmtDate(d, false)) + " · " + money(p);
});
function fail() {
  page.innerHTML =
    '<div class="empty"><h3>Market data is unavailable</h3><p>Please check the server connection.</p><button class="primary" onclick="location.reload()">Retry</button></div>';
}
async function load() {
  data = await api("overview");
  stocks = data.stocks;
  await initWorkspace();
  lookup = Object.fromEntries(stocks.map((s) => [s.symbol, s]));
  sectors = [...new Set(stocks.map((s) => s.sector))].sort();
  window.addEventListener("hashchange", () => route().catch(fail));
  await route();
}
