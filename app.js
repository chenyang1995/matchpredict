const crests = ["🔴", "⚽", "⚫", "🔵"];
const week = ["周日", "周一", "周二", "周三", "周四", "周五", "周六"];
const money = (n) => "¥" + Number(n).toFixed(2);

function clockText(raw) {
  const date = raw ? new Date(raw.replace(" ", "T") + "+08:00") : new Date();
  const valid = Number.isNaN(date.getTime()) ? new Date() : date;
  const y = valid.getFullYear();
  const m = String(valid.getMonth() + 1).padStart(2, "0");
  const d = String(valid.getDate()).padStart(2, "0");
  return `${y}-${m}-${d} ${week[valid.getDay()]} · 北京时间`;
}
function kickTime(row) {
  const text = row.kickoff || "";
  const hit = text.match(/(\d{1,2}:\d{2})/);
  return hit ? hit[1] : text;
}
function head(row) {
  return `${row.league || ""} ${kickTime(row)} · ${row.home} VS ${row.away}`;
}
function kickDate(row) {
  const hit = (row.kickoff || "").match(/^(\d{4}-\d{2}-\d{2})/);
  return hit ? hit[1] : "";
}
function kickoffStarted(row) {
  const text = row && row.kickoff;
  if (!text) return Boolean(row && row.started);
  const kick = new Date(String(text).replace(" ", "T") + "+08:00");
  if (Number.isNaN(kick.getTime())) return Boolean(row && row.started);
  return kick.getTime() <= Date.now();
}
function startedTag(row) {
  return kickoffStarted(row) ? `<b class="started-tag">已开赛</b>` : "";
}
function listedDayLabel(row) {
  const text = row && row.kickoff || "";
  const hit = text.match(/^(\d{4})-(\d{2})-(\d{2}) (\d{2}):/);
  if (!hit) return "";
  let year = Number(hit[1]);
  let month = Number(hit[2]);
  let day = Number(hit[3]);
  const hour = Number(hit[4]);
  const saleDays = (board.sale_dates || []).map((item) => {
    const parts = String(item).match(/(\d+)月(\d+)日/);
    return parts ? { month: Number(parts[1]), day: Number(parts[2]) } : null;
  }).filter(Boolean);
  const onSaleDay = saleDays.some((item) => item.month === month && item.day === day);
  if (hour < 12 && saleDays.length && !onSaleDay) {
    const prev = new Date(Date.UTC(year, month - 1, day));
    prev.setUTCDate(prev.getUTCDate() - 1);
    month = prev.getUTCMonth() + 1;
    day = prev.getUTCDate();
  }
  return `${day}号上榜`;
}
function listedDayTag(row) {
  const label = listedDayLabel(row);
  return label ? `<b class="listed-day">${label}</b>` : "";
}
function openListed(row) {
  return !kickoffStarted(row);
}
function oddsMove(row) {
  const now = row.odds || {};
  const prev = row.odds_prev || {};
  const bits = [["主胜", "home"], ["平", "draw"], ["客胜", "away"]].flatMap(([label, key]) => {
    if (!now[key] || !prev[key] || Number(now[key]) === Number(prev[key])) return [];
    return [`${label}${Number(now[key]) > Number(prev[key]) ? "上升" : "下降"}`];
  });
  return bits.length ? `　赔率有变动：${bits.join("，")}` : "";
}
function oddsLine(row) {
  const odds = row.odds || {};
  const text = `体彩 ${odds.home ?? "—"} / ${odds.draw ?? "—"} / ${odds.away ?? "—"}`;
  return `<div class="odds-line">${text}${oddsMove(row)}</div>`;
}
function whyDrop(row) {
  const books = ((row.book_odds || {}).books || []).map((book) => `${book.name} ${book.home} / ${book.draw} / ${book.away}`).join("<br>");
  const text = row.context || "";
  if (!text && !books) return "";
  return `<details class="why"><summary>理由</summary><div>${books}${books && text ? "<br>" : ""}${text}</div></details>`;
}
function metaHead(row) {
  return `${row.league || ""} ${kickTime(row)}`.trim();
}
function teamsHtml(row) {
  return `<div class="teams"><b class="home-name">${row.home || ""}</b><span class="vs">VS</span><b class="away-name">${row.away || ""}</b></div>`;
}
function oddsOf(row, key) {
  const value = row.odds && row.odds[key];
  return value ? Number(value).toFixed(2) : "—";
}
function shortWhy(row) {
  const text = (row.reason || "").replace(/\s+/g, "");
  return text.length > 42 ? text.slice(0, 42) + "…" : (text || "等待更多赛前数据。");
}

function zones(row) {
  const single = row.single_pick?.[0] || row.pick?.[0] || "主胜";
  const cover = (row.pick || []).find((name) => name !== single) || "平";
  return { single, cover };
}
function goldMatch(row, index) {
  const p = row.points || {};
  const { single, cover } = zones(row);
  const third = ["主胜", "平", "客胜"].find((name) => name !== single && name !== cover) || "客胜";
  return `<div class="match">
    <div class="match-head"><span>${listedDayTag(row)} ${kickDate(row)} ${metaHead(row)} ${startedTag(row)}</span><span class="score">综合分 ${row.confidence}</span></div>
    ${teamsHtml(row)}
    <div class="match-main"><span class="crest">${crests[index % crests.length]}</span><span class="prob">单选 ${single} ${row.single_rate || p[single] || 0}%</span><span class="away">双选 ${single}或${cover} ${row.dual_rate || 0}%</span><span class="match-meta">模型 ${(row.model_points || {})[single] ?? "—"}%　市场 ${(row.market_points || {})[single] ?? "—"}%<br>${third} ${p[third] || 0}%</span></div>
    ${oddsLine(row)}
    ${whyDrop(row)}
  </div>`;
}

function greenCard(row) {
  const { single, cover } = zones(row);
  return `<article class="green-card"><div class="card-top"><b>${metaHead(row)} ${startedTag(row)}</b><span class="confidence">综合分 ${row.confidence}</span></div>${teamsHtml(row)}<div class="big">单选 ${single} ${row.single_rate || 0}%</div><p>双选 ${single}或${cover} ${row.dual_rate || 0}%。${row.context || shortWhy(row)}</p></article>`;
}

function todayCard(row, featured) {
  const p = row.points || {};
  const { single, cover } = zones(row);
  const bar = featured ? `<div class="bar"><span style="width:${p.主胜 || 0}%"></span><span style="width:${p.平 || 0}%"></span><span style="width:${p.客胜 || 0}%"></span></div><div class="bar-labels"><b class="green">主胜 ${p.主胜 || 0}%</b><b style="color:#efbd45">平 ${p.平 || 0}%</b><b style="color:#ee555b">客胜 ${p.客胜 || 0}%</b></div>` : "";
  return `<article class="today-card"><div class="card-top"><b>${metaHead(row)} ${startedTag(row)}</b><span class="score">综合分 ${row.confidence}</span></div>${teamsHtml(row)}<div class="big">单选 ${single} ${row.single_rate || 0}% <small>双选 ${single}或${cover} ${row.dual_rate || 0}%</small></div>${bar}<div class="subtext">为什么看：${row.context || shortWhy(row)}</div></article>`;
}

function singleCard(row) {
  const { single, cover } = zones(row);
  return `<article class="single-card"><div class="card-top"><b>${listedDayTag(row)} ${kickDate(row)} ${metaHead(row)} ${startedTag(row)}</b><span class="confidence">单选 ${row.single_rate || 0}%</span></div>${teamsHtml(row)}<div class="big">${single}</div><div class="subtext">双选 ${single}或${cover}</div>${oddsLine(row)}${whyDrop(row)}</article>`;
}

let board = { board: [], primary: [], secondary: [], history: {}, ledger: {} };
let recoveredParlays = [];
let storedHistory = null;
let historyOpenDate = "";
let simOpenDate = "";
let matchSearchRows = [];
let mode = "2串1";
let matches = [];

function pool() {
  const rows = [];
  const seen = new Set();
  for (const row of [...(board.primary || []), ...(board.secondary || []), ...(board.board || [])]) {
    const key = row.match_no || head(row);
    if (seen.has(key)) continue;
    seen.add(key);
    rows.push(row);
  }
  return rows.sort((a, b) => (b.confidence || 0) - (a.confidence || 0));
}
function take(count) {
  const rows = matches.slice(0, count);
  while (rows.length < count && matches.length) rows.push(matches[rows.length % matches.length]);
  return rows;
}

function renderBoard() {
  if (!simOrders.length) loadSim();
  matches = pool();
  const qualified = listedPool().slice().sort((a, b) => String(a.kickoff || "").localeCompare(String(b.kickoff || "")));
  document.getElementById("primary").innerHTML = qualified.map(goldMatch).join("") || `<div class="analysis">今天没有上榜场次。</div>`;
  renderCombos();
  document.getElementById("singleGrid").innerHTML = qualified.map(singleCard).join("") || `<div class="analysis">今天没有上榜场次。</div>`;
  renderSaleList();
  fillSimChoices();
  updateSimBook(settleSimOrders);
  renderOrders();
}

function saleRows() {
  const rows = [];
  const seen = new Set();
  for (const row of [...(board.primary || []), ...(board.secondary || []), ...(board.board || [])]) {
    const key = row.match_no || head(row);
    if (seen.has(key)) continue;
    seen.add(key);
    rows.push(row);
  }
  return rows.sort((a, b) => String(a.kickoff || "").localeCompare(String(b.kickoff || "")) || String(a.match_no || "").localeCompare(String(b.match_no || "")));
}
function renderRecList() {
  const box = document.getElementById("recList");
  if (!box) return;
  const listed = listedKeys();
  const rows = saleRows().filter((row) => listed.has(row.match_no || head(row))).sort((a, b) => (b.confidence || 0) - (a.confidence || 0));
  box.innerHTML = rows.map((row) => {
    const { single, cover } = zones(row);
    const when = `${kickDate(row)} ${kickTime(row)}`.trim();
    const ready = Boolean(row.single_rate || (row.pick && row.pick.length));
    const singleText = ready ? `单选 ${single} ${row.single_rate || 0}%` : "单选 —";
    const dualText = ready ? `双选 ${single}或${cover} ${row.dual_rate || 0}%` : "双选 —";
    const why = row.context || row.reason || "这场已上榜。";
    return `<article class="rec-card"><div class="rec-top"><span><span class="sale-time">${when} ${row.league || ""} ${row.match_no || ""} ${startedTag(row)}</span><span class="sale-teams"><b>${row.home || ""}</b><span class="vs">VS</span><b>${row.away || ""}</b></span></span><span class="sale-score">${row.confidence ?? "—"}</span></div><div class="rec-picks"><b>${singleText}</b><b>${dualText}</b></div><p class="rec-why">推荐理由：${why}</p></article>`;
  }).join("") || `<div class="analysis">今天没有上榜场次。</div>`;
}
function renderSaleList() {
  const box = document.getElementById("saleList");
  if (!box) return;
  const rows = saleRows().slice().sort((a, b) => (b.confidence || 0) - (a.confidence || 0) || String(a.kickoff || "").localeCompare(String(b.kickoff || "")));
  box.innerHTML = rows.map((row) => {
    const { single, cover } = zones(row);
    const when = `${kickDate(row)} ${kickTime(row)}`.trim();
    const onList = listedKeys().has(row.match_no || head(row));
    const state = onList ? (listedDayLabel(row) || "上榜") : "未上榜";
    const ready = Boolean(row.single_rate || (row.pick && row.pick.length));
    const singleText = ready ? `单选 ${single} ${row.single_rate || 0}%` : "单选 —";
    const dualText = ready ? `双选 ${single}或${cover} ${row.dual_rate || 0}%` : "双选 —";
    const odds = row.odds || {};
    const pick = ready ? `<b class="sale-dir">单选 ${single}</b> ${row.single_rate || 0}%` : "单选 —";
    const pass = (row.confidence || 0) >= 50 ? " pass" : "";
    return `<article class="sale-row${onList ? " on" : ""}${pass}"><span class="sale-time">${kickDate(row)} ${kickTime(row)}${startedTag(row)}</span><span class="sale-teams"><b class="sale-home">${row.home || ""}</b><span class="vs">VS</span><b class="sale-away">${row.away || ""}</b></span><span class="sale-score">${row.confidence ?? "—"}</span><span class="sale-meta">${row.league || ""} · ${row.match_no || ""} · ${pick} · ${dualText} · 体彩 ${odds.home ?? "—"} / ${odds.draw ?? "—"} / ${odds.away ?? "—"} · ${state}${kickoffStarted(row) ? " · 已开赛" : ""}</span></article>`;
  }).join("") || `<div class="analysis">今天没有体彩在售场次。</div>`;
}
function listedPool() {
  const rows = [];
  const seen = new Set();
  for (const row of [...(board.primary || []), ...(board.secondary || [])]) {
    const key = row.match_no || head(row);
    if (seen.has(key)) continue;
    seen.add(key);
    rows.push(row);
  }
  return rows.sort((a, b) => (b.confidence || 0) - (a.confidence || 0)).slice(0, 10);
}
function listedKeys() {
  return new Set(listedPool().map((row) => row.match_no || head(row)));
}
function bettableListed() {
  return listedPool().filter(openListed);
}
function combinations(list, size) {
  const out = [];
  const walk = (start, chosen) => {
    if (chosen.length === size) {
      out.push(chosen.slice().sort((a, b) => String(a.kickoff || "").localeCompare(String(b.kickoff || ""))));
      return;
    }
    for (let i = start; i < list.length; i += 1) {
      chosen.push(list[i]);
      walk(i + 1, chosen);
      chosen.pop();
    }
  };
  walk(0, []);
  const avg = (group) => group.reduce((sum, row) => sum + (row.confidence || 0), 0) / group.length;
  const chance = (group) => group.reduce((prod, row) => prod * ((row.single_rate || 0) / 100), 1);
  return out.sort((a, b) => chance(b) - chance(a) || avg(b) - avg(a)).slice(0, 6);
}
function ticketRate(group) {
  const rate = group.reduce((chance, row) => chance * ((row.single_rate || 0) / 100), 1);
  return Math.round(rate * 100);
}
function legChoice(row) {
  const { single, cover } = zones(row);
  if ((row.single_rate || 0) >= 60) return { names: [single], dual: false };
  return { names: [single, cover], dual: true };
}
function legOdds(row, names) {
  const map = { "主胜": "home", "平": "draw", "客胜": "away" };
  return names.map((name) => Number((row.odds || {})[map[name]]) || 0);
}
function comboPrice(group) {
  const choices = group.map(legChoice);
  const dup = choices.reduce((prod, choice) => prod * choice.names.length, 1);
  let odds = [1];
  group.forEach((row, index) => {
    const next = [];
    odds.forEach((base) => legOdds(row, choices[index].names).forEach((odd) => next.push(base * (odd || 0))));
    odds = next;
  });
  const clean = odds.filter((value) => value > 0).map((value) => value.toFixed(2));
  return { dup, bets: dup, cost: dup * 2, odds: clean };
}
function comboGroupCard(group, index) {
  const score = Math.round(group.reduce((sum, row) => sum + (row.confidence || 0), 0) / group.length);
  const price = comboPrice(group);
  const detail = group.map((row) => {
    const choice = legChoice(row);
    const label = choice.names.join("或");
    return `${kickDate(row)} ${row.league || ""}　${row.home} VS ${row.away}　${label}${kickoffStarted(row) ? "　已开赛" : ""}`;
  }).join("<br>");
  const oddsText = price.odds.length === 1 ? price.odds[0] : price.odds.join(" / ");
  return `<article class="green-card"><div class="card-top"><b>组合${index + 1}</b><span class="confidence">综合推荐 ${score} 分</span></div><p>${detail}</p><div class="odds-line">总赔率 ${oddsText || "—"}</div></article>`;
}
function renderCombos() {
  const size = mode === "4串一" ? 4 : mode === "3串1" ? 3 : 2;
  const poolRows = bettableListed();
  const groups = poolRows.length >= size ? combinations(poolRows, size) : [];
  const best = groups[0] ? Math.round(groups[0].reduce((sum, row) => sum + (row.confidence || 0), 0) / groups[0].length) : "—";
  const ticket = groups[0] ? ticketRate(groups[0]) : "—";
  document.getElementById("comboTitle").textContent = groups.length ? `${mode} ${groups.length} 组` : `${mode} 场次不足`;
  document.getElementById("comboScore").textContent = `综合推荐 ${best} 分`;
  document.getElementById("comboPill").textContent = `${groups.length}组`;
  document.getElementById("comboCards").innerHTML = groups.length
    ? groups.map(comboGroupCard).join("")
    : `<article class="green-card"><div class="big">上榜 ${poolRows.length} 场</div><p>要凑成${mode}，上榜池至少要 ${size} 场。不够的场次不硬凑。</p></article>`;
}

const RESTORED_LISTED = {
  "2026-12-18-周五001": { pick: ["主胜"], dual: ["主胜", "平"], single_rate: 53, confidence: 54 },
  "2026-12-19-周五002": { pick: ["主胜"], dual: ["主胜", "客胜"], single_rate: 45, confidence: 50 },
  "2026-12-19-周五003": { pick: ["主胜"], dual: ["主胜", "平"], single_rate: 57, confidence: 56 },
  "2026-12-19-周五004": { pick: ["客胜"], dual: ["客胜", "主胜"], single_rate: 48, confidence: 51 },
  "2026-12-19-周五005": { pick: ["客胜"], dual: ["客胜", "平"], single_rate: 62, confidence: 63 },
  "2026-12-19-周五006": { pick: ["主胜"], dual: ["主胜", "平"], single_rate: 74, confidence: 65 },
  "2026-12-19-周五008": { pick: ["主胜"], dual: ["主胜", "平"], single_rate: 62, confidence: 59 },
};
function restoreListed(row) {
  const saved = RESTORED_LISTED[row.id];
  if (!saved || row.single_rate) return row;
  return { ...row, pick: saved.pick, dual: saved.dual, single_rate: saved.single_rate, confidence: row.confidence == null ? saved.confidence : row.confidence };
}
function singlePick(row) {
  const pick = row.pick || [];
  if (pick.length === 1) return pick;
  return [];
}
function listedPick(row) {
  const single = singlePick(row);
  const dual = row.dual && row.dual.length ? row.dual : ((row.pick || []).length > 1 ? row.pick : single);
  if ((row.single_rate || 0) >= 60 && single.length) return single;
  return dual.length ? dual : single;
}
function shownPick(row, mode) {
  if (mode === "single") {
    const single = singlePick(row);
    if (single.length) return single;
  }
  return listedPick(row);
}
function matchHit(row, mode) {
  if (!row.result) return null;
  const names = shownPick(row, mode);
  if (!names.length) return null;
  return names.includes(row.result);
}
function kickoffMs(row) {
  const text = row && row.kickoff;
  if (!text) return null;
  const kick = new Date(String(text).replace(" ", "T") + "+08:00");
  return Number.isNaN(kick.getTime()) ? null : kick.getTime();
}
function matchPhase(row) {
  if (row && row.result) return "done";
  const start = kickoffMs(row);
  if (start == null) return "未开赛";
  const now = Date.now();
  if (now < start) return "未开赛";
  if (now < start + 115 * 60 * 1000) return "比赛中";
  return "done";
}
function resultState(row, mode) {
  const phase = matchPhase(row);
  if (phase !== "done") return phase;
  if (!row.result) return "比赛中";
  return matchHit(row, mode) ? "中" : "未中";
}
function recordKey(row) {
  const text = (row && (row.date || row.kickoff)) || "";
  const hit = String(text).match(/^(\d{4})-(\d{2})-(\d{2})(?: (\d{2}):)?/);
  if (!hit) return "";
  let year = Number(hit[1]);
  let month = Number(hit[2]);
  let day = Number(hit[3]);
  const hour = hit[4] == null ? 12 : Number(hit[4]);
  if (!row.date && hour < 12) {
    const prev = new Date(Date.UTC(year, month - 1, day));
    prev.setUTCDate(prev.getUTCDate() - 1);
    year = prev.getUTCFullYear();
    month = prev.getUTCMonth() + 1;
    day = prev.getUTCDate();
  }
  return `${year}-${String(month).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
}
function recordLabel(key) {
  const hit = String(key).match(/(\d{4})-(\d{2})-(\d{2})/);
  return hit ? `${Number(hit[2])}月${Number(hit[3])}日` : "日期未记";
}
function resultIndex() {
  const history = board.history || {};
  const stored = storedHistory || {};
  const rows = [...(stored.primary || []), ...(stored.secondary || []), ...(history.recent || []), ...(history.listed || [])];
  const map = new Map();
  rows.forEach((row) => {
    if (!row || !row.result) return;
    const key = row.api_fixture_id || `${row.match_no}-${row.home}`;
    map.set(key, row);
  });
  return map;
}
function archiveListed() {
  const stored = (storedHistory && storedHistory.listed) || [];
  const published = ((board.history || {}).listed || []);
  const dated = stored.length ? stored : published.filter((row) => row.date);
  const source = dated.length ? dated : [...((storedHistory || {}).primary || []), ...((storedHistory || {}).secondary || []), ...(((board.history || {}).recent) || [])];
  const results = resultIndex();
  const map = new Map();
  source.forEach((row) => {
    const key = row.id || `${recordKey(row)}-${row.match_no}-${row.home}`;
    const found = results.get(row.api_fixture_id) || results.get(`${row.match_no}-${row.home}`);
    map.set(key, restoreListed({
      ...row,
      result: (found && found.result) || row.result,
      score: (found && found.score) || row.score,
    }));
  });
  return [...map.values()];
}
function capListedByDate(rows) {
  const groups = new Map();
  rows.forEach((row) => {
    const day = recordKey(row) || "";
    if (!groups.has(day)) groups.set(day, []);
    groups.get(day).push(row);
  });
  const kept = [];
  groups.forEach((list) => {
    kept.push(...list.slice().sort((a, b) => (b.confidence || 0) - (a.confidence || 0) || String(a.kickoff || "").localeCompare(String(b.kickoff || ""))).slice(0, 10));
  });
  return kept;
}
function parlayInListed(ticket, listed) {
  const day = recordKey(ticket);
  const pool = listed.filter((row) => recordKey(row) === day);
  return (ticket.legs || []).every((leg) => pool.some((row) => (leg.api_fixture_id && row.api_fixture_id === leg.api_fixture_id) || (row.match_no === leg.match_no && row.home === leg.home)));
}
function listedForDate(listed, selected) {
  if (selected !== "all") return listed.filter((row) => recordKey(row) === selected);
  const map = new Map();
  listed.slice().sort((a, b) => recordKey(a).localeCompare(recordKey(b))).forEach((row) => {
    map.set(row.api_fixture_id || `${row.match_no}-${row.home}`, row);
  });
  return [...map.values()];
}
function archiveParlays() {
  const stored = (storedHistory && storedHistory.parlays) || [];
  const published = ((board.history || {}).parlays) || [];
  const rows = [...stored, ...published, ...recoveredParlays].filter((row) => row && ((row.legs && row.legs.length) || row.date));
  const map = new Map();
  rows.forEach((row) => {
    const key = row.id || `${row.date}-${row.kind}-${(row.api_fixture_ids || []).join("-")}`;
    if (!map.has(key)) map.set(key, row);
  });
  return [...map.values()];
}
function beijingToday() {
  const hit = String((board && board.beijing_now) || "").match(/^(\d{4}-\d{2}-\d{2})/);
  if (hit) return hit[1];
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Shanghai" }).format(new Date());
}
function shiftDay(key, delta) {
  const parts = String(key).split("-").map(Number);
  const day = new Date(Date.UTC(parts[0], parts[1] - 1, parts[2]));
  day.setUTCDate(day.getUTCDate() + delta);
  return day.toISOString().slice(0, 10);
}
function inLastDays(row, days) {
  const key = recordKey(row);
  if (!key) return false;
  const end = beijingToday();
  return key >= shiftDay(end, 1 - days) && key <= end;
}
function historyRate(mode, rows) {
  if (mode === "2" || mode === "3" || mode === "4") {
    const settled = rows.filter((row) => row.settled);
    return { settled: settled.length, hits: settled.filter((row) => row.hit).length, unit: "张" };
  }
  const settled = rows.filter((row) => row.result && matchHit(row, mode) != null);
  return { settled: settled.length, hits: settled.filter((row) => matchHit(row, mode)).length, unit: "场" };
}
function historyRateLine(rate) {
  if (!rate.settled) return "还没有完场记录";
  return `已结算 ${rate.settled} ${rate.unit}　${rateText(rate.hits, rate.settled)}`;
}
function groupByDay(rows, dayOf) {
  const groups = [];
  const index = new Map();
  rows.forEach((row) => {
    const day = dayOf(row);
    if (!index.has(day)) {
      index.set(day, groups.length);
      groups.push({ day, rows: [] });
    }
    groups[index.get(day)].rows.push(row);
  });
  return groups;
}
function rateText(hits, settled) {
  if (!settled) return "还没有完场记录";
  return `${hits}中${settled - hits}　中奖率 ${(hits / settled * 100).toFixed(1)}%`;
}
function findListed(listed, leg, date) {
  const rows = listed.filter((row) => (leg.api_fixture_id && row.api_fixture_id === leg.api_fixture_id) || (row.match_no === leg.match_no && row.home === leg.home));
  if (date) {
    const same = rows.find((row) => recordKey(row) === date);
    if (same) return same;
  }
  return rows[rows.length - 1] || null;
}
function settleTicket(ticket, listed) {
  const legs = ticket.legs || [];
  const picks = ticket.picks || legs.map((leg) => leg.pick || []);
  if (!legs.length) return ticket;
  const states = legs.map((leg, index) => {
    const row = findListed(listed, leg, ticket.date) || leg;
    const phase = matchPhase(row);
    const pick = picks[index] || leg.pick || [];
    return { phase, hit: row.result ? pick.includes(row.result) : null, result: row.result };
  });
  if (states.some((item) => item.phase !== "done" || !item.result)) {
    const playing = states.some((item) => item.phase === "比赛中" || (item.phase === "done" && !item.result));
    return { ...ticket, settled: false, hit: null, phase: playing ? "比赛中" : "未开赛" };
  }
  return { ...ticket, settled: true, hit: states.every((item) => item.hit), phase: "done" };
}
function ticketState(ticket) {
  if (!ticket.settled) return ticket.phase || "未开赛";
  return ticket.hit ? "中" : "未中";
}
function renderHistory() {
  const mode = ((document.querySelector("#historyRateMode button.active") || {}).dataset || {}).mode || "listed";
  const listed = capListedByDate(archiveListed());
  const parlays = archiveParlays().map((row) => settleTicket(row, listed)).filter((row) => parlayInListed(row, listed));
  const parlayMode = mode === "2" || mode === "3" || mode === "4";
  const kind = mode === "2" ? "2串1" : mode === "3" ? "3串1" : mode === "4" ? "4串1" : "";
  const title = parlayMode ? kind : mode === "single" ? "单场" : "上榜";
  const pool = parlayMode
    ? parlays.filter((row) => (row.kind || "2串1") === kind || (mode === "2" && !row.kind))
    : listed;
  const dates = [...new Set(pool.map(recordKey).filter(Boolean))].sort((a, b) => b.localeCompare(a));
  if (historyOpenDate && !dates.includes(historyOpenDate)) historyOpenDate = "";
  const recent = parlayMode
    ? pool.filter((row) => inLastDays(row, 15))
    : listedForDate(pool.filter((row) => inLastDays(row, 15)), "all");
  const recentRate = historyRate(mode, recent);
  document.getElementById("historyStats").innerHTML = `<div style="font-size:14px;line-height:2.2"><b>${title}</b><br>近15日中奖率<br>${historyRateLine(recentRate)}</div>`;
  const body = document.getElementById("historyBody");
  if (!body) return;
  if (!historyOpenDate) {
    const buttons = dates.map((day) => {
      const rows = parlayMode ? pool.filter((row) => recordKey(row) === day) : pool.filter((row) => recordKey(row) === day);
      const rate = historyRate(mode, rows);
      return `<button type="button" data-date="${day}"><b>${day}</b><span>${historyRateLine(rate)}</span></button>`;
    }).join("");
    body.innerHTML = `<div class="history-days">${buttons || `<div class="history-empty">还没有按日期记下的记录</div>`}</div>`;
    return;
  }
  const visible = pool.filter((row) => recordKey(row) === historyOpenDate);
  const dayRate = historyRate(mode, visible);
  const options = dates.map((day) => `<option value="${day}"${day === historyOpenDate ? " selected" : ""}>${day}</option>`).join("");
  let table = "";
  if (parlayMode) {
    const rows = visible.slice().sort((a, b) => String(b.date || "").localeCompare(String(a.date || ""))).map((row) => {
      const legs = (row.legs || []).map((leg) => `${leg.match_no || ""} ${leg.home} VS ${leg.away}　${(leg.pick || []).join("或")}`.trim()).join("<br>") || (row.api_fixture_ids || []).join(" / ");
      return `<tr><td class="history-legs">${legs}</td><td class="history-state">${ticketState(row)}</td></tr>`;
    }).join("");
    table = `<table class="sim-record history-record"><thead><tr><th>场次</th><th class="history-state">结果</th></tr></thead><tbody>${rows || `<tr><td colspan="2" style="color:#87969c;text-align:center;padding:28px 8px">${historyOpenDate}还没有${kind}记录</td></tr>`}</tbody></table>`;
  } else {
    const rows = visible.slice().sort((a, b) => String(b.kickoff || "").localeCompare(String(a.kickoff || ""))).map((row) => {
      const names = shownPick(row, mode).join("或");
      return `<tr><td>${row.kickoff || ""} ${row.match_no || ""} ${row.home || ""} VS ${row.away || ""}</td><td>${names || "—"}</td><td>${row.confidence == null ? "—" : row.confidence}</td><td>${row.score || "—"} ${row.result || ""}</td><td class="history-state">${resultState(row, mode)}</td></tr>`;
    }).join("");
    table = `<table class="sim-record history-record"><thead><tr><th>上榜记录</th><th>推荐</th><th>综合分</th><th>赛果</th><th class="history-state">结果</th></tr></thead><tbody>${rows || `<tr><td colspan="5" style="color:#87969c;text-align:center;padding:28px 8px">${historyOpenDate}还没有记录</td></tr>`}</tbody></table>`;
  }
  body.innerHTML = `<div class="history-daybar"><label class="date-select">日期<select id="historyDate" aria-label="日期">${options}</select></label><button type="button" class="history-back" data-back="1">返回日期</button><span>${historyRateLine(dayRate)}</span></div>${table}`;
}

function searchListedPick(row) {
  const single = row.pick || [];
  const dual = row.dual && row.dual.length ? row.dual : single;
  if ((row.single_rate || 0) >= 60 && single.length === 1) return single;
  return dual.length ? dual : single;
}
function searchState(row) {
  if (row.result) return searchListedPick(row).includes(row.result) ? "中" : "未中";
  const phase = matchPhase(row);
  return phase === "done" ? "比赛中" : phase;
}
function renderMatchSearch() {
  const box = document.getElementById("matchSearchBody");
  const input = document.getElementById("matchSearch");
  if (!box || !input) return;
  const query = input.value.trim().toLowerCase();
  if (!query) {
    box.innerHTML = "";
    return;
  }
  const hits = matchSearchRows.filter((row) => [row.date, row.match_no, row.home, row.away, row.kickoff].join(" ").toLowerCase().includes(query)).sort((a, b) => String(b.date || "").localeCompare(String(a.date || "")));
  if (!hits.length) {
    box.innerHTML = `<div class="history-empty">没有找到这场记录</div>`;
    return;
  }
  box.innerHTML = hits.slice(0, 12).map((row) => {
    const listed = row.listed ? "上榜" : "未上榜";
    const pick = row.listed ? searchListedPick(row).join("或") : "";
    const state = row.listed ? searchState(row) : (row.result ? "已有赛果" : searchState({ kickoff: row.kickoff, result: row.result }));
    const score = row.score ? `${row.score} ${row.result || ""}` : (row.result || "—");
    let reason = "";
    if (row.listed) reason = `<p>上榜理由：${row.reason || "当时没有留下上榜理由"}</p>`;
    if (row.listed && state === "未中") reason += `<p>没有中理由：推荐${pick}，赛果是${row.result}。</p>`;
    if (!row.listed) reason = `<p>未上榜理由：${row.why_out || row.reason || "当时没有留下原因"}</p>`;
    const outcome = row.result ? [score, row.listed ? state : ""].join(" ").trim() : state;
    return `<article class="match-search-card">
      <div class="search-teams"><span>${row.date || ""}</span><strong>${row.home || ""} vs ${row.away || ""}</strong></div>
      <div class="search-pick">${listed}${pick ? " · 推荐 " + pick : ""}<strong>${outcome}</strong></div>
      <details><summary>查看理由</summary>${row.match_no || ""}${reason}</details>
    </article>`;
  }).join("");
}
let comparisonReplay;
fetchLocalJson("comparison-backtest.json").then(result => {
  comparisonReplay = result;
  if (board) renderComparison();
});
function comparisonTable(stats, live) {
  const ratio = (hits, all) => all ? (hits / all * 100).toFixed(1) + "%" : "—";
  const rows = ["old", "new"].map((model, i) => {
    const x = stats[model];
    const label = live ? ["现有模型", "七维模型"][i] : ["基础实力", "加状态和休息"][i];
    if (!x) return "";
    return `<tr><td>${label}</td><td>${ratio(x.single,stats.count)}</td><td>${ratio(x.dual,stats.count)}</td>
      <td>${ratio(x.draw_hits,x.draws)}</td><td>${ratio(x.caught,x.surprises)}</td>
      <td>${x.brier ?? "—"}</td><td>${x.stakes ? signedMoney(x.profit) : "—"}</td></tr>`;
  }).join("");
  return `<div style="overflow-x:auto"><table><thead><tr><th>模型</th><th>单选</th><th>双选</th><th>识别平局</th><th>识别冷门</th><th>Brier ↓</th><th>模拟净盈亏</th></tr></thead><tbody>${rows}</tbody></table></div>`;
}
function profileLine(p) {
  const fields = [];
  if (p.samples) fields.push(`近${p.samples}场场均 xG ${p.xg}，进球 ${p.goals}`);
  if (p.lost != null) fields.push(`未首发或缺阵球员贡献占比 ${Math.round(p.lost*100)}%`);
  if (p.rotation != null) fields.push(`轮换 ${p.rotation} 人，首发延续 ${Math.round(p.continuity*100)}%`);
  if (p.defense != null) fields.push(`防线重合 ${Math.round(p.defense*100)}%`);
  if (p.minutes != null) fields.push(`首发搭档平均共同首发 ${p.minutes} 分钟`);
  if (p.pairs != null) fields.push(`同俱乐部 ${p.pairs} 对`);
  if (p.coach_days != null) fields.push(`主帅任职 ${p.coach_days} 天`);
  if (p.rest != null) fields.push(`休息 ${p.rest} 天`);
  if (!p.confirmed) fields.push("首发未确认");
  return fields.join(" · ");
}
function renderComparison() {
  const panel = document.getElementById("comparePanel");
  const stats = board.comparison || {count:0, recent:[]};
  const labels = ["主胜","平","客胜"];
  const matches = stats.recent.map(pair => {
    const picks = pair.new.map((value,i) => ({value, label:labels[i]})).sort((a,b) => b.value-a.value);
    const outcome = pair.void ? "已作废" : pair.result || "待结算";
    return `<details><summary>${pair.kickoff}　${pair.home} vs ${pair.away} · ${pair.tags.join(" · ")} · ${outcome}</summary>
      原单选 / 双选　${pair.old_pick[0]} / ${pair.old_pick.join("或")}<br>
      新单选 / 双选　${picks[0].label} / ${picks.slice(0,2).map(p=>p.label).join("或")}　前两项相差 ${pair.gap} 个百分点<br>
      ${picks.map(p=>p.label+" "+(p.value*100).toFixed(1)+"%").join("　")}<br>
      主队 · ${profileLine(pair.profiles[0])}<br>客队 · ${profileLine(pair.profiles[1])}<br>
      ${pair.notes.join(" · ")}<br>未单独调整 · ${pair.missing.join("、") || "无"}</details>`;
  }).join("");
  const replay = comparisonReplay ? `<details><summary>历史回测 · ${comparisonReplay.count} 场</summary>
    仅有赛果和赛程，按周滚动训练。缺少赛前赔率、首发和机会数据，回测只比较基础实力与状态、休息修正。
    ${comparisonTable(comparisonReplay,false)}</details>` : "";
  panel.innerHTML = `<b>七维模型对照　已结算 ${stats.count} / 300 场</b>
    ${stats.count ? comparisonTable(stats,true) : "<div>开赛前 90 分钟内首次扫描锁定两组预测，完场后计入统计。</div>"}
    ${matches}${replay}
    <details><summary>统计口径</summary>平局和冷门按实际发生场次计算单选识别率。冷门指赛前去水概率低于 25% 的结果。Brier 越低越好。两组各按单选每场模拟 ¥10，用锁定的体彩赔率结算，缺赔率跳过。缺项沿用基础概率。累计 300 场后人工评估。</details>`;
}

const directionDay = document.getElementById("directionDay");
directionDay.addEventListener("change", renderDirection);
function directionArchive() {
  return (storedHistory?.direction || board.direction_history?.recent || []).filter(row => row.price > 1);
}
function renderDirection() {
  renderComparison();
  const pending = directionArchive().filter(row => !row.settled && !row.void && !kickoffStarted(row));
  const days = [...new Set(pending.map(row => row.kickoff.slice(0,10)))].sort();
  directionDay.parentElement.hidden = !days.length;
  const selected = directionDay.value;
  directionDay.replaceChildren(...days.map(day => new Option(day, day)));
  if (days.includes(selected)) directionDay.value = selected;
  const rows = pending.filter(row => row.kickoff.startsWith(directionDay.value))
    .map(row => ({...row, single_pick:row.pick, pick:row.dual}))
    .sort((a,b) => b.confidence - a.confidence || a.kickoff.localeCompare(b.kickoff));
  const body = document.getElementById("directionBody");
  body.innerHTML = rows.map((row, index) => {
    const { single, cover } = zones(row);
    return `<article class="direction-row">
      <span class="direction-rank">${index + 1}</span><span class="direction-score">${row.confidence}分</span>
      <div class="direction-main"><b class="home-name">${row.home}</b> vs <b class="away-name">${row.away}</b>
        <small>${kickTime(row)} · ${row.league} · ${row.book_count} 家赔率</small></div>
      <div class="direction-pick">单选 ${single} ${row.single_rate}% · 双选 ${single}或${cover} ${row.dual_rate}%<br>
        <button class="direction-invest" data-fixture="${row.api_fixture_id}">模拟投入 · ${single} × ${row.price}</button>
      </div></article>`;
  }).join("") || '<div class="analysis">暂无符合评分要求的待赛场次</div>';
}
document.getElementById("directionBody").addEventListener("click", event => {
  const button = event.target.closest("[data-fixture]");
  if (!button) return;
  const amount = Number(document.getElementById("directionStake").value);
  if (!Number.isSafeInteger(amount) || amount < 1) return showToast("请输入正整数金额");
  updateSimBook(() => {
    const row = directionArchive().find(r => String(r.api_fixture_id) === button.dataset.fixture);
    if (!row || row.void || row.settled || kickoffStarted(row)) return showToast("该场次已停止模拟投入");
    if (amount > simBalance) return showToast("模拟余额不足");
    const pick = row.pick[0];
    const leg = {directionId:row.api_fixture_id, kickoff:row.kickoff, names:[pick]};
    const label = `${row.kickoff} ${row.home} vs ${row.away} · ${pick} × ${row.price}`;
    addOrder("方向推荐", label, amount, row.price, 1, [leg], 1);
  }, "方向推荐已记入模拟账本");
});
for (const id of ["saleScope", "directionScope"]) {
  document.getElementById(id).addEventListener("change", renderRate);
}
function renderTrackRates(prefix, records) {
  const scope = document.getElementById(prefix + "Scope");
  const finished = records.filter(r => r.result && !r.void)
    .sort((a,b) => (a.settled_at || a.kickoff).localeCompare(b.settled_at || b.kickoff));
  const batches = Math.max(1, Math.ceil(finished.length / 100));
  const selected = scope.value;
  scope.replaceChildren(new Option("最新 100 场分组", "latest"));
  for (let i = batches - 2; i >= 0; i--) {
    scope.add(new Option(`第 ${i+1} 组 · ${i*100+1}–${Math.min((i+1)*100,finished.length)} 场`, String(i)));
  }
  const dates = [...new Set(records.map(r => r.date))].sort().reverse();
  const dayLabel = prefix === "sale" ? "推荐日" : "比赛日";
  for (const date of dates) scope.add(new Option(dayLabel + " " + date, date));
  const legacy = prefix === "direction" ? (storedHistory?.direction_legacy || []).map(r =>
    ({...r, date:r.kickoff.slice(0,10), single:r.pick[0]})) : [];
  const legacyDays = [...new Set(legacy.map(r => r.date))].sort().reverse();
  for (const date of legacyDays) scope.add(new Option("旧版比赛日 " + date, "old-" + date));
  if (selected) scope.value = selected;
  if (!scope.value) scope.value = "latest";
  const previous = scope.value.startsWith("old-");
  const byDate = previous || dates.includes(scope.value);
  const pool = previous ? legacy : records;
  const start = (scope.value === "latest" ? batches - 1 : Number(scope.value)) * 100;
  const scoped = byDate ? pool.filter(r => r.date === scope.value.replace("old-", "")) : finished.slice(start, start+100).reverse();
  const done = scoped.filter(r => r.result && !r.void);
  const hit = (r, dual) => dual ? r.dual.includes(r.result) : r.single === r.result;
  function rate(dual) {
    const hits = done.filter(r => hit(r,dual)).length;
    return done.length ? `${hits}/${done.length}（${(hits*100/done.length).toFixed(1)}%）` : "—";
  }
  const pending = (byDate ? scoped : records).filter(r => !r.result && !r.void).length;
  const progress = byDate ? `当日已结算 ${done.length} 场` : `第 ${start/100+1} 组 · 已结算 ${done.length}/100 场`;
  document.getElementById(prefix + "Summary").innerHTML = `${progress}　${byDate ? "当日" : "全部"}待结算 ${pending} 场<br><b>单选 ${rate(false)}　双选 ${rate(true)}</b>`;
  const mark = (r,dual) => r.result ? (hit(r,dual) ? "中" : "未中") : "";
  const rows = scoped.map(r => `<tr><td>${r.date}<br>${r.home} vs ${r.away}</td>
    <td>${r.single} ${mark(r,false)}</td><td>${r.dual.join("或")} ${mark(r,true)}</td>
    <td>${r.void ? "作废" : r.result ? (r.score || "") + " " + r.result : "待结算"}</td></tr>`).join("");
  document.getElementById(prefix + "Results").innerHTML = rows ?
    `<table class="sim-record"><thead><tr><th>${dayLabel} / 对阵</th><th>单选</th><th>双选</th><th>赛果</th></tr></thead><tbody>${rows}</tbody></table>`
    : "暂无结算记录，可按日期查看场次。";
}
function renderRate() {
  renderTrackRates("sale", storedHistory?.sale || []);
  const records = directionArchive().map(row => ({
    ...row, date:row.kickoff.slice(0,10), single:row.pick[0]
  }));
  renderTrackRates("direction", records);
}
const matchSearch = document.getElementById("matchSearch");
if (matchSearch) matchSearch.addEventListener("input", renderMatchSearch);
const historyRateMode = document.getElementById("historyRateMode");
if (historyRateMode) historyRateMode.addEventListener("click", (event) => {
  const button = event.target.closest("button[data-mode]");
  if (!button) return;
  historyRateMode.querySelectorAll("button").forEach((item) => item.classList.toggle("active", item === button));
  renderHistory();
});
const historyBody = document.getElementById("historyBody");
if (historyBody) historyBody.addEventListener("click", (event) => {
  const back = event.target.closest("[data-back]");
  if (back) {
    historyOpenDate = "";
    renderHistory();
    return;
  }
  const day = event.target.closest("button[data-date]");
  if (!day) return;
  historyOpenDate = day.dataset.date;
  renderHistory();
});
if (historyBody) historyBody.addEventListener("change", (event) => {
  if (event.target.id !== "historyDate") return;
  historyOpenDate = event.target.value;
  renderHistory();
});
document.querySelectorAll(".nav button").forEach((btn) => btn.addEventListener("click", () => {
  document.querySelectorAll(".nav button").forEach((item) => item.classList.toggle("active", item === btn));
  const page = btn.dataset.page;
  if (page === "plan") renderPlanBook();
  if (page === "direction") renderDirection();
  if (page === "rate" || page === "direction") refreshResults();
  document.getElementById("homePage").style.display = page === "home" ? "block" : "none";
  document.getElementById("todayPage").style.display = (page === "today" || page === "home") ? "block" : "none";
  document.getElementById("historyPage").style.display = page === "history" ? "block" : "none";
  document.getElementById("simulationPage").style.display = page === "sim" ? "block" : "none";
  document.getElementById("plan3dPage").style.display = page === "plan" ? "block" : "none";
  document.getElementById("directionPage").style.display = page === "direction" ? "block" : "none";
  document.getElementById("ratePage").style.display = page === "rate" ? "block" : "none";
}));
document.querySelectorAll("[data-mode]").forEach((btn) => btn.addEventListener("click", () => {
  document.querySelectorAll("[data-mode]").forEach((item) => item.classList.toggle("active", item === btn));
  mode = btn.dataset.mode;
  renderCombos();
  const toast = document.getElementById("toast");
  toast.textContent = "已切换至 " + mode;
  toast.classList.add("show");
  setTimeout(() => toast.classList.remove("show"), 1300);
}));
document.getElementById("toggle").addEventListener("click", (event) => {
  event.currentTarget.textContent = event.currentTarget.textContent === "●" ? "○" : "●";
});
document.querySelectorAll(".plan-copy").forEach((btn) => btn.addEventListener("click", async () => {
  const node = document.getElementById(btn.dataset.copy);
  const text = (node?.textContent || "").trim();
  if (!text) return;
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    const area = document.createElement("textarea");
    area.value = text;
    area.setAttribute("readonly", "");
    area.style.position = "fixed";
    area.style.left = "-9999px";
    document.body.appendChild(area);
    area.select();
    document.execCommand("copy");
    area.remove();
  }
  showToast("已复制");
}));

function planMark(hit) {
  if (hit == null) return "待开奖";
  return hit ? `<b class="ok">中</b>` : "未中";
}
let planData;
let planRequest = 0;
const drawMonth = document.getElementById("drawMonth");
const planMonth = document.getElementById("planMonth");

function monthOptions(select, dates) {
  const months = [...new Set(dates.map(date => date.slice(0, 7)))].sort().reverse();
  const previous = select.value;
  const followLatest = previous === select.options[0]?.value;
  select.replaceChildren(...months.map(month => new Option(month.replace("-", "年") + "月", month)));
  if (!followLatest && months.includes(previous)) select.value = previous;
}
function renderDrawArchive() {
  if (!planData) return;
  const rows = planData.draws.filter(row => row.date.startsWith(drawMonth.value)).reverse();
  document.getElementById("drawRows").innerHTML = rows.map(row =>
    `<tr><td>${row.date}</td><td>${row.issue}</td><td><b>${row.n.join(" ")}</b></td></tr>`
  ).join("");
}
function renderPlanHistory() {
  if (!planData) return;
  const rows = planData.past.filter(row => row.date.startsWith(planMonth.value));
  document.getElementById("planLog").innerHTML = rows.map(row => {
    const details = [["直选", "straight", "straight"], ["组选", "zu", "zu"],
      ["100注", "n100", "pick100"], ["500注", "n500", "pick500"], ["百位", "hundreds", "hundreds"]];
    return `<li><details><summary>${row.date}　${row.issue} 期　开奖 <b>${row.result}</b></summary>
      ${details.map(([name, key, field]) => {
        const nums = row[field] || [];
        const numbers = nums.length > 10 ? `<details><summary>查看号码</summary>${nums.join(" ")}</details>` : nums.join(" ");
        return `<div>${name} · ${planMark(row.hit?.[key])}　${numbers}</div>`;
      }).join("")}</details></li>`;
  }).join("") || "<li>暂无已结算的推荐</li>";
}
drawMonth.addEventListener("change", renderDrawArchive);
planMonth.addEventListener("change", renderPlanHistory);
const drawArchive = document.getElementById("drawArchive");
document.addEventListener("click", event => {
  if (!drawArchive.contains(event.target)) drawArchive.open = false;
});
drawArchive.addEventListener("keydown", event => {
  if (event.key === "Escape") {
    drawArchive.open = false;
    drawArchive.querySelector("summary").focus();
  }
});
async function renderPlanBook() {
  const request = ++planRequest;
  const status = document.getElementById("planStatus");
  const body = document.querySelector("#planRateTable tbody");
  const files = ["fc3d-plan.json", "fc3d.json"];
  let [plan, doc] = await Promise.all(files.map(name => fetchGithubJson(name).catch(() => null)));
  let source = "GitHub";
  if (!plan || !doc) {
    [plan, doc] = await Promise.all(files.map(fetchLocalJson));
    source = "本站副本";
  }
  if (request !== planRequest) return;
  const draws = (doc?.draws || []).filter(row => row.date >= "2026-12-01");
  const lastDraw = draws.at(-1);
  if (!plan?.open || !lastDraw || plan.open.issue <= lastDraw.issue ||
      (plan.last_draw && plan.last_draw.issue !== lastDraw.issue) ||
      (planData && planData.draws.at(-1).issue > lastDraw.issue)) {
    status.textContent = planData ? "数据未同步，保留上次核对的记录" : "暂未取得一致的开奖和推荐记录，请稍后刷新";
    return;
  }
  const byIssue = new Map(draws.map(row => [row.issue, row.date]));
  const past = (plan.history || []).map(row => ({...row, date: row.date || byIssue.get(row.issue)})).filter(row => row.date >= "2026-12-01").reverse();
  planData = { draws, past };
  monthOptions(drawMonth, draws.map(row => row.date));
  monthOptions(planMonth, past.map(row => row.date));
  renderDrawArchive();
  renderPlanHistory();
  document.getElementById("planContent").hidden = false;
  const checked = plan.checked_at ? " · 采集检查 " + plan.checked_at.slice(5,16).replace("T"," ") : "";
  status.textContent = source + " · 共 " + draws.length + " 期开奖" + checked;
  document.getElementById("planCurrent").textContent = plan.open.issue;
  const lastIssue = document.getElementById("planLastIssue");
  const lastResult = document.getElementById("planLastResult");
  const lastDate = document.getElementById("planLastDate");
  if (lastDraw && lastIssue) lastIssue.textContent = lastDraw.issue || "—";
  if (lastDraw && lastResult && lastDraw.n) lastResult.innerHTML = lastDraw.n.map((digit) => `<i>${digit}</i>`).join("");
  if (lastDraw && lastDate) lastDate.textContent = lastDraw.date || "—";

  const hundredsHistory = past.filter(row => typeof row.hit?.hundreds === "boolean");
  const rates = {...plan.rates, hundreds: {n: hundredsHistory.length, hit: hundredsHistory.filter(row => row.hit.hundreds).length}};
  body.innerHTML = [
    ["10注直选", "straight"],
    ["10注组选", "zu"],
    ["100注", "n100"],
    ["500注", "n500"], ["百位五码", "hundreds"]
  ].map(([label, key]) => {
    const cell = rates[key] || { hit: 0, n: 0 };
    const text = cell.n ? `${(100 * cell.hit / cell.n).toFixed(2)}%` : "—";
    return `<tr><td>${label}</td><td>${cell.hit} / ${cell.n}</td><td><b>${text}</b></td></tr>`;
  }).join("");
  const open = plan?.open;
  if (!open) return;
  const writePicks = (id, nums) => {
    const node = document.getElementById(id);
    if (node && nums?.length) node.textContent = nums.join(" ");
  };
  writePicks("plan10Picks", open.straight);
  writePicks("plan10zuPicks", open.zu);
  writePicks("plan100Picks", open.pick100);
  writePicks("plan500Picks", open.pick500);
  document.querySelectorAll("#plan10 .plan-issue b, #plan10zu .plan-issue b, #plan100 .plan-issue b, #plan500 .plan-issue b").forEach((node) => {
    node.textContent = open.issue;
  });
  const hundreds = plan.hundreds || {};
  const balls = document.getElementById("planHundredsPicks");
  if (balls && hundreds.codes?.length) balls.innerHTML = hundreds.codes.map((code) => `<i>${code}</i>`).join("");
  const why = document.querySelector("#planHundreds .plan-why");
  if (why && hundreds.why) why.innerHTML = `<details class="why"><summary>百位说明</summary><div>${hundreds.why}</div></details>`;
  const steps = document.querySelector("#planHundreds .plan-steps");
  if (steps && hundreds.lines?.length) {
    steps.innerHTML = hundreds.lines.map((line) => `<li class="${line.open ? "on" : ""}"><span>${line.span}</span><span>${line.text}${line.hit ? ' <b class="ok">中</b>' : ""}</span></li>`).join("");
  }
  const windowStart = (hundreds.lines || []).find((line) => line.open);
  const hundredsIssue = document.querySelector("#planHundreds .plan-issue b");
  if (hundredsIssue && windowStart?.start) hundredsIssue.textContent = windowStart.start;
}
renderPlanBook();
setInterval(() => {
  if (!document.hidden && document.getElementById("plan3dPage").offsetWidth) renderPlanBook();
}, 300000);

let simBalance = 1000, simInvested = 0, simCount = 0, simStrategy = "单场模拟";
let simOrders = [], dailyAutoInvested = 0;
const SIM_KEY = "mp-sim-book";
function readSimBook() {
  for (const name of ["localStorage", "sessionStorage"]) {
    try {
      const saved = JSON.parse(window[name].getItem(SIM_KEY) || "null");
      if (Array.isArray(saved?.simOrders) && saved.simOrders.length) return saved;
    } catch {}
  }
  return null;
}
function applySimBook(saved) {
  if (!saved) return;
  simBalance = Number(saved.simBalance);
  if (!Number.isFinite(simBalance)) simBalance = 1000;
  simInvested = Number(saved.simInvested) || 0;
  simCount = Number(saved.simCount) || 0;
  simOrders = Array.isArray(saved.simOrders) ? saved.simOrders : [];
  dailyAutoInvested = saved.dailyAutoInvested || 0;
}
function loadSim() {
  applySimBook(readSimBook());
}
function simSnapshot() {
  return JSON.stringify({ simBalance, simInvested, simCount, simOrders, dailyAutoInvested });
}
function updateSimBook(change, success) {
  function commit() {
    loadSim();
    const before = simSnapshot();
    change();
    const after = simSnapshot();
    if (before === after) {
      renderOrders();
      return;
    }
    try {
      localStorage.setItem(SIM_KEY, after);
      if (localStorage.getItem(SIM_KEY) !== after) throw new Error("写入未确认");
    } catch {
      applySimBook(JSON.parse(before));
      renderOrders();
      showToast("账本保存失败，本次操作未完成，请检查浏览器存储空间和权限");
      return;
    }
    try { sessionStorage.setItem(SIM_KEY, after); } catch {}
    if (success) {
      simOpenDate = orderDay(simOrders[0]);
      showToast(success);
    }
    renderOrders();
  }
  if (navigator.locks) return navigator.locks.request(SIM_KEY, commit);
  commit();
}
window.addEventListener("storage", (event) => {
  if (event.key !== SIM_KEY || !event.newValue) return;
  loadSim();
  renderOrders();
});
loadSim();
function settledOf(leg) {
  if (leg.directionId) {
    const row = directionArchive().find(r => r.api_fixture_id === leg.directionId);
    return row?.void ? {voided:true} : row;
  }
  const recent = (board.history || {}).recent || [];
  return recent.find((item) => item.settled && item.kickoff === leg.kickoff && item.home === leg.home && item.away === leg.away)
    || recent.find((item) => item.settled && item.match_no && item.match_no === leg.match_no && item.kickoff === leg.kickoff)
    || null;
}
function officialRound(value) {
  const negative = value < 0;
  const text = (Math.abs(Number(value) || 0) + 1e-10).toFixed(8);
  const parts = text.split(".");
  const frac = parts[1] || "";
  let cents = Number(parts[0]) * 100 + Number(frac.slice(0, 2) || "0");
  const third = Number(frac[2] || "0");
  const tail = frac.slice(3);
  if (third > 5 || (third === 5 && /[1-9]/.test(tail))) cents += 1;
  else if (third === 5 && !/[1-9]/.test(tail) && cents % 2 === 1) cents += 1;
  const out = cents / 100;
  return negative ? -out : out;
}
function prizeCap(matchCount) {
  if (matchCount <= 1) return Infinity;
  if (matchCount <= 3) return 200000;
  if (matchCount <= 5) return 500000;
  return 1000000;
}
function oneBetPrize(sps) {
  let raw = 2;
  sps.forEach((sp) => { raw *= sp; });
  let prize = officialRound(raw);
  if (prize < 2) prize = 2;
  const cap = prizeCap(sps.length);
  if (prize > cap) prize = cap;
  const tax = prize > 10000 ? officialRound(prize * 0.2) : 0;
  return officialRound(prize - tax);
}
function ticketCombos(legs) {
  return legs.reduce((rows, leg) => {
    const names = leg.voided ? [null] : (leg.names || []);
    const next = [];
    rows.forEach((row) => names.forEach((name) => next.push(row.concat([name]))));
    return next;
  }, [[]]);
}
function settleSimOrders() {
  simOrders.forEach((order) => {
    if (order.status !== "待结算" || !order.legs || !order.legs.length) return;
    const marks = order.legs.map((leg) => {
      const row = settledOf(leg);
      if (!row) return "";
      if (row.voided || row.result === "无效") return "无效";
      return row.result || "";
    });
    if (marks.some((item) => !item)) return;
    order.legs.forEach((leg, index) => { leg.voided = marks[index] === "无效"; });
    const live = order.legs.filter((leg) => !leg.voided);
    const hits = order.legs.map((leg, index) => leg.voided || (leg.names || []).includes(marks[index]));
    order.hitPicks = order.legs.filter((leg, index) => !leg.voided && (leg.names || []).includes(marks[index])).length;
    if (!live.length) {
      order.status = "退票";
      order.payout = order.stake;
      order.profit = 0;
      simBalance = Math.round((simBalance + order.payout) * 100) / 100;
      return;
    }
    if (order.legs[0].directionId) {
      order.payout = order.hitPicks ? officialRound(order.stake * order.odds) : 0;
      order.status = order.hitPicks ? "中奖" : "未中";
      order.profit = officialRound(order.payout - order.stake);
      simBalance = officialRound(simBalance + order.payout);
      return;
    }
    let payout = 0;
    ticketCombos(order.legs).forEach((choice) => {
      const sps = [];
      let won = true;
      order.legs.forEach((leg, index) => {
        if (leg.voided) return;
        if (choice[index] !== marks[index]) won = false;
        const sp = Number((leg.sp || {})[choice[index]]) || 0;
        if (!sp) won = false;
        sps.push(sp);
      });
      if (won && sps.length) payout += oneBetPrize(sps) * (order.multiple || 1);
    });
    order.payout = officialRound(payout);
    order.status = order.payout > 0 ? "中奖" : "未中";
    order.profit = officialRound(order.payout - order.stake);
    if (order.payout) simBalance = officialRound(simBalance + order.payout);
  });
}
function showToast(msg) {
  const toast = document.getElementById("toast");
  toast.textContent = msg;
  toast.classList.add("show");
  setTimeout(() => toast.classList.remove("show"), 1600);
}
function renderPicks() {
  const target = document.getElementById("autoPicks");
  target.innerHTML = matches.slice(0, 4).map((row, index) => `<div class="pick-row"><div><strong>${index + 1}. ${row.league} · ${row.home} VS ${row.away} · ${(row.pick || []).join("/")}</strong><small>${shortWhy(row)}</small></div><div class="pick-score">${row.confidence}分<br><small>${row.points ? row.points[row.pick?.[0]] : ""}%</small></div></div>`).join("");
}
function orderDay(order) {
  if (order && order.date) return order.date;
  const hit = String((order && order.time) || "").match(/(\d{4})\D(\d{1,2})\D(\d{1,2})/);
  if (!hit) return "";
  return `${hit[1]}-${String(hit[2]).padStart(2, "0")}-${String(hit[3]).padStart(2, "0")}`;
}
function simDayStats(orders) {
  const settled = orders.filter((order) => order.status !== "待结算");
  const won = settled.filter((order) => order.status === "中奖").length;
  const profit = orders.reduce((sum, order) => sum + (Number(order.profit) || 0), 0);
  const stake = orders.reduce((sum, order) => sum + (Number(order.stake) || 0), 0);
  const rate = settled.length ? `${won}中${settled.length - won}　中奖率 ${(won / settled.length * 100).toFixed(1)}%` : "还没有完场记录";
  return { settled: settled.length, won, profit, stake, rate, count: orders.length };
}
function simRecentOrders() {
  const end = beijingToday();
  const start = shiftDay(end, -14);
  return simOrders.filter((order) => {
    const day = orderDay(order);
    return day && day >= start && day <= end;
  });
}
function updateSimSummary() {
  const directions = simOrders.filter(order => order.strategy === "方向推荐");
  const totals = simDayStats(directions);
  document.getElementById("directionBalance").textContent =
    `模拟余额 ${money(simBalance)}　方向投入 ${money(totals.stake)}　已结算盈亏 ${signedMoney(totals.profit)}`;
  document.getElementById("simBalance").textContent = money(simBalance);
  const pending = simOrders.filter(order => order.status === "待结算");
  document.getElementById("simPending").textContent = money(simDayStats(pending).stake);
  document.getElementById("simNet").textContent = signedMoney(simDayStats(simOrders).profit);
  document.getElementById("simAmount").max = String(simBalance);
  document.getElementById("simInvested").textContent = money(simInvested);
  document.getElementById("simCount").textContent = simCount + " 笔";
  const scoped = simOpenDate ? simOrders.filter((order) => orderDay(order) === simOpenDate) : simRecentOrders();
  const stats = simDayStats(scoped);
  const picks = scoped.filter((order) => order.status !== "待结算").reduce((sum, order) => sum + (order.totalPicks || 0), 0);
  const hits = scoped.filter((order) => order.status !== "待结算").reduce((sum, order) => sum + (order.hitPicks || 0), 0);
  const payout = scoped.reduce((sum, order) => sum + (Number(order.payout) || 0), 0);
  document.getElementById("settledCount").textContent = stats.settled;
  document.getElementById("ticketWinRate").textContent = stats.settled ? (stats.won / stats.settled * 100).toFixed(1) + "%" : "—";
  document.getElementById("pickHitRate").textContent = picks ? (hits / picks * 100).toFixed(1) + "%" : "—";
  document.getElementById("totalPayout").textContent = money(payout);
  document.getElementById("totalProfit").textContent = (stats.profit >= 0 ? "+" : "") + money(stats.profit);
  const title = document.getElementById("simLedgerTitle");
  if (title) title.textContent = simOpenDate ? `${simOpenDate} 统计与账本` : "近15日统计与账本";
}
function renderOrders() {
  const body = document.getElementById("ledgerRows");
  const brief = document.getElementById("simRows");
  simOrders.forEach((order) => {
    if (!order.date) order.date = orderDay(order);
  });
  const dates = [...new Set(simOrders.map(orderDay).filter(Boolean))].sort((a, b) => b.localeCompare(a));
  if (simOpenDate && !dates.includes(simOpenDate)) simOpenDate = "";
  if (!simOrders.length) {
    if (brief) brief.innerHTML = '<div class="history-empty">暂无记录，选择策略并进行模拟投入</div>';
    if (body) body.innerHTML = '<div class="history-empty">暂无记录</div>';
    updateSimSummary();
    return;
  }
  if (!simOpenDate) {
    const buttons = dates.map((day) => {
      const stats = simDayStats(simOrders.filter((order) => orderDay(order) === day));
      return `<button type="button" data-sim-date="${day}"><b>${day}</b><span>${stats.count} 笔<br>${stats.rate}</span></button>`;
    }).join("");
    const list = `<div class="history-days">${buttons}</div>`;
    if (brief) brief.innerHTML = list;
    if (body) body.innerHTML = `<div class="history-daybar"><span>近15日按日期查看</span></div>${list}`;
    updateSimSummary();
    return;
  }
  const visible = simOrders.filter((order) => orderDay(order) === simOpenDate);
  const stats = simDayStats(visible);
  const options = dates.map((day) => `<option value="${day}"${day === simOpenDate ? " selected" : ""}>${day}</option>`).join("");
  const bar = `<div class="history-daybar"><label class="date-select">日期<select class="sim-date" aria-label="日期">${options}</select></label><button type="button" class="history-back" data-sim-back="1">返回日期</button><span>${stats.count} 笔　${stats.rate}</span></div>`;
  const briefRows = visible.map((order) => `<tr><td>${order.strategy}<br><small>${order.label}</small></td><td>${money(order.stake)}</td><td>${order.status}</td></tr>`).join("");
  const ledgerRows = visible.map((order) => `<tr><td class="history-day">${order.time}</td><td>${order.strategy}<br><small>${order.label}</small></td><td>${money(order.stake)}</td><td class="history-state">${order.status}</td><td>${order.status === "待结算" ? "—" : money(order.payout)}</td><td>${order.status === "待结算" ? "—" : signedMoney(order.profit)}</td></tr>`).join("");
  if (brief) brief.innerHTML = bar + `<table class="sim-record"><tbody>${briefRows}</tbody></table>`;
  if (body) body.innerHTML = `${bar}<div style="overflow-x:auto"><table class="sim-record history-record"><thead><tr><th class="history-day">时间</th><th>策略 / 推荐内容</th><th>投入</th><th class="history-state">状态</th><th>派彩</th><th>净盈亏</th></tr></thead><tbody>${ledgerRows}</tbody></table></div>`;
  updateSimSummary();
}
function lockSp(row) {
  const odds = row.odds || {};
  return { "主胜": Number(odds.home) || 0, "平": Number(odds.draw) || 0, "客胜": Number(odds.away) || 0 };
}
function addOrder(strategy, label, stake, odds, totalPicks, legs, multiple) {
  simOrders.unshift({ id: Date.now() + Math.random(), date: beijingToday(), time: new Date().toLocaleString("zh-CN", { hour12: false }), strategy, label, stake, odds, totalPicks, legs: legs || [], multiple: multiple || 1, hitPicks: 0, status: "待结算", payout: 0, profit: 0 });
  simBalance = Math.round((simBalance - stake) * 100) / 100;
  simInvested = Math.round((simInvested + stake) * 100) / 100;
  simCount += 1;
}
document.querySelectorAll(".sim-option").forEach((btn) => btn.addEventListener("click", () => {
  document.querySelectorAll(".sim-option").forEach((item) => item.classList.toggle("active", item === btn));
  simStrategy = btn.dataset.strategy;
}));
function fillSimChoices() {
  const select = document.getElementById("simMatch");
  if (!select) return;
  const listed = bettableListed().slice().sort((a, b) => String(a.kickoff || "").localeCompare(String(b.kickoff || "")));
  if (simStrategy === "2串1" || simStrategy === "3串1" || simStrategy === "4串一") {
    const size = simStrategy === "3串1" ? 3 : simStrategy === "4串一" ? 4 : 2;
    const groups = listed.length >= size ? combinations(listed, size) : [];
    select.innerHTML = groups.map((group, index) => {
      const label = group.map((row) => `${kickDate(row)} ${row.home}`).join(" + ");
      return `<option value="${index}">组合${index + 1} ${label}</option>`;
    }).join("");
    syncSimAmount();
    return;
  }
  select.innerHTML = listed.map((row) => `<option value="${row.match_no || ""}">${kickDate(row)} ${row.league} · ${row.home} VS ${row.away}</option>`).join("");
  syncSimAmount();
}
function signedMoney(value) {
  return (value > 0 ? "+" : "") + money(value);
}
function selectedTicket() {
  const listed = bettableListed().slice().sort((a, b) => String(a.kickoff || "").localeCompare(String(b.kickoff || "")));
  const value = document.getElementById("simMatch").value;
  const size = Number.parseInt(simStrategy, 10) || 1;
  const rows = size === 1 ? listed.filter(row => row.match_no === value).slice(0, 1)
    : value === "" ? [] : combinations(listed, size)[Number(value)];
  if (!rows?.length) return null;
  const legs = rows.map(row => ({
    match_no: row.match_no, home: row.home, away: row.away, kickoff: row.kickoff,
    names: legChoice(row).names, sp: lockSp(row)
  }));
  if (legs.some(leg => !leg.names.length || leg.names.some(name => !(leg.sp[name] > 0)))) return null;
  const bets = ticketCombos(legs);
  return { legs, bets, unit: bets.length * 2 };
}
function showQuote() {
  const target = document.getElementById("simQuote");
  const ticket = selectedTicket();
  if (!ticket) {
    target.textContent = "暂无可用的体彩赔率";
    return;
  }
  const { legs, bets, unit } = ticket;
  const amount = Number(document.getElementById("simAmount").value);
  const odds = legs.map(leg => leg.home + " " + leg.names.map(name => name + " " + leg.sp[name].toFixed(2)).join(" / ")).join(" × ");
  target.textContent = "体彩赔率 · " + odds;
  const line = document.createElement("div");
  if (amount < unit || amount % unit !== 0 || !Number.isFinite(amount)) {
    line.textContent = "请输入 " + unit + " 元的整数倍";
  } else {
    const payouts = bets.map(choice => oneBetPrize(choice.map((name, i) => legs[i].sp[name])) * (amount / unit));
    const low = Math.min(...payouts);
    const high = Math.max(...payouts);
    const range = (offset, format) => low === high ? format(low - offset) : format(low - offset) + " 至 " + format(high - offset);
    line.textContent = bets.length + " 注 × " + amount / unit + " 倍 · 命中派彩 " + range(0, money) + " · 净盈亏 " + range(amount, signedMoney);
  }
  target.append(line);
}
document.getElementById("simAmount").addEventListener("input", showQuote);
function syncSimAmount() {
  const input = document.getElementById("simAmount");
  if (!input) return;
  const unit = selectedTicket()?.unit || 2;
  const amount = Number(input.value);
  input.step = String(unit);
  input.min = String(unit);
  if (!Number.isFinite(amount) || amount < unit || amount % unit !== 0) input.value = String(unit);
  showQuote();
}
document.getElementById("simMatch").addEventListener("change", syncSimAmount);
document.querySelectorAll(".sim-option").forEach((btn) => btn.addEventListener("click", () => fillSimChoices()));
document.getElementById("placeSim").addEventListener("click", () => {
  const amount = Number(document.getElementById("simAmount").value);
  if (!Number.isFinite(amount) || amount <= 0) { showToast("请输入有效的模拟金额"); return; }
  const ticket = selectedTicket();
  if (!ticket) { showToast("请选择有体彩赔率的未开赛场次"); return; }
  const { legs, unit } = ticket;
  const strategy = legs.length === 1 ? "单场" : simStrategy;
  const bets = ticket.bets.length;
  if (amount % unit !== 0) { showToast(`这张票 ${bets} 注，金额要是 ${unit} 的整数倍`); return; }
  const multiple = amount / unit;
  const label = legs.map((leg) => `${kickDate(leg)} ${leg.home} VS ${leg.away} ${leg.names.map(name => name + "@" + leg.sp[name].toFixed(2)).join("或")}`).join(" + ");
  updateSimBook(() => {
    if (amount > simBalance) {
      showToast("模拟余额不足");
      return;
    }
    addOrder(strategy, label, amount, 0, legs.length, legs, multiple);
  }, "模拟投入已保存");

});
function bindSimDates(root) {
  if (!root) return;
  root.addEventListener("click", (event) => {
    if (event.target.closest("[data-sim-back]")) {
      simOpenDate = "";
      renderOrders();
      return;
    }
    const day = event.target.closest("button[data-sim-date]");
    if (!day) return;
    simOpenDate = day.dataset.simDate;
    renderOrders();
  });
  root.addEventListener("change", (event) => {
    if (!event.target.matches(".sim-date")) return;
    simOpenDate = event.target.value;
    renderOrders();
  });
}
bindSimDates(document.getElementById("simRows"));
bindSimDates(document.getElementById("ledgerRows"));
document.getElementById("ledgerRows").addEventListener("click", (event) => {
  const btn = event.target.closest("[data-settle]");
  if (!btn) return;
  updateSimBook(() => {
    const order = simOrders.find((item) => String(item.id) === btn.dataset.settle);
    if (!order || order.status !== "待结算") return;
    if (btn.dataset.result === "中奖") {
      order.status = "中奖";
      order.hitPicks = order.totalPicks;
      order.payout = Math.round(order.stake * order.odds * 100) / 100;
    } else {
      order.status = "未中";
      order.hitPicks = Math.max(0, order.totalPicks - 1);
      order.payout = 0;
    }
    order.profit = Math.round((order.payout - order.stake) * 100) / 100;
    simBalance = Math.round((simBalance + order.payout) * 100) / 100;
  }, "赛果已结算，账户账目已更新");
});

function beijingParts(raw) {
  const date = raw ? new Date(String(raw).replace(" ", "T") + "+08:00") : null;
  if (!date || Number.isNaN(date.getTime())) return null;
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  const hour = String(date.getHours()).padStart(2, "0");
  const minute = String(date.getMinutes()).padStart(2, "0");
  return { ms: date.getTime(), text: `${month}-${day} ${hour}:${minute}` };
}
function nowBeijingText() {
  const text = new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Shanghai", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false }).format(new Date());
  return text.replace("T", " ").slice(0, 16);
}
function renderRefresh(scriptRaw) {
  const script = beijingParts(scriptRaw);
  const last = document.getElementById("lastRefresh");
  const manual = document.getElementById("manualRefresh");
  const manualTime = document.getElementById("manualRefreshTime");
  const button = document.getElementById("manualRefreshBtn");
  if (!last || !button) return;
  last.textContent = script ? script.text : "—";
  const late = document.getElementById("refreshLate");
  const overdue = Boolean(script) && Date.now() - script.ms > 60 * 60 * 1000;
  if (late) {
    if (!script) late.textContent = "一个小时没跑了";
    else if (overdue) late.textContent = "延迟了";
    else late.textContent = "";
    late.hidden = !late.textContent;
    late.className = late.hidden ? "" : "late";
  }
  const saved = beijingParts(localStorage.getItem("mp-manual-refresh"));
  if (manual) manual.hidden = !saved;
  if (manualTime && saved) manualTime.textContent = saved.text;
}
function fetchGithubJson(name) {
  const stamp = Date.now();
  const api = `https://api.github.com/repos/chenyang1995/matchpredict/contents/data/${name}?ref=main&t=${stamp}`;
  const pages = `https://chenyang1995.github.io/matchpredict/data/${name}?t=${stamp}`;
  const read = (url, headers) => fetch(url, { cache: "no-store", headers }).then((res) => {
    if (!res.ok) throw new Error(String(res.status));
    return res.json();
  });
  return read(api, { Accept: "application/vnd.github.raw" }).catch(() => read(pages));
}
function fetchLocalJson(name) {
  return fetch(`data/${name}?t=${Date.now()}`, { cache: "no-store" }).then((res) => res.ok ? res.json() : null).catch(() => null);
}
function loadBoard() {
  return Promise.all([fetchGithubJson("board.json").catch(() => fetchLocalJson("board.json")), fetchLocalJson("recovered-parlays.json"), fetchGithubJson("history.json").catch(() => fetchLocalJson("history.json")), fetchLocalJson("match-search.json")]).then(([data, tickets, history, searchRows]) => {
    board = data;
    recoveredParlays = Array.isArray(tickets) ? tickets : [];
    storedHistory = history && (history.listed || history.primary || history.parlays) ? history : null;
    matchSearchRows = history?.search || (Array.isArray(searchRows) ? searchRows : []);
    document.getElementById("clock").textContent = clockText(data.beijing_now);
    document.getElementById("count").textContent = "今日单场：" + (data.on_sale_count ?? "—");
    renderBoard();
    renderHistory();
    renderMatchSearch();
    renderDirection();
    renderRate();
    renderOrders();
    renderRefresh(data.beijing_now);
  });
}
function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}
async function refreshResults() {
  const history = await fetchGithubJson("history.json").catch(() => null);
  if (!history?.direction) return;
  storedHistory = history;
  renderDirection();
  renderRate();
  updateSimBook(settleSimOrders);
}
setInterval(() => {
  if (!document.hidden && (document.getElementById("ratePage").offsetWidth ||
      document.getElementById("directionPage").offsetWidth)) refreshResults();
}, 300000);
async function latestWorkflow(name) {
  const url = `https://api.github.com/repos/chenyang1995/matchpredict/actions/workflows/${name}/runs?per_page=1&t=${Date.now()}`;
  const res = await fetch(url, { cache: "no-store", headers: { Accept: "application/vnd.github+json" } });
  if (!res.ok) return null;
  const data = await res.json();
  return (data.workflow_runs || [])[0] || null;
}
async function waitForFreshBoard(previous) {
  for (let i = 0; i < 18; i += 1) {
    await sleep(5000);
    const scan = await latestWorkflow("scan.yml").catch(() => null);
    const plan = await latestWorkflow("fc3d.yml").catch(() => null);
    const busy = [scan, plan].some((run) => run && (run.status === "queued" || run.status === "in_progress"));
    const data = await fetchGithubJson("board.json");
    if (data.beijing_now && data.beijing_now !== previous) {
      board = data;
      storedHistory = await fetchGithubJson("history.json").catch(() => storedHistory);
      document.getElementById("clock").textContent = clockText(data.beijing_now);
      document.getElementById("count").textContent = "今日单场：" + (data.on_sale_count ?? "—");
      renderBoard();
      renderHistory();
      renderDirection();
      renderRate();
      renderOrders();
      renderRefresh(data.beijing_now);
      await renderPlanBook();
      return true;
    }
    if (!busy && i >= 2) return false;
  }
  return false;
}
document.getElementById("manualRefreshBtn").addEventListener("click", () => {
  const button = document.getElementById("manualRefreshBtn");
  button.disabled = true;
  button.textContent = "更新中";
  localStorage.setItem("mp-manual-refresh", nowBeijingText());
  const before = board && board.beijing_now;
  Promise.all([loadBoard(), renderPlanBook()]).then(() => waitForFreshBoard(before)).then((fresh) => {
    if (!fresh) showToast("已重读最新数据。完场结算大约每 20 分钟跑一次。");
  }).catch(() => {
    document.getElementById("primary").innerHTML = `<div class="analysis">没有连上 GitHub。</div>`;
  }).finally(() => {
    button.disabled = false;
    button.textContent = "手动刷新";
  });
});
const posters = ["football-home-clean.png", "football-1.png", "football-2.png", "football-3.png"];
const poster = document.querySelector(".home-poster");
const posterDots = document.querySelector(".poster-dots");
let posterIndex = 0;
let posterDay;
const slides = [poster.querySelector(".poster-slide")];
for (const file of posters.slice(1)) {
  const slide = document.createElement("div");
  slide.className = "poster-slide";
  slide.hidden = true;
  slide.innerHTML = `<img draggable="false" src="${file}" alt=""><div class="poster-title">AI足球预测平台<small>用数据模型洞察赛事趋势，让赛前判断更有依据</small></div>`;
  poster.append(slide);
  slides.push(slide);
}
function showPoster(index) {
  const previous = posterIndex;
  posterIndex = (index + posters.length) % posters.length;
  const direction = index < previous ? -1 : 1;
  slides.forEach((slide, i) => {
    slide.getAnimations().forEach(animation => animation.cancel());
    slide.hidden = i !== posterIndex;
  });
  if (previous !== posterIndex && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
    const old = slides[previous];
    old.hidden = false;
    const timing = { duration: 500, easing: "ease-in-out" };
    const center = { transform: "translateX(0)" };
    old.animate([center, { transform: `translateX(${-direction * 100}%)` }], timing)
      .onfinish = () => { old.hidden = previous !== posterIndex; };
    slides[posterIndex].animate([{ transform: `translateX(${direction * 100}%)` }, center], timing);
  }
  Array.from(posterDots.children).forEach((dot, i) => {
    dot.setAttribute("aria-pressed", String(i === posterIndex));
  });
}
posters.forEach((file, index) => {
  const dot = document.createElement("button");
  dot.type = "button";
  dot.setAttribute("aria-label", "第 " + (index + 1) + " 张海报");
  dot.addEventListener("click", () => showPoster(index));
  posterDots.append(dot);
});
let dragStart = null;
poster.addEventListener("pointerdown", event => {
  if (!event.isPrimary || event.button !== 0 || event.target.closest("button")) return;
  dragStart = event.clientX;
  poster.setPointerCapture(event.pointerId);
});
poster.addEventListener("pointercancel", () => { dragStart = null; });
poster.addEventListener("pointerup", event => {
  if (dragStart === null || !event.isPrimary) return;
  const distance = event.clientX - dragStart;
  dragStart = null;
  if (Math.abs(distance) >= 35) showPoster(posterIndex + (distance < 0 ? 1 : -1));
});
poster.addEventListener("keydown", event => {
  if (event.key === "ArrowRight") showPoster(posterIndex + 1);
  if (event.key === "ArrowLeft") showPoster(posterIndex - 1);
});
setInterval(() => {
  if (!document.hidden && poster.offsetWidth && dragStart === null) showPoster(posterIndex + 1);
}, 5000);
function rotatePoster(now) {
  const day = Math.floor((now + 8 * 3600000) / 86400000);
  if (day === posterDay) return;
  posterDay = day;
  const firstDay = Date.UTC(2026, 11, 19) / 86400000;
  showPoster((day - firstDay) % posters.length);
}
function applyDailyTheme() {
  rotatePoster(Date.now());
  const text = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Shanghai" }).format(new Date());
  const day = Number(text.slice(-2));
  const light = document.getElementById("lightTheme");
  if (light) light.media = day % 2 ? "all" : "not all";
}
applyDailyTheme();
setInterval(() => {
  applyDailyTheme();
  renderRefresh(board && board.beijing_now);
  if (board && (board.primary || board.board || board.direction)) {
    renderBoard();
    renderDirection();
  }
}, 60000);
renderOrders();
window.addEventListener("pageshow", () => {
  loadSim();
  renderOrders();
});
loadBoard().catch(() => {
  document.getElementById("primary").innerHTML = `<div class="analysis">没有读到数据。</div>`;
});
