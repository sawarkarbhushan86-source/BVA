"use strict";

let compareCodes = [], compareSize = 63, comparisonData;
const compareWindows = { 21: "1M", 63: "3M", 126: "6M", 252: "1Y" };
const comparisonLink = (codes, size) =>
  "#compare/" + codes.map(encodeURIComponent).join(",") + "/" + size;

const comparisonMetrics = [
  ["Sector", "sector"], ["Close (₹)", "price"], ["Period return (%)", "return"],
  ["Market cap (₹ Cr)", "cap"], ["P/E", "pe"], ["P/B", "pb"], ["PEG", "peg"],
  ["ROE (%)", "roe"], ["ROCE (%)", "roce"], ["Sales growth (%)", "growth"],
  ["Debt / equity", "de"], ["EPS (₹)", "eps"], ["Free cash flow (₹ Cr)", "fcf"],
  ["Volatility (%) · 63D", "vol"], ["Beta · 63D", "beta"],
  ["Max drawdown (%) · up to 1Y", "drawdown"], ["RSI · 14D", "rsi"],
  ["Headline sentiment", "tone"], ["AI score", "score"], ["AI rank", "rank"]
];

function comparisonValue(stock, key) {
  const v = metric(stock, key);
  return key === "tone" ? toneName(v) : v;
}

function comparisonCell(stock, key) {
  const value = comparisonValue(stock, key);
  if (value == null) return "—";
  if (key === "tone") return tag(stock.tone);
  if (key === "return") return move(value);
  if (key === "rank") return "#" + value;
  if (key === "score") return value.toFixed(1);
  return typeof value === "number" ? money(value) : esc(value);
}

function exportComparison() {
  const { dates, companies, date } = comparisonData;
  const rows = [
    ["Metric", ...compareCodes],
    ["Research close", ...companies.map(() => date)],
    ["Performance start", ...companies.map(() => dates[0])],
    ["Performance end", ...companies.map(() => dates.at(-1))],
    ["Return basis", ...companies.map((s) => s.priceBasis)],
    ...comparisonMetrics.map(([label, key]) =>
      [label, ...companies.map((s) => comparisonValue(s, key) ?? "")]),
    ["Financial source", ...companies.map((s) => s.url)],
    [],
    ["Date", ...compareCodes.map((s) => s + " cumulative return (%)")],
    ...dates.map((day, i) => [day, ...companies.map((s) => s.returns[i])])
  ];
  const csv = rows.map((r) => r.map((v) => {
    const prefix = typeof v === "string" && /^[=+@-]/.test(v) ? "'" : "";
    return '"' + prefix + String(v).replaceAll('"','""') + '"';
  }).join(",")).join("\r\n");
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob(["\ufeff", csv], {type: "text/csv;charset=utf-8"}));
  link.download = "BVA-" + compareCodes.join("-") + "-" + date + ".csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

async function renderComparison(seq, key, size) {
  const codes = (key || "").toUpperCase().split(",");
  if (codes.length < 2 || codes.length > 4 || new Set(codes).size !== codes.length ||
      !codes.every((s) => Object.hasOwn(lookup, s))) {
    if (key && key !== "undefined") {
      page.innerHTML = '<div class="empty"><h2>Choose two to four distinct NSE symbols</h2><a href="#compare/TCS,INFY/63" class="link">Start with TCS and Infosys</a></div>';
      return;
    }
    codes.splice(0, codes.length, "TCS", "INFY");
  }
  if (!Object.hasOwn(compareWindows, size)) size = 63;
  const query = new URLSearchParams({ symbols: codes.join(","), sessions: size });
  page.innerHTML = '<div class="loading">Matching trading sessions…</div>';
  let result;
  try {
    result = await api("compare?" + query);
  } catch {
    if (seq === requestId)
      page.innerHTML = '<div class="empty">Could not load the comparison. <a class="link" href="#dashboard">Return to dashboard</a></div>';
    return;
  }
  if (seq !== requestId) return;
  compareCodes = codes;
  compareSize = size;
  comparisonData = result;
  const { dates, companies, sessions, date } = result;
  const raw = companies.filter((s) => s.priceBasis === "raw").map((s) => s.symbol);
  const options = Object.entries(compareWindows).map(([n, label]) =>
    `<button data-compare-size="${n}" class="${+n === size ? "active" : ""}" aria-pressed="${+n === size}">${label}</button>`).join("");
  const rows = comparisonMetrics.map(([label, field]) =>
    [esc(label), ...companies.map((s) => comparisonCell(s, field))]);
  rows.push(["Source", ...companies.map((s) =>
    `<a class="link" href="${esc(s.url)}" target="_blank" rel="noopener">Financials ${icon("external-link",13)}</a>`)]);
  page.innerHTML = `<section class="compareView">
    <div class="between compareTitle"><div><h1>Compare stocks</h1><p class="dim">Research close · ${fmtDate(date)}</p></div>
      <button class="outline" id="exportComparison">${icon("download",16)} Export CSV</button>
    </div>
    <div class="compareCards">${companies.map((s, i) =>
      `<section class="panel cmpStock">
        <div class="between"><button class="security" data-choose="${i}" aria-label="Replace ${esc(s.symbol)}">
          ${security(lookup[s.symbol])}${icon("chevron-down",15)}</button>
          ${codes.length > 2 ? `<button class="iconBtn" data-drop="${i}" aria-label="Remove ${esc(s.symbol)}">${icon("x",16)}</button>` : ""}
        </div>
        <div class="between"><strong>₹${money(s.price)}</strong>${move(s.return)}</div>
      </section>`).join("")}
      ${codes.length < 4 ? `<button class="panel addCompany" data-choose="${codes.length}"><span>+</span>Add stock</button>` : ""}
    </div>
    <section class="panel padded">
      <div class="between ctrlRow cmpControls"><h2>Cumulative return</h2><div class="periods">${options}</div></div>
      <div class="lineCanvas" id="comparisonChart" role="img" aria-label="Returns for ${esc(codes.join(", "))} over ${sessions} sessions"></div>
      <p class="dim">${fmtDate(dates[0])} to ${fmtDate(dates.at(-1))} · ${sessions} common trading intervals${sessions < size ? " of " + size + " requested. Limited by shared price history." : "."} Returns start at zero and use adjusted closes${raw.length ? ", except raw NSE prices for " + esc(raw.join(", ")) : ""}.</p>
    </section>
    <section class="panel"><div class="panelhead"><h2>Financials, risk and rankings</h2></div>
      ${grid(["Metric", ...companies.map((s) =>
        `<a href="${urlFor(s)}" class="link">${esc(s.symbol)} ${icon("arrow-up-right",14)}</a>`)], rows, "comparisonTable")}
      <p class="dim padded">A dash means the figure is unavailable. Valuation and risk measures have their own reporting periods. Changing the range updates the return series only.</p>
    </section>
  </section>`;
  toolChart("comparisonChart", dates, Object.fromEntries(companies.map((s) => [s.symbol, s.returns])));
}

document.addEventListener("click", (event) => {
  const btn = event.target.closest(".compareView button");
  if (!btn) return;
  const d = btn.dataset;
  if (btn.id === "exportComparison") exportComparison();
  if (d.compareSize) location.hash = comparisonLink(compareCodes, d.compareSize);
  if ("drop" in d) location.hash = comparisonLink(compareCodes.filter((_, i) => i !== +d.drop), compareSize);
  if ("choose" in d) {
    searchModal();
    dialog.classList.add("comparePick");
    dialog.dataset.slot = d.choose;
    searchRows("");
  }
});

document.addEventListener("click", (event) => {
  const choice = event.target.closest(".comparePick .searchResult");
  if (!choice) return;
  event.preventDefault();
  event.stopImmediatePropagation();
  const next = [...compareCodes];
  next[Number(dialog.dataset.slot)] = decodeURIComponent(choice.hash.split("/")[1]);
  dialog.close();
  location.hash = comparisonLink(next, compareSize);
}, true);
