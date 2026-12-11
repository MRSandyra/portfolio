"use strict";

const DEMO_REPORT = {
  schema_version: 1,
  report_type: "analysis",
  report_id: "demo-portfolio-001",
  generated_at: "2026-11-27T07:32:00+00:00",
  disclaimer: "Educational and exploratory research only. Not financial advice.",
  methodology: {
    status: "exploratory_uncalibrated",
    backtested: false,
    component_weights: { sentiment: 0.2, fundamental: 0.5, technical: 0.3 },
    missing_data: "Unavailable components are excluded and coverage is reported."
  },
  sources: [
    { name: "IndoPremier", url: "https://www.indopremier.com/", retrieved_at: "2026-11-27T07:29:10+00:00", from_cache: false },
    { name: "Yahoo Finance", url: "https://finance.yahoo.com/", retrieved_at: "2026-11-27T07:31:42+00:00", from_cache: true }
  ],
  failures: [
    { stage: "sentiment", ticker: "TLKM", error_code: "unsupported_language_model", error: "Indonesian sentiment remains unassessed without a validated provider." }
  ],
  articles: [
    { title: "Data demo: ekspansi kredit BBCA tetap solid", tickers: ["BBCA"], sentiment_by_ticker: { BBCA: { label: "UNASSESSED", supported: false } } },
    { title: "Data demo: TLKM melanjutkan belanja infrastruktur", tickers: ["TLKM"], sentiment_by_ticker: { TLKM: { label: "UNASSESSED", supported: false } } },
    { title: "Data demo: BMRI mencatat pertumbuhan penyaluran kredit", tickers: ["BMRI"], sentiment_by_ticker: { BMRI: { label: "UNASSESSED", supported: false } } }
  ],
  stocks: {
    BBCA: demoStock("Bank Central Asia", 4.18, "positive exploratory range", 1, 8, 4.3, 4.0, { pe_ratio: 18.4, pb_ratio: 4.2, roe: 0.248, debt_to_equity: 0.42, earnings_growth: 0.126 }, { ma_trend: "BULLISH", rsi: 58.2, macd_signal: "BULLISH", price_position: 0.63, price_change_1d: 0.011 }),
    TLKM: demoStock("Telkom Indonesia", 3.72, "positive exploratory range", 0.8, 6, 3.8, 3.6, { pe_ratio: 15.2, pb_ratio: 2.4, roe: 0.174, debt_to_equity: 0.65, earnings_growth: 0.072 }, { ma_trend: "NEUTRAL", rsi: 49.8, macd_signal: "BULLISH", price_position: 0.48, price_change_1d: -0.004 }),
    BMRI: demoStock("Bank Mandiri", 3.64, "mixed exploratory range", 1, 5, 4.1, 2.88, { pe_ratio: 11.7, pb_ratio: 2.1, roe: 0.216, debt_to_equity: 0.58, earnings_growth: 0.113 }, { ma_trend: "BEARISH", rsi: 44.3, macd_signal: "NEUTRAL", price_position: 0.41, price_change_1d: -0.008 }),
    ASII: demoStock("Astra International", 3.21, "mixed exploratory range", 0.8, 4, 3.5, 2.73, { pe_ratio: 9.8, pb_ratio: 1.4, roe: 0.132, debt_to_equity: 0.76, earnings_growth: 0.038 }, { ma_trend: "NEUTRAL", rsi: 52.1, macd_signal: "BEARISH", price_position: 0.55, price_change_1d: 0.003 }),
    UNVR: demoStock("Unilever Indonesia", 2.48, "negative exploratory range", 0.8, 3, 2.2, 2.95, { pe_ratio: 29.6, pb_ratio: 6.8, roe: 0.31, debt_to_equity: 1.84, earnings_growth: -0.082 }, { ma_trend: "BEARISH", rsi: 37.6, macd_signal: "NEUTRAL", price_position: 0.26, price_change_1d: -0.014 })
  },
  ticker_universe: { market: "IDX", as_of: "2026-11-22", coverage: "curated_subset", active_symbol_count: 43, warnings: ["Demo data is synthetic and exists only to demonstrate the dashboard."] }
};

function demoStock(company, score, label, coverage, articles, fundamental, technical, fundamentalData, technicalData) {
  return {
    company,
    article_count: articles,
    sentiment: { score: null, label: "unavailable", reasons: ["No validated Indonesian sentiment observations"], available_inputs: 0 },
    fundamental: { rating: { score: fundamental, label: rangeFromScore(fundamental), reasons: fundamentalReasons(fundamentalData), available_inputs: 5 }, data: fundamentalData, source: { name: "Yahoo Finance", url: "https://finance.yahoo.com/" }, error: null, from_cache: true },
    technical: { rating: { score: technical, label: rangeFromScore(technical), reasons: technicalReasons(technicalData), available_inputs: 5 }, data: technicalData, source: { name: "Yahoo Finance", url: "https://finance.yahoo.com/" }, error: null, from_cache: true },
    exploratory_indicator: { score, label, coverage, components: { sentiment: null, fundamental, technical }, calibration: "not_backtested_or_calibrated" }
  };
}

function fundamentalReasons(data) {
  const reasons = [];
  if (data.pe_ratio < 10) reasons.push(`P/E di bawah ambang heuristik (${data.pe_ratio.toFixed(1)}×)`);
  if (data.pe_ratio > 25) reasons.push(`P/E di atas ambang heuristik (${data.pe_ratio.toFixed(1)}×)`);
  if (data.roe > 0.15) reasons.push(`ROE di atas ambang heuristik (${formatPercent(data.roe)})`);
  if (data.earnings_growth > 0.1) reasons.push(`Pertumbuhan laba di atas ambang heuristik (${formatPercent(data.earnings_growth)})`);
  if (data.earnings_growth < -0.05) reasons.push(`Pertumbuhan laba negatif (${formatPercent(data.earnings_growth)})`);
  return reasons.length ? reasons : ["Metrik tersedia tanpa pemicu heuristik yang dominan"];
}

function technicalReasons(data) {
  const reasons = [`Tren moving average: ${data.ma_trend.toLowerCase()}`, `RSI ${data.rsi.toFixed(1)}`, `Sinyal MACD: ${data.macd_signal.toLowerCase()}`];
  return reasons;
}

function rangeFromScore(score) {
  if (score == null) return "unavailable";
  if (score >= 4.2) return "upper exploratory range";
  if (score >= 3.7) return "positive exploratory range";
  if (score >= 3) return "mixed exploratory range";
  if (score >= 2.3) return "negative exploratory range";
  return "lower exploratory range";
}

const state = { report: DEMO_REPORT, selectedTicker: "BBCA", filter: "all", search: "", sort: "score-desc", isDemo: true, component: "fundamental" };
const dom = {};

document.addEventListener("DOMContentLoaded", () => {
  cacheDom();
  bindEvents();
  renderAll();
});

function cacheDom() {
  ["report-status","report-title","report-subtitle","data-badge","universe-badge","report-file","ticker-search","sort-stocks","ticker-rows","empty-state","reset-filters","result-summary","selected-ticker","selected-company","selected-score","selected-label","selected-coverage","article-count","component-tabs","component-detail","detail-loading","source-count","source-list","failure-count","failure-list","weight-sentiment","weight-fundamental","weight-technical","toast"].forEach(id => { dom[toCamel(id)] = document.getElementById(id); });
  dom.filterOptions = [...document.querySelectorAll(".filter-option")];
  dom.counts = { all: document.getElementById("count-all"), full: document.getElementById("count-full"), partial: document.getElementById("count-partial"), attention: document.getElementById("count-attention") };
  dom.detailContent = document.querySelector(".detail-content");
  dom.reportCopy = document.querySelector(".report-band-copy");
}

function bindEvents() {
  dom.reportFile.addEventListener("change", importReport);
  dom.tickerSearch.addEventListener("input", event => { state.search = event.target.value.trim().toLowerCase(); renderStocks(); });
  dom.sortStocks.addEventListener("change", event => { state.sort = event.target.value; renderStocks(); });
  dom.filterOptions.forEach(button => button.addEventListener("click", () => setFilter(button.dataset.filter)));
  dom.resetFilters.addEventListener("click", () => { state.search = ""; dom.tickerSearch.value = ""; setFilter("all"); });
  dom.tickerRows.addEventListener("click", event => { const row = event.target.closest("tr[data-ticker]"); if (row) selectTicker(row.dataset.ticker); });
  dom.tickerRows.addEventListener("keydown", event => { const row = event.target.closest("tr[data-ticker]"); if (row && (event.key === "Enter" || event.key === " ")) { event.preventDefault(); selectTicker(row.dataset.ticker); } });
  dom.componentTabs.addEventListener("click", event => { const tab = event.target.closest("button[data-component]"); if (tab) selectComponent(tab.dataset.component); });
}

async function importReport(event) {
  const file = event.target.files?.[0];
  if (!file) return;
  setLoading(true);
  setReportBand("loading", "Membaca laporan…", `${file.name} sedang diperiksa sebelum ditampilkan.`);
  try {
    const parsed = JSON.parse(await file.text());
    validateReport(parsed);
    state.report = parsed;
    state.isDemo = false;
    state.selectedTicker = Object.keys(parsed.stocks)[0] || null;
    state.filter = "all";
    state.search = "";
    state.component = "fundamental";
    dom.tickerSearch.value = "";
    updateFilterButtons();
    renderAll();
    showToast(`Laporan ${file.name} berhasil dimuat.`);
  } catch (error) {
    setReportBand("error", "Laporan tidak dapat dibuka", `${error.message} Pilih file JSON analisis yang dihasilkan IndoStock Analyzer.`);
    showToast("Impor gagal. Data sebelumnya tetap ditampilkan.");
  } finally {
    setLoading(false);
    event.target.value = "";
  }
}

function validateReport(report) {
  if (!report || typeof report !== "object") throw new Error("Isi file bukan objek JSON.");
  if (report.report_type !== "analysis" || report.schema_version !== 1) throw new Error("Skema laporan tidak didukung.");
  if (!report.stocks || typeof report.stocks !== "object" || Array.isArray(report.stocks)) throw new Error("Bagian stocks tidak ditemukan.");
  if (!report.methodology || typeof report.methodology !== "object") throw new Error("Status metodologi tidak ditemukan.");
}

function renderAll() {
  renderReportBand();
  renderCounts();
  renderStocks();
  renderDetail(false);
  renderEvidence();
  renderMethodology();
}

function renderReportBand() {
  const report = state.report;
  const stocks = Object.keys(report.stocks || {});
  const failures = Array.isArray(report.failures) ? report.failures : [];
  const date = formatDate(report.generated_at);
  dom.reportStatus.classList.remove("is-error","is-loading");
  dom.reportTitle.textContent = state.isDemo ? "Laporan demo aktif" : "Laporan analisis aktif";
  const universe = universeSummary();
  dom.reportSubtitle.textContent = `${stocks.length} ticker di laporan · ${universe.count == null ? "snapshot semesta tidak dicantumkan" : `${universe.count} simbol aktif di snapshot`} · ${failures.length} kegagalan · diperbarui ${date}`;
  dom.dataBadge.textContent = state.isDemo ? "Data sintetis" : "Laporan lokal";
  dom.universeBadge.textContent = universe.count == null
    ? "Snapshot semesta · tidak dicantumkan"
    : `Snapshot semesta · ${universe.count} simbol aktif · ${universe.coverage === "complete" ? "cakupan lengkap" : "subset kurasi"}`;
}

function setReportBand(kind, title, subtitle) {
  dom.reportStatus.classList.toggle("is-error", kind === "error");
  dom.reportStatus.classList.toggle("is-loading", kind === "loading");
  animateFlap(dom.reportCopy, () => { dom.reportTitle.textContent = title; dom.reportSubtitle.textContent = subtitle; });
}

function renderCounts() {
  const stocks = stockEntries();
  const attention = attentionTickers();
  const counts = {
    all: stocks.length,
    full: stocks.filter(([, stock]) => coverageOf(stock) >= 0.999).length,
    partial: stocks.filter(([, stock]) => coverageOf(stock) > 0 && coverageOf(stock) < 0.999).length,
    attention: stocks.filter(([ticker, stock]) => attention.has(ticker) || scoreOf(stock) == null || coverageOf(stock) === 0).length
  };
  Object.entries(counts).forEach(([key, value]) => { dom.counts[key].textContent = value; });
}

function renderStocks() {
  let entries = stockEntries().filter(([ticker, stock]) => {
    const coverage = coverageOf(stock);
    const matchesSearch = !state.search || ticker.toLowerCase().includes(state.search) || companyOf(ticker, stock).toLowerCase().includes(state.search);
    if (!matchesSearch) return false;
    if (state.filter === "full") return coverage >= 0.999;
    if (state.filter === "partial") return coverage > 0 && coverage < 0.999;
    if (state.filter === "attention") return attentionTickers().has(ticker) || scoreOf(stock) == null || coverage === 0;
    return true;
  });
  entries.sort(sortStocks);
  dom.tickerRows.replaceChildren(...entries.map(([ticker, stock]) => makeStockRow(ticker, stock)));
  dom.emptyState.hidden = entries.length > 0;
  dom.resultSummary.textContent = entries.length ? `${entries.length} ticker pada rute ini. Pilih satu untuk membuka detail.` : "Tidak ada ticker yang cocok dengan filter.";
  if (entries.length && !entries.some(([ticker]) => ticker === state.selectedTicker)) selectTicker(entries[0][0], false);
}

function makeStockRow(ticker, stock) {
  const indicator = stock.exploratory_indicator || {};
  const coverage = coverageOf(stock);
  const row = document.createElement("tr");
  row.dataset.ticker = ticker;
  row.tabIndex = 0;
  row.classList.toggle("is-selected", ticker === state.selectedTicker);
  row.setAttribute("aria-selected", ticker === state.selectedTicker ? "true" : "false");
  row.innerHTML = `<td><div class="ticker-cell"><span><strong class="ticker-code">${escapeHtml(ticker)}</strong><span class="ticker-name">${escapeHtml(companyOf(ticker, stock))}</span></span></div></td><td><span class="table-score${scoreOf(stock) == null ? " is-empty" : ""}">${formatScore(scoreOf(stock))}</span></td><td><span class="range-label">${escapeHtml(translateLabel(indicator.label))}</span></td><td><span class="coverage-value">${formatPercent(coverage)}</span><span class="coverage-state">${coverageState(coverage)}</span></td><td><button class="row-action" type="button" aria-label="Buka detail ${escapeHtml(ticker)}"><svg aria-hidden="true"><use href="#icon-arrow-right"></use></svg></button></td>`;
  return row;
}

function selectTicker(ticker, animate = true) {
  if (!state.report.stocks?.[ticker]) return;
  const update = () => {
    state.selectedTicker = ticker;
    state.component = preferredComponent(state.report.stocks[ticker]);
    [...dom.tickerRows.querySelectorAll("tr")].forEach(row => { const selected = row.dataset.ticker === ticker; row.classList.toggle("is-selected", selected); row.setAttribute("aria-selected", selected ? "true" : "false"); });
    renderDetail(false);
  };
  const updateBand = () => renderTickerBand(ticker);
  if (animate) {
    animateFlap(dom.detailContent, update);
    animateFlap(dom.reportCopy, updateBand);
  } else {
    update();
    updateBand();
  }
}

function renderTickerBand(ticker) {
  const stock = state.report.stocks?.[ticker];
  if (!stock) return;
  const total = Object.keys(state.report.stocks || {}).length;
  const failures = Array.isArray(state.report.failures) ? state.report.failures.length : 0;
  dom.reportTitle.textContent = `${ticker} menuju jalur bukti`;
  const universe = universeSummary();
  const snapshot = universe.count == null ? "snapshot tidak dicantumkan" : `${universe.count} simbol di snapshot`;
  dom.reportSubtitle.textContent = `${state.isDemo ? "Laporan demo" : "Laporan lokal"} · ${total} ticker di laporan · ${snapshot} · ${failures} kegagalan · cakupan ${formatPercent(coverageOf(stock))}`;
}

function renderDetail() {
  const ticker = state.selectedTicker;
  const stock = ticker ? state.report.stocks?.[ticker] : null;
  if (!stock) {
    dom.selectedTicker.textContent = "—";
    dom.selectedCompany.textContent = "Tidak ada ticker untuk ditampilkan";
    dom.selectedScore.textContent = "—";
    dom.selectedLabel.textContent = "Impor laporan lain atau ubah filter.";
    dom.selectedCoverage.textContent = "—";
    dom.articleCount.textContent = "0 artikel";
    dom.componentTabs.replaceChildren();
    dom.componentDetail.replaceChildren();
    return;
  }
  const indicator = stock.exploratory_indicator || {};
  dom.selectedTicker.textContent = ticker;
  dom.selectedCompany.textContent = companyOf(ticker, stock);
  dom.selectedScore.textContent = formatScore(scoreOf(stock));
  dom.selectedLabel.textContent = `${translateLabel(indicator.label)} · ${translateCalibration(indicator.calibration)}`;
  dom.selectedCoverage.textContent = formatPercent(coverageOf(stock));
  dom.articleCount.textContent = `${Number(stock.article_count || 0)} artikel`;
  renderComponentTabs(stock);
  renderComponentDetail(stock, state.component);
}

function renderComponentTabs(stock) {
  const components = componentRecords(stock);
  dom.componentTabs.replaceChildren(...components.map(component => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "checkpoint";
    button.dataset.component = component.key;
    button.id = `tab-${component.key}`;
    button.setAttribute("role", "tab");
    button.setAttribute("aria-controls", "component-detail");
    button.setAttribute("aria-selected", component.key === state.component ? "true" : "false");
    button.innerHTML = `<span class="checkpoint-code">${component.code}</span><span><span class="checkpoint-label">${component.label}</span><span class="checkpoint-status">${escapeHtml(component.status)}</span></span><span class="checkpoint-value">${formatScore(component.score)}</span>`;
    return button;
  }));
}

function selectComponent(component) {
  state.component = component;
  const stock = state.report.stocks?.[state.selectedTicker];
  if (!stock) return;
  [...dom.componentTabs.querySelectorAll("[role=tab]")].forEach(tab => tab.setAttribute("aria-selected", tab.dataset.component === component ? "true" : "false"));
  renderComponentDetail(stock, component);
}

function renderComponentDetail(stock, key) {
  const record = componentRecords(stock).find(item => item.key === key) || componentRecords(stock)[0];
  dom.componentDetail.setAttribute("aria-labelledby", `tab-${record.key}`);
  dom.componentDetail.replaceChildren();
  const heading = document.createElement("h4");
  heading.textContent = record.score == null ? `${record.label} belum tersedia` : `${record.label}: ${translateLabel(record.rating?.label)}`;
  dom.componentDetail.append(heading);
  const metrics = metricsFor(record.key, record.data);
  if (metrics.length) {
    const grid = document.createElement("div");
    grid.className = "metric-grid";
    metrics.forEach(([label, value]) => { const item = document.createElement("div"); item.className = "metric"; const name = document.createElement("span"); name.textContent = label; const output = document.createElement("strong"); output.textContent = value; item.append(name, output); grid.append(item); });
    dom.componentDetail.append(grid);
  }
  const reasons = Array.isArray(record.rating?.reasons) ? record.rating.reasons : [];
  if (reasons.length) {
    const list = document.createElement("ul");
    reasons.slice(0, 4).forEach(reason => { const item = document.createElement("li"); item.textContent = translateReason(reason); list.append(item); });
    dom.componentDetail.append(list);
  }
}

function renderEvidence() {
  const sources = uniqueSources();
  const failures = Array.isArray(state.report.failures) ? state.report.failures : [];
  dom.sourceCount.textContent = `${sources.length} sumber`;
  dom.failureCount.textContent = `${failures.length} kegagalan`;
  if (!sources.length) dom.sourceList.innerHTML = `<p class="empty-inline">Laporan ini tidak mencantumkan sumber.</p>`;
  else dom.sourceList.replaceChildren(...sources.map(makeSourceItem));
  if (!failures.length) dom.failureList.innerHTML = `<p class="empty-inline">Tidak ada kegagalan sumber yang tercatat.</p>`;
  else dom.failureList.replaceChildren(...failures.map(makeFailureItem));
}

function makeSourceItem(source) {
  const item = document.createElement("article");
  item.className = "source-item";
  const safeUrl = safeHttpUrl(source.url);
  item.innerHTML = `<span class="item-icon"><svg aria-hidden="true"><use href="#icon-source"></use></svg></span><div><strong>${escapeHtml(source.name || "Sumber tanpa nama")}</strong><p>${escapeHtml(source.retrieved_at ? `Diambil ${formatDate(source.retrieved_at)}` : "Waktu pengambilan tidak dicantumkan")}${source.from_cache ? " · dari cache" : ""}</p></div>${safeUrl ? `<a href="${escapeHtml(safeUrl)}" target="_blank" rel="noreferrer" aria-label="Buka sumber ${escapeHtml(source.name || "")}"><svg aria-hidden="true"><use href="#icon-external"></use></svg></a>` : ""}`;
  return item;
}

function makeFailureItem(failure) {
  const item = document.createElement("article");
  item.className = "failure-item";
  item.innerHTML = `<span class="item-icon"><svg aria-hidden="true"><use href="#icon-warning"></use></svg></span><div><strong>${escapeHtml(failure.ticker ? `${failure.ticker} · ${failure.stage || "data"}` : failure.stage || "Sumber data")}</strong><p>${escapeHtml(failure.error_code || "unknown_error")} · ${escapeHtml(failure.error || "Tidak ada detail tambahan")}</p></div>`;
  return item;
}

function renderMethodology() {
  const weights = state.report.methodology?.component_weights || {};
  dom.weightSentiment.textContent = formatPercent(Number(weights.sentiment ?? 0.2));
  dom.weightFundamental.textContent = formatPercent(Number(weights.fundamental ?? 0.5));
  dom.weightTechnical.textContent = formatPercent(Number(weights.technical ?? 0.3));
}

function componentRecords(stock) {
  const indicatorComponents = stock.exploratory_indicator?.components || {};
  return [
    { key: "sentiment", code: "S", label: "Sentimen", score: numberOrNull(stock.sentiment?.score ?? indicatorComponents.sentiment), rating: stock.sentiment || {}, data: null, status: stock.sentiment?.score == null ? "Belum dinilai" : "Tersedia" },
    { key: "fundamental", code: "F", label: "Fundamental", score: numberOrNull(stock.fundamental?.rating?.score ?? indicatorComponents.fundamental), rating: stock.fundamental?.rating || {}, data: stock.fundamental?.data || null, status: componentStatus(stock.fundamental) },
    { key: "technical", code: "T", label: "Teknikal", score: numberOrNull(stock.technical?.rating?.score ?? indicatorComponents.technical), rating: stock.technical?.rating || {}, data: stock.technical?.data || null, status: componentStatus(stock.technical) }
  ];
}

function preferredComponent(stock) { return componentRecords(stock).find(item => item.score != null)?.key || "sentiment"; }
function componentStatus(component) { if (component?.error) return "Gagal dimuat"; if (component?.rating?.score == null) return "Tidak tersedia"; return component.from_cache ? "Tersedia · cache" : "Tersedia"; }
function metricsFor(key, data) {
  if (!data || typeof data !== "object") return [];
  if (key === "fundamental") return [["P/E", formatMultiple(data.pe_ratio)], ["P/B", formatMultiple(data.pb_ratio)], ["ROE", formatPercentOrDash(data.roe)], ["Debt / equity", formatNumber(data.debt_to_equity)], ["Pertumbuhan laba", formatPercentOrDash(data.earnings_growth)]].filter(([,value]) => value !== "—");
  if (key === "technical") return [["MA trend", valueOrDash(data.ma_trend)], ["RSI", formatNumber(data.rsi)], ["MACD", valueOrDash(data.macd_signal)], ["Posisi harga", formatPercentOrDash(data.price_position)], ["Perubahan 1 hari", formatPercentOrDash(data.price_change_1d)]].filter(([,value]) => value !== "—");
  return [];
}

function uniqueSources() {
  const collected = [...(Array.isArray(state.report.sources) ? state.report.sources : [])];
  stockEntries().forEach(([, stock]) => [stock.fundamental?.source, stock.technical?.source].forEach(source => { if (source?.name) collected.push(source); }));
  const map = new Map();
  collected.forEach(source => { const key = `${source.name || ""}|${source.url || ""}`; if (!map.has(key)) map.set(key, source); });
  return [...map.values()];
}

function setFilter(filter) { state.filter = filter; updateFilterButtons(); renderStocks(); }
function updateFilterButtons() { dom.filterOptions.forEach(button => { const active = button.dataset.filter === state.filter; button.classList.toggle("is-active", active); button.setAttribute("aria-pressed", active ? "true" : "false"); }); }
function setLoading(loading) { dom.detailLoading.hidden = !loading; dom.detailLoading.setAttribute("aria-hidden", loading ? "false" : "true"); }
function stockEntries() { return Object.entries(state.report.stocks || {}); }
function universeSummary() {
  const universe = state.report.ticker_universe || {};
  const count = Number.isInteger(universe.active_symbol_count) && universe.active_symbol_count >= 0 ? universe.active_symbol_count : null;
  return { count, coverage: universe.coverage || universe.coverage_level || null };
}
function attentionTickers() { return new Set((state.report.failures || []).map(item => item.ticker).filter(Boolean)); }
function scoreOf(stock) { return numberOrNull(stock?.exploratory_indicator?.score); }
function coverageOf(stock) { return Math.max(0, Math.min(1, Number(stock?.exploratory_indicator?.coverage) || 0)); }
function companyOf(ticker, stock) { return String(stock?.company || stock?.name || ticker); }
function sortStocks(a, b) { if (state.sort === "score-asc") return nullLast(scoreOf(a[1]), scoreOf(b[1]), 1); if (state.sort === "coverage-desc") return coverageOf(b[1]) - coverageOf(a[1]) || a[0].localeCompare(b[0]); if (state.sort === "ticker-asc") return a[0].localeCompare(b[0]); return nullLast(scoreOf(a[1]), scoreOf(b[1]), -1); }
function nullLast(a, b, direction) { if (a == null) return 1; if (b == null) return -1; return (a - b) * direction; }
function numberOrNull(value) { const number = Number(value); return value == null || !Number.isFinite(number) ? null : number; }

function animateFlap(element, update) {
  element.classList.remove("is-updating");
  void element.offsetWidth;
  element.classList.add("is-updating");
  update();
  window.setTimeout(() => element.classList.remove("is-updating"), 240);
}

let toastTimer;
function showToast(message) { window.clearTimeout(toastTimer); dom.toast.textContent = message; dom.toast.hidden = false; toastTimer = window.setTimeout(() => { dom.toast.hidden = true; }, 4200); }

function formatDate(value) { if (!value) return "waktu tidak tersedia"; const date = new Date(value); if (Number.isNaN(date.getTime())) return "waktu tidak valid"; return new Intl.DateTimeFormat("id-ID", { dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Jakarta" }).format(date).replace("pukul ", ""); }
function formatScore(value) { const number = numberOrNull(value); return number == null ? "—" : number.toFixed(2); }
function formatPercentOrDash(value) { const number = numberOrNull(value); return number == null ? "—" : new Intl.NumberFormat("id-ID", { style: "percent", maximumFractionDigits: 1, signDisplay: "auto" }).format(number); }
function formatPercent(value) { const number = numberOrNull(value); return number == null ? "—" : new Intl.NumberFormat("id-ID", { style: "percent", maximumFractionDigits: 0 }).format(number); }
function formatMultiple(value) { const number = numberOrNull(value); return number == null ? "—" : `${number.toFixed(1)}×`; }
function formatNumber(value) { const number = numberOrNull(value); return number == null ? "—" : new Intl.NumberFormat("id-ID", { maximumFractionDigits: 2 }).format(number); }
function valueOrDash(value) { return value == null || value === "" ? "—" : String(value); }
function coverageState(value) { if (value >= 0.999) return "Penuh"; if (value > 0) return "Parsial"; return "Tidak tersedia"; }
function translateCalibration(value) { return value === "not_backtested_or_calibrated" ? "belum terkalibrasi" : value ? String(value).replaceAll("_", " ") : "status kalibrasi tidak tersedia"; }
function translateLabel(value) { const labels = { "upper exploratory range": "Rentang eksploratif atas", "positive exploratory range": "Rentang eksploratif positif", "mixed exploratory range": "Rentang eksploratif campuran", "negative exploratory range": "Rentang eksploratif negatif", "lower exploratory range": "Rentang eksploratif bawah", unavailable: "Tidak tersedia" }; return labels[value] || (value ? String(value).replaceAll("_", " ") : "Tidak tersedia"); }
function translateReason(reason) { const map = { "No supported sentiment observations": "Tidak ada observasi sentimen yang didukung", "Fundamental data unavailable": "Data fundamental tidak tersedia", "Technical data unavailable": "Data teknikal tidak tersedia" }; return map[reason] || String(reason); }
function safeHttpUrl(value) { try { const url = new URL(value); return ["http:","https:"].includes(url.protocol) ? url.href : null; } catch { return null; } }
function escapeHtml(value) { return String(value ?? "").replace(/[&<>'"]/g, char => ({ "&":"&amp;", "<":"&lt;", ">":"&gt;", "'":"&#39;", '"':"&quot;" }[char])); }
function toCamel(value) { return value.replace(/-([a-z])/g, (_, letter) => letter.toUpperCase()); }
