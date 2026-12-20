"use strict";
let user,
  screens = {},
  charts = [],
  activeStock,
  stockWindow = 63,
  overlay = "sma",
  lower = "volume",
  candle = true,
  moverSide = 1,
  modelStats,
  book;
const fields = {
  pe: "P/E",
  pb: "P/B",
  roe: "ROE %",
  roce: "ROCE %",
  growth: "Sales growth %",
  de: "Debt / equity",
  cap: "Market cap ₹ Cr",
  rsi: "RSI 14",
  macd: "MACD",
  sma50: "SMA 50",
  fcf: "Free cash flow ₹ Cr",
};
const metric = (s, k) => s[k] ?? s.metrics[k] ?? null;
const passes = (s, criteria) =>
  Object.entries(criteria).every(
    ([k, [min, max]]) =>
      metric(s, k) != null &&
      (min == null || metric(s, k) >= min) &&
      (max == null || metric(s, k) <= max),
  );
const presets = {
  Quality: { roe: [15, null], roce: [15, null], de: [null, 0.6] },
  Value: { pe: [0, 18], pb: [0, 3], fcf: [0, null] },
  Growth: { growth: [15, null], roe: [12, null] },
  Oversold: { rsi: [null, 30] },
};
const button = (label, action, cls = "outline") =>
  `<button type="button" class="${cls}" data-more="${action}">${label}</button>`;
const errBox = (txt = "") =>
  `<p role="alert" class="red formError">${esc(txt)}</p>`;
const msg = (e) => {
  const box = $(".formError", dialog);
  if (dialog.open && box) box.textContent = e.message;
  else message(e.message);
};
const send = async (path, obj, method = "POST") => {
  const r = await fetch("/api/" + path, {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(obj),
  });
  const reply = await r.json();
  if (!r.ok) throw Error(reply.detail || "Request failed");
  return reply;
};
const isDark = () => document.documentElement.dataset.theme === "dark";
function setTheme(theme) {
  document.documentElement.dataset.theme = theme;
  $("#theme").innerHTML = icon(isDark() ? "sun" : "moon", 19);
  try {
    localStorage.setItem("bva-theme", theme);
  } catch {}
  for (const c of charts) c.redraw();
}
$("#theme").onclick = () => setTheme(isDark() ? "light" : "dark");
$("#person").onclick = () => login();
setTheme(localStorage.getItem("bva-theme") || "dark");
let sync = Promise.resolve();
function savePrefs() {
  const prefs = {
    watchlist: [...saved],
    screens: JSON.parse(JSON.stringify(screens)),
  };
  if (user)
    sync = sync
      .then(() => send("preferences", prefs, "PUT"))
      .catch(() =>
        message("Changes could not be synced. Please sign in again."),
      );
  else {
    localStorage.setItem("bharat-list", JSON.stringify([...saved]));
    localStorage.setItem("bharat-screens", JSON.stringify(screens));
  }
}
function currentStamp(s) {
  if (!data.feed.stocks[s.symbol] && s.adjustment)
    return "NSE close · " + data.date + " · " + s.adjustment.reason;
  const t = data.feed.stocks[s.symbol];
  return t
    ? t.source + " · " + t.time.replace("T", " ").slice(0, 16) + " IST"
    : "NSE close · " + data.date + " 15:30 IST";
}
function applyTicks() {
  for (const s of stocks) {
    const t = data.feed.stocks[s.symbol];
    if (t) Object.assign(s, { price: t.price, pct: t.pct, change: t.change });
  }
  for (const i of data.indices) {
    const q = data.feed.indices[i.company];
    if (q) Object.assign(i, { price: q.price, pct: q.pct, change: q.change });
  }
}
async function initWorkspace() {
  const profile = await api("account");
  user = profile.user;
  saved = new Set(
    user
      ? profile.watchlist
      : JSON.parse(localStorage.getItem("bharat-list") || "[]"),
  );
  screens = user
    ? profile.screens
    : JSON.parse(localStorage.getItem("bharat-screens") || "{}");
  $("#person").innerHTML = user
    ? esc(user[0].toUpperCase())
    : icon("circle-user-round", 21);
  $("#person").classList.toggle("signed", !!user);
  applyTicks();
}
function login(register = false) {
  if (user)
    return modal(
      modalHead("Your account") +
        `<div class="padded"><h3>${esc(user)}</h3><p class="dim">Watchlists, screeners and trades sync with this account.</p><br>${button("Sign out", "logout")}${errBox()}</div>`,
      "filterModal",
    );
  modal(
    modalHead(register ? "Create account" : "Sign in") +
      `<form id="login" data-mode="${register ? "register" : "login"}" class="editForm">
 <p class="dim">Use a private account for holdings and saved research. Guest watchlists stay in this browser.</p>
 <label>Username<input name="username" minlength="3" maxlength="36" required autocomplete="username" pattern="[a-zA-Z0-9_.\\-]+" placeholder="3–36 letters, numbers or . _ -"></label>
 <label>Password<input name="password" type="password" minlength="10" maxlength="128" required autocomplete="${register ? "new-password" : "current-password"}" placeholder="At least 10 characters"></label>
 ${errBox()}<button class="primary">${register ? "Create account" : "Sign in"}</button>
 ${button(register ? "Already registered? Sign in" : "Create a private account", register ? "signin" : "signup", "link")}</form>`,
    "filterModal",
  );
}
function movers() {
  const list = [...stocks]
    .filter((s) => moverSide * s.pct > 0)
    .sort((a, b) => moverSide * (b.pct - a.pct))
    .slice(0, 6);
  return `<div class="panelhead"><h2>Top movers</h2><span class="dim">1D</span></div>
 <div class="switch">${button("Gainers", "gainers", moverSide === 1 ? "chosen" : "")}${button("Losers", "losers", moverSide === -1 ? "chosen" : "")}</div>
 <div class="moverList">${list.map((s) => `<a href="${urlFor(s)}" title="${esc(currentStamp(s))}"><div class="security">${security(s)}</div><b>₹${money(s.price)}</b><span class="${cn(s.pct)}">${percent(s.pct)}</span></a>`).join("") || '<div class="empty">No matching movers</div>'}</div>`;
}
function breadth() {
  let up = stocks.filter((s) => s.pct > 0).length,
    down = stocks.filter((s) => s.pct < 0).length;
  return `<section class="panel padded"><h2>Market breadth</h2><div class="breadth"><i style="width:${up / 5}%"></i><b style="width:${down / 5}%"></b></div><div class="between"><span class="pos">${up} up</span><span class="dim">${500 - down - up} flat</span><span class="neg">${down} down</span></div></section>`;
}
function heatmap() {
  return `<section class="panel padded marketMap"><div class="between"><h2>Sector heatmap</h2><span class="dim">Equal weight · 1D</span></div><div class="heat">${sectors
    .map((sector) => {
      const list = stocks.filter((s) => s.sector === sector);
      return {
        sector,
        n: list.length,
        x: list.reduce((t, s) => t + s.pct, 0) / list.length,
      };
    })
    .sort((a, b) => b.x - a.x)
    .map(
      ({ sector, n, x }) =>
        `<button data-sector="${esc(sector)}" style="--intensity:${Math.min(0.84, 0.19 + Math.abs(x) * 0.21)};--heat:${x >= 0 ? "#047653" : "#af364c"}"><span>${esc(sector)}</span><strong>${percent(x)}</strong><small>${n} stocks</small></button>`,
    )
    .join("")}</div></section>`;
}
function allIndices() {
  modal(
    modalHead("Market indices") +
      `<div class="padded indexList">${data.indices.map((s, i) => `<button data-index="${i}"><span>${s.company}</span><b>${money(s.price)}</b>${move(s.pct)}</button>`).join("")}</div>`,
  );
}
function clearCharts() {
  charts.forEach((c) => {
    c.ro.disconnect();
    c.chart.dispose();
  });
  charts = [];
}
function createChart(el, options) {
  const chart = echarts.init(el, null, { renderer: "canvas" });
  const redraw = () => chart.setOption(options(), true);
  const ro = new ResizeObserver(() => chart.resize());
  ro.observe(el);
  charts.push({ chart, redraw, ro });
  redraw();
}
const palette = () => ({
  text: isDark() ? "#91a0b9" : "#64748b",
  line: isDark() ? "#243248" : "#e3e8f0",
  white: isDark() ? "#ebf1ff" : "#17243b",
  up: isDark() ? "#23c49b" : "#02966b",
  down: isDark() ? "#fb647a" : "#dc4059",
  blue: isDark() ? "#809dff" : "#3464e6",
  tip: isDark() ? "#162339" : "#fff",
});
const ema = (v, n) => {
  let x = v[0];
  return v.map((p) => (x = (p * 2) / (n + 1) + x * (1 - 2 / (n + 1))));
};
const sma = (v, n) =>
  v.map((p, i) =>
    i < n - 1 ? null : v.slice(i - n + 1, i + 1).reduce((a, b) => a + b, 0) / n,
  );
function studies(all) {
  const v = all.map((b) => b[4]),
    fast = ema(v, 12),
    slow = ema(v, 26),
    macd = fast.map((p, i) => p - slow[i]);
  const mid = sma(v, 20),
    sigma = mid.map((m, i) =>
      m == null
        ? null
        : Math.sqrt(
            v.slice(i - 19, i + 1).reduce((a, b) => a + (b - m) ** 2, 0) / 20,
          ),
    );
  const rsi = v.map((p, i) => {
    if (i < 14) return null;
    let up = 0,
      sum = 0;
    for (let j = i - 13; j <= i; j++) {
      const d = v[j] - v[j - 1];
      up += Math.max(0, d);
      sum += Math.abs(d);
    }
    return sum ? (100 * up) / sum : null;
  });
  return {
    sma: sma(v, 50),
    mid,
    high: mid.map((m, i) => (m == null ? null : m + 2 * sigma[i])),
    low: mid.map((m, i) => (m == null ? null : m - 2 * sigma[i])),
    rsi,
    macd,
    signal: ema(macd, 9),
  };
}
async function loadChart(code, seq) {
  try {
    const s = await api("stocks/" + encodeURIComponent(code));
    if (seq === requestId && tab === "dashboard") mountChart(s);
  } catch {
    if ($("#terminalChart"))
      $("#terminalChart").innerHTML =
        '<div class="empty">Chart unavailable. Refresh to retry.</div>';
  }
}
function mountChart(s) {
  activeStock = s;
  const isHome = tab === "dashboard",
    q = data.feed.stocks[s.symbol] || s;
  const node = $("#terminalChart");
  if (!node) return;
  node.innerHTML = `<div class="companyBar between"><div class="flex">${isHome ? `<button class="security" data-more="switchstock">${logo(s)}<span><strong>${esc(s.company)} ${icon("chevron-down", 15)}</strong><small>${esc(s.symbol)} · NSE</small></span></button>` : "<h2>Price history</h2>"}</div>
 <div class="flex"><div class="chartPrice"><strong>₹${money(q.price)}</strong>${move(q.pct)}</div>${star(s)}${isHome ? `<a class="iconBtn" title="View stock research" aria-label="View stock research" href="${urlFor(s)}">${icon("arrow-up-right", 17)}</a>` : ""}</div></div>
 <div class="ctrlRow between"><div class="periods">${[
   [22, "1M"],
   [63, "3M"],
   [126, "6M"],
   [252, "1Y"],
   [507, "All"],
 ]
   .filter(([n, l]) => l === "All" || n <= s.ohlcv.length)
   .map(
     ([n, l]) =>
       `<button data-bars="${n}" class="${n === stockWindow ? "active" : ""}">${l}</button>`,
   )
   .join("")}</div>
 <div class="ctrl">${select("overlay", overlay, { none: "No overlay", sma: "SMA 50", bands: "Bollinger bands" }, "Price overlay")}${select("lower", lower, { volume: "Volume", rsi: "RSI 14", macd: "MACD" }, "Lower indicator")}
 <button class="iconBtn" data-more="candles" aria-label="Switch price chart" title="Switch price chart">${icon(candle ? "chart-candlestick" : "chart-line", 17)}</button></div></div>
 <div id="candles" role="img" aria-label="${esc(s.company)} interactive price and ${lower} chart"></div>
 <div class="chartNote between"><span>${esc(currentStamp(s))}</span><span>${s.ohlcv.length < stockWindow ? "Since listing · " : ""}Bars to ${fmtDate(s.ohlcv.at(-1)[0])}</span></div>`;
  const all = s.ohlcv,
    ind = studies(all),
    points = all.slice(-stockWindow),
    days = points.map((b) => b[0]);
  createChart($("#candles"), () => {
    const p = palette(),
      vol = lower === "volume",
      osc = lower === "rsi";
    const axis = [0, 1].map((i) => ({
      type: "category",
      gridIndex: i,
      data: days,
      boundaryGap: true,
      axisLabel: {
        show: i === 1,
        color: p.text,
        fontSize: 10,
        hideOverlap: true,
        interval: Math.max(
          3,
          Math.floor(points.length / (innerWidth < 640 ? 4 : 8)),
        ),
        formatter: (v) => fmtDate(v, stockWindow > 252),
      },
      axisLine: { show: false },
      axisTick: { show: false },
      axisPointer: { label: { show: false } },
    }));
    const y = [0, 1].map((i) => ({
      type: "value",
      gridIndex: i,
      position: "right",
      scale: true,
      splitNumber: i ? 2 : 5,
      min: i && (vol || osc) ? 0 : undefined,
      max: i && osc ? 100 : undefined,
      axisLabel: {
        fontSize: 10,
        color: p.text,
        formatter: (v) =>
          i && vol
            ? (v / 1e6).toFixed(1) + "M"
            : v.toLocaleString("en-IN", { maximumFractionDigits: 2 }),
      },
      splitLine: {
        show: !i || !vol,
        lineStyle: { color: p.line, type: "dashed" },
      },
    }));
    const line = (name, values, color, i = 0) => ({
      name,
      type: "line",
      xAxisIndex: i,
      yAxisIndex: i,
      data: values
        .slice(-stockWindow)
        .map((v) => (v == null ? null : +v.toFixed(2))),
      showSymbol: false,
      lineStyle: { width: 1.6, color },
      itemStyle: { color },
    });
    const series = candle
      ? [
          {
            type: "candlestick",
            name: "OHLC",
            data: points.map((r) => [r[1], r[4], r[3], r[2]]),
            itemStyle: {
              color: p.up,
              color0: p.down,
              borderColor: p.up,
              borderColor0: p.down,
            },
            barMaxWidth: 11,
          },
        ]
      : [
          line(
            "Close",
            points.map((r) => r[4]),
            p.blue,
          ),
        ];
    if (overlay === "sma") series.push(line("SMA 50", ind.sma, "#dc9b45"));
    if (overlay === "bands")
      series.push(
        line("Upper", ind.high, p.blue),
        line("SMA 20", ind.mid, "#dc9b45"),
        line("Lower", ind.low, p.blue),
      );
    if (vol)
      series.push({
        name: "Volume",
        type: "bar",
        xAxisIndex: 1,
        yAxisIndex: 1,
        data: points.map((b) => ({
          value: b[5],
          itemStyle: { color: (b[4] >= b[1] ? p.up : p.down) + "99" },
        })),
      });
    else if (osc) series.push(line("RSI", ind.rsi, p.blue, 1));
    else
      series.push(
        line("MACD", ind.macd, p.blue, 1),
        line("Signal", ind.signal, "#f1a443", 1),
      );
    return {
      animation: false,
      grid: [
        { left: 18, right: 65, top: 12, height: "61%" },
        { left: 18, right: 65, top: "77%", height: "14%" },
      ],
      xAxis: axis,
      yAxis: y,
      series,
      dataZoom: [
        {
          type: "inside",
          xAxisIndex: [0, 1],
          zoomOnMouseWheel: "ctrl",
          moveOnMouseWheel: false,
          minValueSpan: 6,
        },
      ],
      axisPointer: { link: [{ xAxisIndex: "all" }] },
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "cross" },
        confine: true,
        backgroundColor: p.tip,
        borderColor: p.line,
        textStyle: { color: p.white, fontSize: 11 },
        formatter: (items) => {
          const r = points[items[0].dataIndex];
          return (
            fmtDate(r[0]) +
            "<br>O " +
            money(r[1]) +
            " &nbsp; H " +
            money(r[2]) +
            "<br>L " +
            money(r[3]) +
            " &nbsp; C " +
            money(r[4]) +
            items
              .filter((t) => t.seriesName !== "OHLC" && t.value != null)
              .map(
                (t) =>
                  "<br>" +
                  t.seriesName +
                  " " +
                  (t.seriesName === "Volume"
                    ? Number(t.value).toLocaleString("en-IN")
                    : money(t.value)),
              )
              .join("")
          );
        },
      },
    };
  });
}
function redrawStock() {
  clearCharts();
  mountChart(activeStock);
}
function toolChart(id, dates, series, suffix = "%") {
  createChart($("#" + id), () => {
    const p = palette();
    return {
      animation: false,
      color: [p.blue, p.up, "#f3ad44", "#b68aff"],
      grid: { top: 58, left: 12, right: 23, bottom: 12, containLabel: true },
      legend: { top: 8, textStyle: { color: p.text, fontSize: 11 } },
      tooltip: {
        trigger: "axis",
        confine: true,
        backgroundColor: p.tip,
        borderColor: p.line,
        textStyle: { color: p.white },
        valueFormatter: (n) => money(n) + suffix,
      },
      xAxis: {
        type: "category",
        data: dates,
        axisLabel: { color: p.text, formatter: (d) => fmtDate(d, false) },
        axisLine: { lineStyle: { color: p.line } },
      },
      yAxis: {
        type: "value",
        scale: true,
        splitLine: { lineStyle: { color: p.line } },
        axisLabel: { color: p.text, formatter: (n) => n + suffix },
      },
      series: Object.entries(series).map(([name, data]) => ({
        name,
        type: "line",
        data,
        showSymbol: false,
        lineStyle: { width: 2 },
      })),
    };
  });
}
function screenTools() {
  const v = views.screener;
  return `<section id="screens" class="screenTools"><div class="flex wrap">${Object.keys(
    presets,
  )
    .map(
      (name) =>
        `<button class="outline" data-preset="${name}">${name}</button>`,
    )
    .join(
      "",
    )}${select("sortBy", v.sort, { score: "AI score", rank: "Rank", price: "Price", pct: "1D change", symbol: "Stock", tone: "Sentiment", ...fields }, "Sort by")}${button(icon(v.dir === 1 ? "arrow-up" : "arrow-down", 16) + " Sort", "direction")}</div>
 <div class="flex wrap">${Object.keys(screens).length ? select("savedScreens", "", { "": "Saved screens", ...Object.fromEntries(Object.keys(screens).map((k) => [k, k])) }, "Saved screeners") : ""}${button(icon("bookmark", 15) + " Save screen", "saveScreen")}${button("Clear", "clearScreen", "link")}</div></section>`;
}
function quoteNotice() {
  const dates = Object.values(data.feed.stocks)
    .map((t) => t.time)
    .sort();
  if (!dates.length || dates.at(-1).slice(0, 10) <= data.date) return "";
  return `<div class="quoteNotice">Research close ${fmtDate(data.date)} · ${dates.filter((t) => t.slice(0, 10) > data.date).length} quotes updated since then. Latest update ${esc(dates.at(-1).slice(0, 16).replace("T", " "))} IST. Other prices may be delayed.</div>`;
}
function advancedFilters() {
  const v = views[tab];
  modal(
    modalHead("Filter stocks") +
      `<form id="filters">
 <label>News sentiment${select("tone", v.tone, { "": "Any sentiment", 1: "Bullish", 0: "Neutral", "-1": "Bearish" }, "News sentiment")}</label>
 <label>Minimum AI score <output>${v.score}</output><input type="range" id="minScore" value="${v.score}" min="0" max="100"></label>
 <label>Annualized volatility${select("risk", v.risk, { "": "Any volatility", 20: "Up to 20%", 30: "Up to 30%", 40: "Up to 40%" }, "Annualized volatility")}</label>
 <div class="thresholds">${Object.entries(fields)
   .map(
     ([k, label]) =>
       `<div><span>${label}</span>${["Min", "Max"].map((n, i) => `<input type="number" step="any" placeholder="${n}" aria-label="${label} ${n}" id="${k + n}" value="${v.criteria[k]?.[i] ?? ""}">`).join("")}</div>`,
   )
   .join("")}</div>
 <div class="between apply"><button data-action="reset" type="button" class="link">Clear filters</button><button class="primary">Apply filters</button></div></form>`,
    "rangeModal",
  );
}
function readCriteria() {
  const c = {};
  for (const key in fields) {
    let pair = ["Min", "Max"].map((t) =>
      $("#" + key + t).value === "" ? null : +$("#" + key + t).value,
    );
    if (pair.some((x) => x != null)) c[key] = pair;
  }
  return c;
}
function grid(headers, rows, cls = "") {
  return `<div class="dataScroll ${cls}"><table class="numbers"><thead><tr>${headers.map((h) => `<th>${h}</th>`).join("")}</tr></thead><tbody>${rows.map((row) => "<tr>" + row.map((cell) => "<td>" + cell + "</td>").join("") + "</tr>").join("")}</tbody></table></div>`;
}
function statements(type) {
  let rows = (detail.financial?.[type] || []).slice().reverse();
  if (!rows.length)
    return '<p class="padded dim">No reported periods are available.</p>';
  const keys = [...new Set(rows.flatMap(Object.keys))].filter(
    (k) => k !== "period",
  );
  return grid(
    [
      type === "ownership" ? "Shareholding %" : "INR crore · EPS in ₹",
      ...rows.map((r) => esc(r.period)),
    ],
    keys.map((k) => [esc(k), ...rows.map((r) => money(r[k]))]),
    "filings",
  );
}
function companyPage(s) {
  const m = s.metrics,
    f = s.financial || {},
    shap = Object.entries(s.forecast.shap).sort(
      (a, b) => Math.abs(b[1]) - Math.abs(a[1]),
    );
  const peers = stocks
    .filter((x) => x.sector === s.sector && x.symbol !== s.symbol)
    .sort(
      (a, b) =>
        Math.abs(a.metrics.cap - m.cap) - Math.abs(b.metrics.cap - m.cap),
    )
    .slice(0, 5);
  const datum = (name, v) =>
    `<div><small>${name}</small><strong>${v}</strong></div>`;
  return `<div class="between stockNav"><button data-action="back" class="backlink">${icon("arrow-left", 16)} Back to ${tabs[lastTab][0].toLowerCase()}</button><a class="link" download href="/api/reports/${encodeURIComponent(s.symbol)}">${icon("file-down", 16)} Download PDF</a></div>
 <div class="heading stockHead"><div class="flex">${logo(s)}<div><h1>${esc(s.company)}</h1><span>NSE · ${esc(s.symbol)} · ${esc(s.sector)}</span></div></div>
 <div class="flex wrap peerActions"><a class="outline compareLink" href="${comparisonLink([s.symbol,peers[0]?.symbol || (s.symbol === 'TCS' ? 'INFY' : 'TCS')],63)}">${icon("chart-line",16)} Compare</a><button class="primary" data-action="chat">${sparkles(18)} Ask about ${esc(s.symbol)}</button></div></div>
 <div class="dashboard stockLayout"><div class="side">
 <section class="panel" id="terminalChart"></section>
 <section class="panel padded"><div class="between"><h2>Valuation & fundamentals</h2><a class="source" href="${esc(s.url)}" target="_blank" rel="noopener">Source ${icon("external-link", 14)}</a></div>
 <div class="facts">${[
   ["Market cap · ₹ Cr", m.cap?.toLocaleString("en-IN") || "—"],
   ["P/E · TTM", figure(m.pe, "×")],
   ["Sector P/E", figure(m.sectorPE, "×")],
   ["P/B", figure(m.pb, "×")],
   ["PEG · 3Y EPS", money(m.peg)],
   ["ROE", figure(m.roe, "%")],
   ["ROCE", figure(m.roce, "%")],
   ["EPS · ₹", money(m.eps)],
   ["EBITDA proxy · ₹ Cr", money(m.ebitda)],
   ["Debt / equity", money(m.de)],
   ["Free cash flow · ₹ Cr", money(m.fcf)],
   ["Promoter pledge", figure(m.pledge, "%")],
   ["Sales growth", figure(m.growth, "%")],
   ["Dividend yield", figure(m.yield, "%")],
   ["RSI · 14", money(s.rsi)],
   ["MACD", money(s.macd)],
 ]
   .map((x) => datum(...x))
   .join("")}</div>
 <p class="dim">Operating profit is an EBITDA proxy. A dash means the value is unavailable. Pledges are shown only where explicitly disclosed.</p></section>
 <section class="panel"><div class="panelhead"><h2>Financial statements</h2>${select("statementType", "annual", { annual: "Annual", quarterly: "Quarterly", balance: "Balance sheet", ownership: "Shareholding" }, "Statement")}</div>
 <div id="statementTable">${statements("annual")}</div><p class="dim footNote">Consolidated where reported · retrieved ${f.retrieved ? fmtDate(f.retrieved) : "date unknown"}</p></section>
 <section class="panel"><div class="panelhead"><h2>Sector peers</h2><button class="link" data-sector="${esc(s.sector)}">All peers ${icon("arrow-right", 15)}</button></div>${grid(
   ["Stock", "P/E", "P/B", "ROE", "Sales growth", "AI score"],
   [s, ...peers].map((p) => [
     `<a href="${urlFor(p)}" class="link">${esc(p.symbol)}</a>`,
     money(p.metrics.pe),
     money(p.metrics.pb),
     figure(p.metrics.roe, "%"),
     figure(p.metrics.growth, "%"),
     p.score.toFixed(1),
   ]),
 )}</section>
 <section class="panel"><div class="panelhead"><h2>News & disclosures</h2>${tag(s.tone)}</div>${s.news.map(newsCard).join("") || '<p class="padded dim">No linked news for this company.</p>'}</section></div>
 <aside class="side"><section class="panel padded scoreCard"><div class="between"><h2>AI score ${info("Methodology")}</h2><span>Rank #${s.rank} of 500</span></div>${score(s)}
 ${metrics({ "Model percentile": s.model, "Fundamental score": money(s.quality), "News sentiment": tag(s.tone) })}
 <h3>SHAP contributions</h3>${shap
   .slice(0, 5)
   .map(
     ([name, v]) =>
       `<div class="between driver"><span>${esc(name)}</span><b class="${cn(v)}">${v >= 0 ? "+" : ""}${v.toFixed(4)}</b></div>`,
   )
   .join("")}
 <details><summary>All model contributions</summary>${shap
   .slice(5)
   .map(
     ([n, v]) =>
       `<div class="between driver">${esc(n)}<b>${v.toFixed(4)}</b></div>`,
   )
   .join(
     "",
   )}<p class="dim">Base margin ${s.forecast.intercept.toFixed(4)} plus contributions gives ${s.forecast.margin.toFixed(4)}. The score uses a percentile of this margin.${s.forecast.missing.length ? " Missing features use the tree’s default branch." : ""}</p></details></section>
 <section class="panel padded"><h2>Experimental returns</h2><p class="dim">Trading sessions · as of ${fmtDate(data.date)}</p>
 ${["7", "30", "90"]
   .map((h) => {
     const x = s.forecast[h];
     return `<div class="dataLine"><span>${h}D</span><strong>${x ? percent(x.return) + "<small>" + percent(x.low) + " to " + percent(x.high) + "</small>" : "Unavailable"}</strong></div>`;
   })
   .join("")}
 <p class="dim">Low confidence. Ranges use the middle 80% of historical test errors and have no guaranteed coverage.</p><a class="link" href="#models">View validation ${icon("arrow-right", 15)}</a></section>
 <section class="panel padded"><h2>Risk & returns</h2>${metrics({ "Volatility · annualized": money(s.vol) + "%", "Beta vs Nifty 50": money(s.beta), ["Max drawdown · " + s.sessions + "D"]: percent(s.drawdown), "1 month": percent(s.month), "3 months": percent(s.quarter) })}
 <p class="dim">63 sessions for volatility and beta. ${s.priceBasis === "raw" ? "Unadjusted NSE history." : "Adjusted closes for returns."}</p><h3>Financial flags</h3>${s.adjustment ? `<a class="link" href="${esc(s.adjustment.source)}" rel="noopener" target="_blank">Daily move adjusted for ${esc(s.adjustment.reason)}</a>` : ""}${s.flags.length ? s.flags.map((x) => '<p class="warning">' + esc(x) + "</p>").join("") : '<p class="dim">No threshold triggered on the available fields.</p>'}</section>
 <section class="panel padded"><h2>DCF valuation</h2><p class="dim">Edit cash flow, growth and discount assumptions to compare three five-year scenarios.</p>${button("Run valuation " + icon("arrow-up-right", 16), "dcf")}</section>
 <section class="panel padded docs"><h2>Company documents</h2>${
   (f.documents || [])
     .slice(0, 5)
     .concat(
       (f.documents || [])
         .filter((d) => d.kind === "Earnings call")
         .slice(0, 4),
     )
     .map(
       (d) =>
         `<a target="_blank" rel="noopener" href="${esc(d.url)}">${esc(d.title)} ${icon("external-link", 14)}</a>`,
     )
     .join("") || '<p class="dim">No indexed links.</p>'
 }</section>
 </aside></div>`;
}
function dcfModal() {
  const m = detail.metrics;
  const fields = [
    ["cash", "Annual cash flow · ₹ Cr", m.fcf > 0 ? m.fcf : ""],
    ["shares", "Shares · crore", m.shares],
    ["growth", "Growth · %", 8],
    ["discount", "Discount rate · %", 12],
    ["terminal", "Terminal growth · %", 4],
    ["net_debt", "Net debt · ₹ Cr", ""],
  ];
  modal(
    modalHead("Discounted cash flow") +
      `<form id="dcf" class="editForm"><p class="dim">Illustrative assumptions. Use owner cash flow with cost of equity and zero debt adjustment, or firm cash flow with WACC and net debt. Check share count and cash flow against filings.</p>
 <div class="pairs">${fields.map(([k, n, v]) => `<label>${n}<input name="${k}" type="number" step="any" value="${v ?? ""}" required></label>`).join("")}</div><p class="dim">Bear and bull scenarios change annual growth by −4 and +4 percentage points.</p>${errBox()}<button class="primary">Calculate per share</button><div id="cases"></div></form>`,
  );
}
function methodology() {
  const r = data.report;
  modal(
    modalHead("Research methodology") +
      `<div class="explain">
 <h3>Price coverage</h3><p>500 <a href="https://www.niftyindices.com/IndexConstituent/ind_nifty500list.csv" target="_blank" rel="noopener">Nifty 500 constituents</a>. Research close ${fmtDate(data.date)} at 15:30 IST. NSE and Yahoo Finance supply historical series. Index cards show 63-session trends. Hover over prices for quote times. Watched charts can receive delayed quotes during trading. Full-universe intraday quotes require Upstox credentials. Charts, PDF reports and models use dated closes.</p>
 <h3>AI score</h3><p>The 30-session XGBoost rank percentile receives 90% weight. Sector-relative valuation, profitability and growth receive 5%. FinBERT headline tone receives 5%. We rescale when a component is unavailable. The two overlays have no historical backtest.</p>
 <h3>Testing</h3><p>${r.rows.toLocaleString()} training rows. Five expanding folds yielded an average rank correlation of ${r.spearman}. These scores have weak predictive evidence. Model forecasts are experimental. Read the <a href="#models">validation report</a> before using them.</p>
 <h3>Sentiment and sources</h3><p>FinBERT scores linked news and company disclosures. The index equals 50 plus half the difference in positive and negative percentage points. A reading of 60 or higher is bullish. At 40 or below it is bearish. Event returns compare the first close after the publication date with the close five sessions later. This does not establish causation. Filings, periods and publication dates can differ. Missing values remain blank.</p>
 <h3>Assistant</h3><p>${esc(data.engine)} · the assistant retrieves dated evidence. The local model may summarize or select passages. Direct calculations and missing evidence can return without generation. Only indexed documents can be searched in full. Check all conclusions against the source links.</p><a href="/download" download class="link">Download project ${icon("download", 16)}</a></div>`,
    "method",
  );
}
async function renderModels(seq) {
  page.innerHTML = '<div class="loading">Loading model evaluation…</div>';
  modelStats ??= await api("validation");
  if (seq !== requestId) return;
  const v = modelStats,
    b = v.backtest,
    names = Object.keys(b.series);
  page.innerHTML =
    heading("Models & backtests") +
    `<div class="side">
 <section class="panel padded"><div class="between"><h2>Walk-forward performance</h2>${select("curveType", "curve", { curve: "Equity · 100 start", drawdown: "Drawdown %" }, "Chart type")}</div>
 <div class="lineCanvas" id="validationChart"></div>
 <p class="dim">${fmtDate(b.dates[0])} – ${fmtDate(b.dates.at(-1))} · 20 equal-weight positions from the 300 most liquid eligible NSE names. Rebalanced every 28 sessions at the next close.</p></section>
 <section class="panel"><div class="panelhead"><h2>Strategy metrics</h2>${select("betaBench", "metrics", { metrics: "vs Nifty 500", metrics50: "vs Nifty 50" }, "Alpha and beta benchmark")}</div>
 <div id="strategyResults">${strategyTable()}</div>
 <p class="dim footNote">One-way assumptions in basis points · ${b.costs.brokerage} brokerage + ${b.costs.charges} transaction charges + ${b.costs.slippage} slippage. Alpha is annualized arithmetic excess after beta adjustment. Zero risk-free rate. Reference indices are price indices.</p></section>
 <section class="panel"><div class="panelhead"><h2>Model comparison</h2>${select("horizon", "30", { 7: "7 sessions", 30: "30 sessions", 90: "90 sessions" }, "Prediction horizon")}</div>
 <div id="comparison">${compareModels("30")}</div></section>
 <section class="panel padded"><h2>Interpretation</h2><p class="dim">Weak correlations and high forecast errors limit predictive use. We reconstruct historical eligibility using 21-session average turnover. The sample includes ${v.securities} securities across time. It does not recreate historical Nifty 500 membership. ${v.rawSeries.length} panel histories use unadjusted exchange prices. Delistings, ticker changes, splits and the mix of adjusted stock prices and price-only benchmarks can distort the results. The model excludes the current statements and news overlay. Overlapping targets reduce independence.</p></section></div>`;
  drawValidation();
}
function drawValidation() {
  const b = modelStats.backtest,
    k = $("#curveType").value;
  clearCharts();
  toolChart(
    "validationChart",
    b.dates,
    Object.fromEntries(Object.entries(b.series).map(([n, x]) => [n, x[k]])),
    k === "curve" ? "" : "%",
  );
}
function strategyTable(kind = "metrics") {
  const rows = Object.entries(modelStats.backtest.series);
  return grid(
    ["Strategy", ...Object.keys(rows[0][1][kind])],
    rows.map(([n, r]) => [
      n,
      ...Object.entries(r[kind]).map(([k, v]) =>
        figure(v, ["Sortino", "Sharpe", "Beta"].includes(k) ? "" : "%"),
      ),
    ]),
  );
}
function compareModels(h) {
  const v = modelStats.horizons[h];
  return (
    grid(
      ["Model", "MAE · pp", "RMSE · pp", "Direction", "Rank IC"],
      Object.entries(v.models).map(([n, x]) => [
        n,
        money(x.mae),
        money(x.rmse),
        figure(x.hit, "%"),
        x.ic?.toFixed(4) ?? "—",
      ]),
    ) +
    `<p class="dim footNote">${v.observations.toLocaleString()} out-of-sample predictions over ${v.dates} dates. Errors in percentage points. The ranker estimates ordering, so it has no return error.</p>
 <details class="padded"><summary>See fold boundaries</summary>${grid(
   ["Last training label", "First test", "Last test", "Rows", "Rank IC"],
   v.folds.map((f) => [
     f.lastLabel,
     f.first,
     f.last,
     f.rows,
     f.models.XGBRanker.ic?.toFixed(4),
   ]),
 )}</details>`
  );
}
async function renderPortfolio(seq) {
  page.innerHTML = heading("Portfolio");
  if (!user) {
    page.innerHTML += `<section class="panel empty portfolioEmpty">${icon("briefcase-business", 36)}<h2>Track your holdings</h2><p>Sign in to record purchases and sales, compare returns with the Nifty indices and explore your portfolio risk.</p><div class="ctrl">${button("Sign in", "signin", "primary")}${button("Create account", "signup")}</div></section>`;
    return;
  }
  book = await api("portfolio");
  if (seq !== requestId) return;
  const b = book;
  page.innerHTML += `<div class="side"><section class="between"><div class="dim">FIFO · Purchases and sales in INR</div>${button(icon("plus", 16) + " Add transaction", "trade", "primary")}</section>
 <div class="portTotals">${[
   ["Market value", b.value],
   ["Open cost basis", b.invested],
   ["Unrealised P&L", b.unrealised],
   ["Realised P&L", b.realised],
 ]
   .map(
     ([k, v], i) =>
       `<div class="panel padded"><span class="dim">${k}</span><h2 class="${i > 1 ? cn(v) : ""}">₹${money(v)}</h2></div>`,
   )
   .join("")}</div>
 <section class="panel"><div class="panelhead"><h2>Holdings</h2><span class="dim">${b.positions.length} stocks</span></div>
 ${
   b.positions.length
     ? grid(
         ["Stock", "Quantity", "Cost", "Price", "Value", "P&L", "Weight"],
         b.positions.map((p) => [
           `<a class="link" href="${urlFor(lookup[p.symbol])}">${esc(p.symbol)}</a>`,
           p.quantity,
           money(p.cost),
           money(p.price),
           money(p.value),
           `<span class="${cn(p.pnl)}">${money(p.pnl)}</span>`,
           figure((100 * p.value) / b.value, "%"),
         ]),
       )
     : '<div class="empty">Add a purchase to see your holdings.</div>'
 }
 </section>${b.comparison.length > 1 ? '<section class="panel padded"><h2>Cash-flow matched P&L · ₹</h2><div id="portfolioChart" class="lineCanvas"></div><p class="dim">The benchmark buys and sells the same rupee amounts on each trade date. Closing history only. Dividends, splits and taxes are not applied automatically.</p></section>' : b.history.length ? '<p class="dim">A comparison needs at least two sessions, with every trade inside the benchmark history.</p>' : ""}
 ${
   b.positions.length
     ? `<div class="twoCols"><section class="panel padded"><h2>Sector allocation</h2>
 ${Object.entries(b.sectors)
   .map(
     ([k, v]) =>
       `<div class="sectorBar"><div class="between"><span>${esc(k)}</span><strong>${figure((v / b.value) * 100, "%")}</strong></div><div class="bar"><i style="width:${(v / b.value) * 100}%"></i></div></div>`,
   )
   .join("")}</section>
 <section class="panel padded"><h2>Stress test</h2><p class="dim">Apply a hypothetical price shock to current holdings.</p><div class="between stress">${select("stressSector", "", { "": "All holdings", ...Object.fromEntries(Object.keys(b.sectors).map((k) => [k, k])) }, "Stress sector")}<strong id="shockPct">−20%</strong></div><input type="range" min="-60" max="60" id="shock" value="-20" aria-label="Hypothetical price shock"><div id="shocked"></div></section></div>
 ${
   b.stats
     ? `<section class="panel"><div class="panelhead"><h2>Risk & diversification</h2><span class="dim">${b.stats.n} common sessions</span></div>
 <p class="dim footNote">Annualized volatility ${figure(b.stats.vol, "%")} · Beta ${money(b.stats.beta)} vs Nifty 50. The minimum-variance weights use historical covariance with no short positions. They ignore trading costs.</p>
 ${grid(
   [
     "Ticker",
     "Current",
     "Min variance",
     ...b.positions.map((p) => esc(p.symbol)),
   ],
   b.positions.map((p, i) => [
     esc(p.symbol),
     figure((p.value / b.value) * 100, "%"),
     figure(b.stats.allocation?.[i], "%"),
     ...b.stats.correlation[i].map((n) =>
       n == null
         ? "—"
         : `<span class="corr" style="background:${n > 0 ? "#15bc91" : "#df5268"}${Math.round(
             Math.abs(n) * 140,
           )
             .toString(16)
             .padStart(2, "0")}">${n.toFixed(2)}</span>`,
     ),
   ]),
 )}
 </section>`
     : '<p class="dim">Risk analysis needs at least 25 common trading days and at most 60 holdings.</p>'
 }`
     : ""
 }
 ${
   b.history.length
     ? `<section class="panel"><div class="panelhead"><h2>Transaction history</h2></div>${grid(
         ["Date", "Stock", "Side", "Quantity", "Price", "Charges"],
         b.history
           .slice()
           .reverse()
           .map((r) => [
             r.trade_date,
             esc(r.ticker),
             r.side,
             r.quantity,
             money(r.price_paise / 100),
             money(r.fees_paise / 100),
           ]),
       )}</section>`
     : ""
 }</div>`;
  if ($("#portfolioChart"))
    toolChart(
      "portfolioChart",
      b.comparison.map((x) => x[0]),
      Object.fromEntries(
        ["Portfolio", "Nifty 50", "Nifty 500"].map((k, i) => [
          k,
          b.comparison.map((row) => row[i + 1]),
        ]),
      ),
      "",
    );
  if ($("#shock")) stress();
}
function stress() {
  const b = book,
    shock = Number($("#shock").value);
  $("#shockPct").textContent = shock + "%";
  const loss = ((b.sectors[$("#stressSector").value] ?? b.value) * shock) / 100;
  $("#shocked").innerHTML = metrics({
    Change: "₹" + money(loss),
    "Stressed value": "₹" + money(b.value + loss),
  });
}
function trade() {
  modal(
    modalHead("Add transaction") +
      `<form id="trade" class="editForm">
 <label>NSE symbol<input list="codes" name="ticker" placeholder="e.g. TCS" required autocomplete="off"><datalist id="codes">${stocks.map((s) => `<option value="${esc(s.symbol)}">${esc(s.company)}</option>`).join("")}</datalist></label>
 <div class="pairs"><label>Type<select name="side"><option>BUY</option><option>SELL</option></select></label><label>Trading date<input type="date" name="trade_date" value="${data.date}" max="${data.date}" required></label>
 <label>Shares<input name="quantity" type="number" step="1" min="1" required></label><label>Price in ₹<input name="price" type="number" min=".01" step=".01" required></label></div>
 <label>Fees in ₹<input name="fees" type="number" min="0" step=".01" value="0" required></label><p class="dim">Records a transaction for analysis only. Use the split-adjusted quantity and price for historical trades. Review entries before saving.</p>
 ${errBox()}<button class="primary">Save transaction</button></form>`,
    "filterModal",
  );
}
const more = {
  indices: allIndices,
  gainers: () => {
    moverSide = 1;
    $("#movers").innerHTML = movers();
  },
  losers: () => {
    moverSide = -1;
    $("#movers").innerHTML = movers();
  },
  candles: () => {
    candle = !candle;
    redrawStock();
  },
  switchstock: () => {
    searchModal();
    dialog.classList.add("switcher");
  },
  signin: () => login(),
  signup: () => login(true),
  logout: async () => {
    await sync;
    await send("auth/logout", {});
    await initWorkspace();
    chat = [];
    book = null;
    views.screener = emptyFilters();
    route();
  },
  trade,
  dcf: dcfModal,
  clearScreen: reset,
  direction: () => {
    views.screener.dir *= -1;
    views.screener.p = 1;
    updateTable();
  },
  saveScreen: () =>
    modal(
      modalHead("Save screener") +
        `<form class="editForm" id="saveFilter"><label>Screen name<input name="title" required maxlength="50"></label>${errBox()}<button class="primary">Save</button>${Object.keys(
          screens,
        )
          .map(
            (n) =>
              `<div class="between">${esc(n)}<button type="button" data-remove="${esc(n)}" class="link">Remove</button></div>`,
          )
          .join("")}</form>`,
      "filterModal",
    ),
};
document.addEventListener("click", (e) => {
  const el = e.target.closest("button,a");
  if (!el) return;
  const d = el.dataset;
  if (d.more) Promise.resolve(more[d.more]()).catch(msg);
  if (d.bars) {
    stockWindow = +d.bars;
    redrawStock();
  }
  if (d.preset) {
    views.screener = { ...emptyFilters(), criteria: presets[d.preset] };
    updateTable();
    advancedFilters();
  }
  if (d.remove) {
    delete screens[d.remove];
    savePrefs();
    updateTable();
    more.saveScreen();
  }
  if (d.sector) {
    views.screener = { ...emptyFilters(), sector: d.sector };
    location.hash = "screener";
  }
});
document.addEventListener(
  "click",
  (e) => {
    const el = e.target.closest(".switcher .searchResult");
    if (el) {
      e.preventDefault();
      e.stopImmediatePropagation();
      dialog.close();
      clearCharts();
      loadChart(decodeURIComponent(el.hash.split("/")[1]), ++requestId);
    }
  },
  true,
);
document.addEventListener("input", (e) => {
  if (e.target.id === "shock") stress();
});
document.addEventListener("change", (e) => {
  const t = e.target;
  if (t.id === "stressSector") stress();
  if (t.id === "overlay") {
    overlay = t.value;
    redrawStock();
  }
  if (t.id === "lower") {
    lower = t.value;
    redrawStock();
  }
  if (t.id === "horizon") $("#comparison").innerHTML = compareModels(t.value);
  if (t.id === "curveType") drawValidation();
  if (t.id === "betaBench")
    $("#strategyResults").innerHTML = strategyTable(t.value);
  if (t.id === "statementType")
    $("#statementTable").innerHTML = statements(t.value);
  if (t.id === "sortBy") {
    Object.assign(views.screener, { p: 1, sort: t.value, dir: -1 });
    updateTable();
  }
  if (t.id === "savedScreens" && t.value) {
    views.screener = {
      ...emptyFilters(),
      ...screens[t.value],
      criteria: JSON.parse(screens[t.value].criteria || "{}"),
      p: 1,
    };
    updateTable();
    message("Screen applied");
  }
});
document.addEventListener("submit", async (e) => {
  const form = e.target,
    k = form.id;
  if (!["saveFilter", "trade", "login", "dcf"].includes(k)) return;
  e.preventDefault();
  const v = Object.fromEntries(new FormData(form));
  const b = $("button.primary", form);
  b.disabled = true;
  $(".formError", form).textContent = "";
  try {
    if (k === "login") {
      await send("auth/" + form.dataset.mode, v);
      await initWorkspace();
      dialog.close();
      chat = [];
      await route();
      message("Signed in as " + user);
    }
    if (k === "trade") {
      v.ticker = v.ticker.trim().toUpperCase();
      await send("trades", v);
      dialog.close();
      await route();
      message("Transaction saved");
    }
    if (k === "saveFilter") {
      const name = v.title.trim();
      if (!name || ["__proto__", "constructor", "prototype"].includes(name))
        throw Error("Choose a valid screen name.");
      screens[name] = {
        ...views.screener,
        criteria: JSON.stringify(views.screener.criteria),
      };
      savePrefs();
      dialog.close();
      updateTable();
      message("Screen saved");
    }
    if (k === "dcf") {
      const r = await send("dcf", v);
      $("#cases").innerHTML = grid(
        ["Case", "PV of flows", "PV terminal", "₹ / share"],
        Object.entries(r).map(([name, obj]) => [
          name,
          money(obj.pv),
          money(obj.terminalPV),
          money(obj.value),
        ]),
      );
      dialog.scrollTop = dialog.scrollHeight;
    }
  } catch (err) {
    msg(err);
  } finally {
    b.disabled = false;
  }
});
setInterval(async () => {
  if (!data || document.hidden || dialog.open) return;
  try {
    const got = await api("quotes");
    data.feed = got;
    applyTicks();
    headlines = null;
    if ($(".status")) $(".status").outerHTML = status();
    if ($("#notices")) $("#notices").innerHTML = quoteNotice();
    if (tab === "dashboard") {
      if ($(".indices")) $(".indices").outerHTML = indices();
      $("#movers").innerHTML = movers();
      if (!document.activeElement.closest(".rankPanel")) updateTable();
    }
    if (activeStock && $("#terminalChart") && got.stocks[activeStock.symbol]) {
      const q = got.stocks[activeStock.symbol];
      $(".chartPrice").innerHTML =
        "<strong>₹" + money(q.price) + "</strong>" + move(q.pct);
      $(".chartNote span").textContent = currentStamp(activeStock);
    }
    if (
      ["screener", "watchlist"].includes(tab) &&
      !document.activeElement.closest(".rankPanel")
    )
      updateTable();
  } catch {
    if ($(".status"))
      $(".status").textContent =
        "Quote refresh unavailable · " + fmtDate(data.date);
  }
}, 60000);
load().catch((e) => {
  console.error(e);
  fail();
});
