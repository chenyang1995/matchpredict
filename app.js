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
  const hit = (row.kickoff || "").match(/^\d{4}-(\d{2})-(\d{2})/);
  return hit ? `${Number(hit[1])}月${Number(hit[2])}日` : "";
}
function metaHead(row) {
  return `${kickDate(row)} ${kickTime(row)} ${row.league || ""}`.trim();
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
    <div class="match-head"><span>${metaHead(row)}</span><span class="score">综合分 ${row.confidence}</span></div>
    ${teamsHtml(row)}
    <div class="match-main"><span class="crest">${crests[index % crests.length]}</span><span class="prob">单选 ${single} ${row.single_rate || p[single] || 0}%</span><span class="away">双选 ${single}或${cover} ${row.dual_rate || 0}%</span><span class="match-meta">模型 ${(row.model_points || {})[single] ?? "—"}%　市场 ${(row.market_points || {})[single] ?? "—"}%<br>${third} ${p[third] || 0}%</span></div>
    <div class="analysis">为什么看：${row.context || shortWhy(row)}</div>
  </div>`;
}

function greenCard(row) {
  const { single, cover } = zones(row);
  return `<article class="green-card"><div class="card-top"><b>${metaHead(row)}</b><span class="confidence">综合分 ${row.confidence}</span></div>${teamsHtml(row)}<div class="big">单选 ${single} ${row.single_rate || 0}%</div><p>双选 ${single}或${cover} ${row.dual_rate || 0}%。${row.context || shortWhy(row)}</p></article>`;
}

function todayCard(row, featured) {
  const p = row.points || {};
  const { single, cover } = zones(row);
  const bar = featured ? `<div class="bar"><span style="width:${p.主胜 || 0}%"></span><span style="width:${p.平 || 0}%"></span><span style="width:${p.客胜 || 0}%"></span></div><div class="bar-labels"><b class="green">主胜 ${p.主胜 || 0}%</b><b style="color:#efbd45">平 ${p.平 || 0}%</b><b style="color:#ee555b">客胜 ${p.客胜 || 0}%</b></div>` : "";
  return `<article class="today-card"><div class="card-top"><b>${metaHead(row)}</b><span class="score">综合分 ${row.confidence}</span></div>${teamsHtml(row)}<div class="big">单选 ${single} ${row.single_rate || 0}% <small>双选 ${single}或${cover} ${row.dual_rate || 0}%</small></div>${bar}<div class="subtext">为什么看：${row.context || shortWhy(row)}</div></article>`;
}

function singleCard(row) {
  const { single, cover } = zones(row);
  return `<article class="single-card"><div class="card-top"><b>${metaHead(row)}</b><span class="confidence">单选 ${row.single_rate || 0}%</span></div>${teamsHtml(row)}<div class="big">${single}</div><div class="subtext">双选 ${single}或${cover}。${row.context || shortWhy(row)}</div></article>`;
}

let board = { board: [], primary: [], secondary: [], history: {}, ledger: {} };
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
  matches = pool();
  const qualified = listedPool();
  document.getElementById("primary").innerHTML = qualified.map(goldMatch).join("") || `<div class="analysis">这两天没有乙级及以上、水位正常、模型与市场同向、综合分达到 50 的场次。</div>`;
  renderCombos();
  const today = qualified.slice(0, 6);
  document.getElementById("todayGrid").innerHTML = today.map((row, index) => todayCard(row, index === 0)).join("");
  document.getElementById("singleGrid").innerHTML = qualified.map(singleCard).join("");
  const strategies = qualified.slice(0, 3);
  const history = board.history || {};
  const primary = history.primary || {};
  const rate = primary.rate == null ? "未满10场" : primary.rate + "%";
  document.getElementById("bottom").innerHTML = strategies.map((row) => {
    const { single, cover } = zones(row);
    return `<article class="strategy"><div class="card-top"><b>综合分 ${row.confidence}</b><strong>单选 ${single}</strong></div><p>单选胜率 <span class="green">${row.single_rate || 0}%</span>　双选 ${single}或${cover} ${row.dual_rate || 0}%</p></article>`;
  }).join("")
    + `<article class="stats"><b>核心数据风控</b>上榜看综合分，只要乙级、甲级和杯赛，水位不超过 16%。英冠、法国杯这类也算。历史命中率 ${rate}<br>未满 10 场不计算。每小时自动更新，完场后自动对结果。<br><br>当前最高综合分：<span class="green">${qualified[0] ? qualified[0].confidence : "—"}</span></article>`;
  const select = document.getElementById("simMatch");
  select.innerHTML = matches.map((row) => `<option>${row.league} · ${row.home} VS ${row.away}</option>`).join("");
  renderPicks();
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
  return rows.sort((a, b) => (b.confidence || 0) - (a.confidence || 0));
}
function combinations(list, size) {
  const out = [];
  const walk = (start, chosen) => {
    if (chosen.length === size) {
      out.push(chosen.slice());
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
  return out.sort((a, b) => avg(b) - avg(a)).slice(0, 6);
}
function comboGroupCard(group, index) {
  const score = Math.round(group.reduce((sum, row) => sum + (row.confidence || 0), 0) / group.length);
  const names = group.map((row) => `${row.home} ${(row.single_pick || row.pick || []).join("或")}`).join("<br>");
  const detail = group.map((row) => `${kickDate(row)} ${kickTime(row)} ${row.league} · ${row.home} VS ${row.away}`).join("<br>");
  return `<article class="green-card"><div class="card-top"><b>第${index + 1}组</b><span class="confidence">合分 ${score}</span></div><div class="big">${names}</div><p>${detail}</p></article>`;
}
function renderCombos() {
  const size = mode === "4串一" ? 4 : mode === "3串1" ? 3 : 2;
  const poolRows = listedPool();
  const groups = poolRows.length >= size ? combinations(poolRows, size) : [];
  const best = groups[0] ? Math.round(groups[0].reduce((sum, row) => sum + (row.confidence || 0), 0) / groups[0].length) : "—";
  document.getElementById("comboTitle").textContent = groups.length ? `${mode} 推荐 ${groups.length} 组` : `${mode} 场次不足`;
  document.getElementById("comboScore").textContent = `最高合分：${best}分`;
  document.getElementById("comboPill").textContent = `今日开绿 ${groups.length}组`;
  document.getElementById("comboCards").innerHTML = groups.length
    ? groups.map(comboGroupCard).join("")
    : `<article class="green-card"><div class="big">上榜 ${poolRows.length} 场</div><p>要凑成${mode}，上榜池至少要 ${size} 场。不够的场次不硬凑。</p></article>`;
}

function trackLine(title, stats, size) {
  const group = size || (stats.progress && stats.progress.size) || (stats.batches && stats.batches[0] && stats.batches[0].size) || 10;
  const done = (stats.batches || []).map((batch) => `第${batch.batch_no}个${group}场：${batch.hits}中${group - batch.hits}　命中率 ${batch.rate}%`).join("<br>");
  const progress = stats.progress
    ? `当前第${stats.progress.batch_no}个${group}场已完赛 ${stats.progress.completed}/${group}，未满 ${group} 场不算命中率`
    : `还没有满 ${group} 场的结算`;
  const rate = stats.rate == null ? `未满${group}场` : `${stats.rate}%`;
  return `<b>${title}</b>　已结算 ${stats.settled || 0} 场　命中率 ${rate}<br>${done}${done ? "<br>" : ""}${progress}`;
}
function renderHistory() {
  const history = board.history || {};
  const ledger = board.ledger || {};
  const profit = Number(ledger.profit || 0);
  const recent = history.recent || [];
  const rows = recent.map((row) => {
    const state = row.settled ? (row.hit ? "中" : "未中") : "待完赛";
    const dual = (row.dual || []).join("或");
    return `<tr><td>${row.match_no || ""} ${row.home || ""} VS ${row.away || ""}</td><td>单选 ${(row.pick || []).join("/")}　双选 ${dual || "—"}</td><td>${row.confidence == null ? "—" : row.confidence}</td><td>${row.score || "—"} ${row.result || ""}</td><td>${state}</td></tr>`;
  }).join("");
  document.getElementById("historyStats").innerHTML = `<b style="font-size:18px">历史战绩</b>
    <div style="font-size:14px;line-height:2.2">
      ${trackLine("主推", history.primary || {})}<br>
      ${trackLine("副推", history.secondary || {})}<br>
      模拟盈亏：<em>${profit >= 0 ? "+" : ""}${profit.toFixed(1)}</em>
    </div>`;
  const body = document.getElementById("historyBody");
  if (body) {
    body.innerHTML = `<table class="sim-record"><thead><tr><th>上榜记录</th><th>推荐</th><th>综合分</th><th>赛果</th><th>比对</th></tr></thead><tbody>${rows || `<tr><td colspan="5" style="color:#87969c;text-align:center;padding:28px 8px">上榜后才会记在这里，完场后再比对</td></tr>`}</tbody></table>`;
  }
}

function renderDirection() {
  const rows = board.direction || [];
  const body = document.getElementById("directionBody");
  if (!body) return;
  body.innerHTML = rows.map((row) => {
    const { single, cover } = zones(row);
    const ready = row.single_pick && row.single_pick.length;
    return `<article class="today-card"><div class="card-top"><b>${metaHead(row)}</b><span class="score">${kickTime(row)}</span></div>${teamsHtml(row)}<div class="big">${ready ? `单选 ${single} ${row.single_rate || 0}%` : "暂无方向"}</div><div class="subtext">${ready ? `双选 ${single}或${cover} ${row.dual_rate || 0}%` : "近期完场不够，方向还没算出来"}。${row.context || ""}</div></article>`;
  }).join("") || `<div class="analysis">近 4 天没有五大联赛、韩K、日职或日职乙的未完赛比赛。</div>`;
}
function renderRate() {
  const history = board.direction_history || {};
  const stats = document.getElementById("rateStats");
  const body = document.getElementById("rateBody");
  if (stats) {
    stats.innerHTML = `<b style="font-size:18px">推荐命中率</b><div style="font-size:14px;line-height:2.2">${trackLine("单选", history.single || {}, 30)}<br>${trackLine("双选", history.dual || {}, 30)}</div>`;
  }
  if (!body) return;
  const rows = (history.recent || []).map((row) => {
    const state = row.settled ? `单${row.hit ? "中" : "未中"} / 双${row.hit_dual ? "中" : "未中"}` : "待完赛";
    const dual = (row.dual || []).join("或");
    return `<tr><td>${row.kickoff || ""} ${row.league || ""} ${row.home || ""} VS ${row.away || ""}</td><td>单选 ${(row.pick || []).join("/")}<br>双选 ${dual || "—"}</td><td>${row.score || "—"} ${row.result || ""}</td><td>${state}</td></tr>`;
  }).join("");
  body.innerHTML = `<table class="sim-record"><thead><tr><th>场次</th><th>推荐</th><th>赛果</th><th>比对</th></tr></thead><tbody>${rows || `<tr><td colspan="4" style="color:#87969c;text-align:center;padding:28px 8px">方向推进里的比赛会记在这里，完场后每 30 场算一次命中率</td></tr>`}</tbody></table>`;
}
document.querySelectorAll(".nav button").forEach((btn) => btn.addEventListener("click", () => {
  document.querySelectorAll(".nav button").forEach((item) => item.classList.toggle("active", item === btn));
  const page = btn.dataset.page;
  document.getElementById("todayPage").style.display = page === "today" ? "block" : "none";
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

let simBalance = 1000, simInvested = 0, simCount = 0, simStrategy = "单场模拟";
let simOrders = [], dailyAutoInvested = 0;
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
function updateSimSummary() {
  document.getElementById("simBalance").textContent = money(simBalance);
  document.getElementById("simAvailable").textContent = money(simBalance);
  document.getElementById("simInvested").textContent = money(simInvested);
  document.getElementById("simCount").textContent = simCount + " 笔";
  const settled = simOrders.filter((order) => order.status !== "待结算");
  const won = settled.filter((order) => order.status === "中奖").length;
  const picks = settled.reduce((sum, order) => sum + order.totalPicks, 0);
  const hits = settled.reduce((sum, order) => sum + order.hitPicks, 0);
  const payout = simOrders.reduce((sum, order) => sum + order.payout, 0);
  const profit = simOrders.reduce((sum, order) => sum + order.profit, 0);
  document.getElementById("settledCount").textContent = settled.length;
  document.getElementById("ticketWinRate").textContent = settled.length ? (won / settled.length * 100).toFixed(1) + "%" : "—";
  document.getElementById("pickHitRate").textContent = picks ? (hits / picks * 100).toFixed(1) + "%" : "—";
  document.getElementById("totalPayout").textContent = money(payout);
  document.getElementById("totalProfit").textContent = (profit >= 0 ? "+" : "") + money(profit);
}
function renderOrders() {
  const body = document.getElementById("ledgerRows");
  const brief = document.getElementById("simRows");
  if (!simOrders.length) {
    brief.innerHTML = '<tr><td colspan="3" style="color:#87969c;text-align:center;padding:28px 8px">暂无记录，选择策略并进行模拟投入</td></tr>';
    body.innerHTML = '<tr><td colspan="5" style="color:#87969c;text-align:center;padding:28px 8px">暂无记录</td></tr>';
    updateSimSummary();
    return;
  }
  brief.innerHTML = simOrders.map((order) => `<tr><td>${order.strategy}<br><small>${order.label}</small></td><td>${money(order.stake)}</td><td>${order.status}</td></tr>`).join("");
  body.innerHTML = simOrders.map((order) => `<tr><td>${order.time}</td><td>${order.strategy}<br><small>${order.label}</small></td><td>${money(order.stake)}</td><td>${order.status}</td><td>${order.status === "待结算" ? `<button class="settle-btn" data-settle="${order.id}" data-result="中奖">中奖</button><button class="settle-btn loss" data-settle="${order.id}" data-result="未中">未中</button>` : "—"}</td></tr>`).join("");
  updateSimSummary();
}
function addOrder(strategy, label, stake, odds, totalPicks) {
  simOrders.unshift({ id: Date.now() + Math.random(), time: new Date().toLocaleString("zh-CN", { hour12: false }), strategy, label, stake, odds, totalPicks, hitPicks: 0, status: "待结算", payout: 0, profit: 0 });
  simBalance = Math.round((simBalance - stake) * 100) / 100;
  simInvested = Math.round((simInvested + stake) * 100) / 100;
  simCount += 1;
  renderOrders();
}
document.querySelectorAll(".sim-option").forEach((btn) => btn.addEventListener("click", () => {
  document.querySelectorAll(".sim-option").forEach((item) => item.classList.toggle("active", item === btn));
  simStrategy = btn.dataset.strategy;
}));
document.getElementById("placeSim").addEventListener("click", () => {
  const amount = Number(document.getElementById("simAmount").value);
  const match = document.getElementById("simMatch").value;
  if (!Number.isFinite(amount) || amount <= 0) { showToast("请输入有效的模拟金额"); return; }
  if (amount > simBalance) { showToast("模拟余额不足"); return; }
  addOrder(simStrategy, match, amount, 1.8, simStrategy === "单场模拟" ? 1 : parseInt(simStrategy, 10) || 2);
  showToast("模拟投入已记账");
});
document.getElementById("refreshPicks").addEventListener("click", () => { renderPicks(); showToast("推荐列表已重新计算"); });
document.getElementById("runAuto").addEventListener("click", () => {
  if (!document.getElementById("autoEnabled").checked) { showToast("请先启用自动模拟投入"); return; }
  const autoMode = document.getElementById("autoMode").value;
  const requested = Number(document.getElementById("autoStake").value);
  const dailyLimit = Number(document.getElementById("dailyLimit").value);
  const riskPct = Number(document.getElementById("riskLimit").value);
  if (!Number.isFinite(requested) || requested <= 0 || !Number.isFinite(dailyLimit) || !Number.isFinite(riskPct)) { showToast("请检查投入金额和限额设置"); return; }
  const stake = Math.floor(Math.min(requested, dailyLimit - dailyAutoInvested, simBalance * riskPct / 100, simBalance) * 100) / 100;
  if (stake <= 0) { showToast("已达到每日限额或资金比例上限"); return; }
  const count = autoMode === "单场" ? 1 : autoMode === "3串1" ? 3 : 2;
  const eligible = matches.filter((row) => row.confidence >= 70).slice(0, count);
  if (eligible.length < count) { showToast("符合条件的推荐数量不足，暂不投入"); return; }
  addOrder(autoMode, eligible.map((row) => `${row.home} VS ${row.away}`).join(" + "), stake, 1.8, count);
  dailyAutoInvested = Math.round((dailyAutoInvested + stake) * 100) / 100;
  showToast("自动推荐完成：已创建虚拟模拟订单");
});
document.getElementById("ledgerRows").addEventListener("click", (event) => {
  const btn = event.target.closest("[data-settle]");
  if (!btn) return;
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
  renderOrders();
  showToast("赛果已结算，账户账目已更新");
});

fetch("data/board.json?t=" + Date.now()).then((res) => res.json()).then((data) => {
  board = data;
  const dates = data.sale_dates && data.sale_dates.length ? data.sale_dates : (() => {
    const now = new Date();
    const next = new Date(now.getTime() + 86400000);
    const fmt = (day) => `${day.getMonth() + 1}月${day.getDate()}日`;
    return [fmt(now), fmt(next)];
  })();
  document.getElementById("clock").textContent = dates.join("  ·  ");
  document.getElementById("count").textContent = `上榜 ${listedPool().length} 场`;
  renderBoard();
  renderHistory();
  renderDirection();
  renderRate();
  renderOrders();
}).catch(() => {
  document.getElementById("primary").innerHTML = `<div class="analysis">没有读到数据。</div>`;
});
