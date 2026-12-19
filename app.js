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
    <div class="match-head"><span>${kickDate(row)} ${metaHead(row)}</span><span class="score">综合分 ${row.confidence}</span></div>
    ${teamsHtml(row)}
    <div class="match-main"><span class="crest">${crests[index % crests.length]}</span><span class="prob">单选 ${single} ${row.single_rate || p[single] || 0}%</span><span class="away">双选 ${single}或${cover} ${row.dual_rate || 0}%</span><span class="match-meta">模型 ${(row.model_points || {})[single] ?? "—"}%　市场 ${(row.market_points || {})[single] ?? "—"}%<br>${third} ${p[third] || 0}%</span></div>
    ${oddsLine(row)}
    ${whyDrop(row)}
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
  return `<article class="single-card"><div class="card-top"><b>${kickDate(row)} ${metaHead(row)}</b><span class="confidence">单选 ${row.single_rate || 0}%</span></div>${teamsHtml(row)}<div class="big">${single}</div><div class="subtext">双选 ${single}或${cover}</div>${oddsLine(row)}${whyDrop(row)}</article>`;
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
  const qualified = listedPool().slice().sort((a, b) => String(a.kickoff || "").localeCompare(String(b.kickoff || "")));
  document.getElementById("primary").innerHTML = qualified.map(goldMatch).join("") || `<div class="analysis">今天没有上榜场次。</div>`;
  renderCombos();
  document.getElementById("singleGrid").innerHTML = qualified.map(singleCard).join("") || `<div class="analysis">今天没有上榜场次。</div>`;
  renderSaleList();
  fillSimChoices();
  settleSimOrders();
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
  const rows = saleRows().filter((row) => row.qualified).sort((a, b) => (b.confidence || 0) - (a.confidence || 0));
  box.innerHTML = rows.map((row) => {
    const { single, cover } = zones(row);
    const when = `${kickDate(row)} ${kickTime(row)}`.trim();
    const ready = Boolean(row.single_rate || (row.pick && row.pick.length));
    const singleText = ready ? `单选 ${single} ${row.single_rate || 0}%` : "单选 —";
    const dualText = ready ? `双选 ${single}或${cover} ${row.dual_rate || 0}%` : "双选 —";
    const why = row.context || row.reason || "这场已上榜。";
    return `<article class="rec-card"><div class="rec-top"><span><span class="sale-time">${when} ${row.league || ""} ${row.match_no || ""}</span><span class="sale-teams"><b>${row.home || ""}</b><span class="vs">VS</span><b>${row.away || ""}</b></span></span><span class="sale-score">${row.confidence ?? "—"}</span></div><div class="rec-picks"><b>${singleText}</b><b>${dualText}</b></div><p class="rec-why">推荐理由：${why}</p></article>`;
  }).join("") || `<div class="analysis">今天没有上榜场次。</div>`;
}
function renderSaleList() {
  const box = document.getElementById("saleList");
  if (!box) return;
  const rows = saleRows().slice().sort((a, b) => (b.confidence || 0) - (a.confidence || 0) || String(a.kickoff || "").localeCompare(String(b.kickoff || "")));
  box.innerHTML = rows.map((row) => {
    const { single, cover } = zones(row);
    const when = `${kickDate(row)} ${kickTime(row)}`.trim();
    const state = row.qualified ? "上榜" : "未上榜";
    const ready = Boolean(row.single_rate || (row.pick && row.pick.length));
    const singleText = ready ? `单选 ${single} ${row.single_rate || 0}%` : "单选 —";
    const dualText = ready ? `双选 ${single}或${cover} ${row.dual_rate || 0}%` : "双选 —";
    const odds = row.odds || {};
    const pick = ready ? `<b class="sale-dir">单选 ${single}</b> ${row.single_rate || 0}%` : "单选 —";
    const pass = (row.confidence || 0) >= 50 ? " pass" : "";
    return `<article class="sale-row${row.qualified ? " on" : ""}${pass}"><span class="sale-time">${kickDate(row)} ${kickTime(row)}</span><span class="sale-teams"><b class="sale-home">${row.home || ""}</b><span class="vs">VS</span><b class="sale-away">${row.away || ""}</b></span><span class="sale-score">${row.confidence ?? "—"}</span><span class="sale-meta">${row.league || ""} · ${row.match_no || ""} · ${pick} · ${dualText} · 体彩 ${odds.home ?? "—"} / ${odds.draw ?? "—"} / ${odds.away ?? "—"} · ${state}</span></article>`;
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
  return rows.sort((a, b) => (b.confidence || 0) - (a.confidence || 0));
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
    return `${kickDate(row)} ${row.league || ""}　${row.home} VS ${row.away}　${label}`;
  }).join("<br>");
  const oddsText = price.odds.length === 1 ? price.odds[0] : price.odds.join(" / ");
  return `<article class="green-card"><div class="card-top"><b>组合${index + 1}</b><span class="confidence">综合推荐 ${score} 分</span></div><p>${detail}</p><div class="odds-line">总赔率 ${oddsText || "—"}</div></article>`;
}
function renderCombos() {
  const size = mode === "4串一" ? 4 : mode === "3串1" ? 3 : 2;
  const poolRows = listedPool();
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
    const state = row.settled ? `单${row.hit ? "中" : "未中"} / 双${row.hit_dual ? "中" : "未中"}` : "待完赛";
    const dual = (row.dual || []).join("或");
    return `<tr><td>${row.kickoff || ""} ${row.match_no || ""} ${row.home || ""} VS ${row.away || ""}</td><td>单选 ${(row.pick || []).join("/")}　双选 ${dual || "—"}</td><td>${row.confidence == null ? "—" : row.confidence}</td><td>${row.score || "—"} ${row.result || ""}</td><td>${state}</td></tr>`;
  }).join("");
  const parlay = history.parlay || {};
  const orderRate = parlay.rate == null ? "未满结算" : `${parlay.rate}%`;
  document.getElementById("historyStats").innerHTML = `<b style="font-size:18px">历史战绩</b>
    <div style="font-size:14px;line-height:2.2">
      ${trackLine("选项命中率 · 主推单选", history.primary || {})}<br>
      ${trackLine("选项命中率 · 主推双选", history.primary_dual || {})}<br>
      ${trackLine("选项命中率 · 副推单选", history.secondary || {})}<br>
      ${trackLine("选项命中率 · 副推双选", history.secondary_dual || {})}<br>
      <b>订单命中率 · 串关</b>　已结算 ${parlay.settled || 0} 张　命中率 ${orderRate}<br>
      模拟盈亏：<em>${profit >= 0 ? "+" : ""}${profit.toFixed(1)}</em>
    </div>`;
  const body = document.getElementById("historyBody");
  if (body) {
    body.innerHTML = `<table class="sim-record"><thead><tr><th>上榜记录</th><th>推荐</th><th>综合分</th><th>赛果</th><th>比对</th></tr></thead><tbody>${rows || `<tr><td colspan="5" style="color:#87969c;text-align:center;padding:28px 8px">上榜后才会记在这里，完场后再比对</td></tr>`}</tbody></table>`;
  }
}

function renderDirection() {
  const rows = [...(board.direction || [])].sort((a, b) => (b.single_rate || 0) - (a.single_rate || 0) || String(a.kickoff || "").localeCompare(String(b.kickoff || "")));
  const body = document.getElementById("directionBody");
  if (!body) return;
  body.innerHTML = rows.map((row, index) => {
    const { single, cover } = zones(row);
    const ready = row.single_pick && row.single_pick.length;
    return `<article class="direction-row"><span class="direction-rank">${index + 1}</span><span class="direction-score">${row.single_rate || 0}</span><div class="direction-main"><b class="home-name">${row.home || ""}</b><span class="vs">VS</span><b class="away-name">${row.away || ""}</b><small>${kickDate(row)} ${kickTime(row)} ${row.league || ""}</small></div><div class="direction-pick">${ready ? `单选 ${single}　双选 ${single}或${cover}` : "暂无方向"}</div></article>`;
  }).join("") || `<div class="analysis">今天还没有可以按方向分排列的比赛。</div>`;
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
document.querySelectorAll(".plan-copy").forEach((btn) => btn.addEventListener("click", async () => {
  const node = document.getElementById(btn.dataset.copy);
  const text = (node?.innerText || "").trim();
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

function renderStake(plan) {
  const openNode = document.getElementById("planStakeOpen");
  if (!openNode) return;
  const stake = plan?.stake;
  const pending = stake?.open;
  const profit = stake?.profit || 0;
  const amountNode = document.getElementById("planStakeAmount");
  const profitNode = document.getElementById("planStakeProfit");
  const bustNode = document.getElementById("planStakeBust");
  if (amountNode) amountNode.textContent = pending ? pending.amount : "—";
  if (profitNode) {
    profitNode.textContent = profit > 0 ? `+${profit}` : String(profit);
    profitNode.className = profit > 0 ? "up" : profit < 0 ? "down" : "";
  }
  if (bustNode) bustNode.textContent = stake?.busts || 0;
  openNode.textContent = pending
    ? `${pending.issue} · ${(pending.codes || []).join(" ")} · 投入 ${pending.amount} · 待开奖`
    : "等待下一期";
  const log = document.getElementById("planStakeLog");
  if (!log) return;
  log.innerHTML = (stake?.rows || []).slice().reverse().map((row) => {
    const sign = row.profit > 0 ? `+${row.profit}` : row.profit;
    const mark = row.profit > 0 ? "ok" : "";
    return `<li><div class="meta"><b>${row.issue}</b><span>${row.result} · 百位 ${row.digit}</span></div><div>投入 ${row.amount} · ${(row.codes || []).join(" ")} · <b class="${mark}">${row.text} ${sign}</b> · 累计 ${row.total}</div></li>`;
  }).join("");
}
function planMark(hit) {
  if (hit == null) return "待开奖";
  return hit ? `<b class="ok">中</b>` : "未中";
}
function planLogRow(row, pending) {
  const hit = row.hit || {};
  return `<li><div class="meta"><b>${row.issue}</b><span>${pending ? "待开奖" : row.result}</span></div><div>10注 <span class="nums">${(row.straight || []).join(" ")}</span> ${planMark(pending ? null : hit.straight)}</div><div>组选 <span class="nums">${(row.zu || []).join(" ")}</span> ${planMark(pending ? null : hit.zu)}</div><div>100注 ${planMark(pending ? null : hit.n100)}</div><div>500注 ${planMark(pending ? null : hit.n500)}</div></li>`;
}
async function renderPlanBook() {
  const body = document.querySelector("#planRateTable tbody");
  const log = document.getElementById("planLog");
  if (!body || !log) return;
  let plan = null;
  let draws = null;
  try {
    plan = await fetchGithubJson("fc3d-plan.json");
  } catch {
    plan = null;
  }
  try {
    draws = await fetchGithubJson("fc3d.json");
  } catch {
    draws = null;
  }
  const lastDraw = draws && (draws.draws || []).slice(-1)[0];
  const lastIssue = document.getElementById("planLastIssue");
  const lastResult = document.getElementById("planLastResult");
  const lastDate = document.getElementById("planLastDate");
  if (lastDraw && lastIssue) lastIssue.textContent = lastDraw.issue || "—";
  if (lastDraw && lastResult && lastDraw.n) lastResult.innerHTML = lastDraw.n.map((digit) => `<i>${digit}</i>`).join("");
  if (lastDraw && lastDate) lastDate.textContent = lastDraw.date || "—";
  renderStake(plan);
  const rates = plan?.rates || {};
  body.innerHTML = [
    ["10注直选", "straight"],
    ["10注组选", "zu"],
    ["100注", "n100"],
    ["500注", "n500"]
  ].map(([label, key]) => {
    const cell = rates[key] || { hit: 0, n: 0 };
    const text = cell.n ? `${(100 * cell.hit / cell.n).toFixed(2)}%` : "—";
    return `<tr><td>${label}</td><td><b>${text}</b></td></tr>`;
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
  const past = (plan.history || []).slice().reverse();
  log.innerHTML = [planLogRow(open, true), ...past.map((row) => planLogRow(row, false))].join("");
}
renderPlanBook();

let simBalance = 1000, simInvested = 0, simCount = 0, simStrategy = "单场模拟";
let simOrders = [], dailyAutoInvested = 0;
function saveSim() {
  localStorage.setItem("mp-sim-book", JSON.stringify({ simBalance, simInvested, simCount, simOrders, dailyAutoInvested }));
}
function loadSim() {
  try {
    const saved = JSON.parse(localStorage.getItem("mp-sim-book") || "null");
    if (!saved) return;
    simBalance = saved.simBalance;
    simInvested = saved.simInvested;
    simCount = saved.simCount;
    simOrders = saved.simOrders || [];
    dailyAutoInvested = saved.dailyAutoInvested || 0;
  } catch (err) {
    simOrders = [];
  }
}
loadSim();
function settledOf(leg) {
  const recent = (board.history || {}).recent || [];
  return recent.find((item) => item.settled && item.match_no && item.match_no === leg.match_no)
    || recent.find((item) => item.settled && item.home === leg.home && item.away === leg.away && item.kickoff === leg.kickoff)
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
  saveSim();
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
  body.innerHTML = simOrders.map((order) => `<tr><td>${order.time}</td><td>${order.strategy}<br><small>${order.label}</small></td><td>${money(order.stake)}</td><td>${order.status}</td><td>${order.profit ? money(order.profit) : "—"}</td></tr>`).join("");
  updateSimSummary();
  saveSim();
}
function lockSp(row) {
  const odds = row.odds || {};
  return { "主胜": Number(odds.home) || 0, "平": Number(odds.draw) || 0, "客胜": Number(odds.away) || 0 };
}
function addOrder(strategy, label, stake, odds, totalPicks, legs, multiple) {
  simOrders.unshift({ id: Date.now() + Math.random(), time: new Date().toLocaleString("zh-CN", { hour12: false }), strategy, label, stake, odds, totalPicks, legs: legs || [], multiple: multiple || 1, hitPicks: 0, status: "待结算", payout: 0, profit: 0 });
  simBalance = Math.round((simBalance - stake) * 100) / 100;
  simInvested = Math.round((simInvested + stake) * 100) / 100;
  simCount += 1;
  renderOrders();
}
document.querySelectorAll(".sim-option").forEach((btn) => btn.addEventListener("click", () => {
  document.querySelectorAll(".sim-option").forEach((item) => item.classList.toggle("active", item === btn));
  simStrategy = btn.dataset.strategy;
}));
function fillSimChoices() {
  const select = document.getElementById("simMatch");
  if (!select) return;
  const listed = listedPool().slice().sort((a, b) => String(a.kickoff || "").localeCompare(String(b.kickoff || "")));
  if (simStrategy === "2串1" || simStrategy === "3串1" || simStrategy === "4串一") {
    const size = simStrategy === "3串1" ? 3 : simStrategy === "4串一" ? 4 : 2;
    const groups = listed.length >= size ? combinations(listed, size) : [];
    select.innerHTML = groups.map((group, index) => {
      const label = group.map((row) => `${kickDate(row)} ${row.home}`).join(" + ");
      return `<option value="${index}">组合${index + 1} ${label}</option>`;
    }).join("");
    return;
  }
  select.innerHTML = listed.map((row) => `<option value="${row.match_no || ""}">${kickDate(row)} ${row.league} · ${row.home} VS ${row.away}</option>`).join("");
}
document.querySelectorAll(".sim-option").forEach((btn) => btn.addEventListener("click", () => fillSimChoices()));
document.getElementById("placeSim").addEventListener("click", () => {
  const amount = Number(document.getElementById("simAmount").value);
  if (!Number.isFinite(amount) || amount <= 0) { showToast("请输入有效的模拟金额"); return; }
  const listed = listedPool().slice().sort((a, b) => String(a.kickoff || "").localeCompare(String(b.kickoff || "")));
  let legs = [];
  let strategy = "单场";
  if (simStrategy === "2串1" || simStrategy === "3串1" || simStrategy === "4串一") {
    const size = simStrategy === "3串1" ? 3 : simStrategy === "4串一" ? 4 : 2;
    const groups = combinations(listed, size);
    const group = groups[Number(document.getElementById("simMatch").value)];
    if (!group) { showToast("上榜场次不够组成这一串"); return; }
    strategy = simStrategy;
    legs = group.map((row) => ({ match_no: row.match_no, home: row.home, away: row.away, kickoff: row.kickoff, names: legChoice(row).names, sp: lockSp(row) }));
  } else {
    const row = listed.find((item) => (item.match_no || "") === document.getElementById("simMatch").value);
    if (!row) { showToast("只能投入上榜场次"); return; }
    const names = legChoice(row).names;
    if (names.some((name) => !lockSp(row)[name])) { showToast("这场没有体彩赔率"); return; }
    legs = [{ match_no: row.match_no, home: row.home, away: row.away, kickoff: row.kickoff, names, sp: lockSp(row) }];
  }
  if (legs.some((leg) => (leg.names || []).some((name) => !(leg.sp || {})[name]))) { showToast("这场没有体彩赔率"); return; }
  const bets = legs.reduce((prod, leg) => prod * Math.max(1, (leg.names || []).length), 1);
  const unit = bets * 2;
  if (amount % unit !== 0) { showToast(`这张票 ${bets} 注，金额要是 ${unit} 的整数倍`); return; }
  const multiple = amount / unit;
  if (amount > simBalance) { showToast("模拟余额不足"); return; }
  const label = legs.map((leg) => `${kickDate(leg)} ${leg.home} VS ${leg.away} ${leg.names.join("或")}`).join(" + ");
  addOrder(strategy, label, amount, 0, legs.length, legs, multiple);
  showToast("模拟投入已记账");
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
function loadBoard() {
  return fetchGithubJson("board.json").then((data) => {
    board = data;
    document.getElementById("clock").textContent = clockText(data.beijing_now);
    document.getElementById("count").textContent = "今日单场：" + (data.on_sale_count ?? "—");
    renderBoard();
    renderHistory();
    renderDirection();
    renderRate();
    renderOrders();
    renderRefresh(data.beijing_now);
  });
}
function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}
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
  loadBoard().then(() => renderPlanBook()).then(() => waitForFreshBoard(before)).then((fresh) => {
    if (!fresh) showToast("已重读最新数据。完场结算大约每 20 分钟跑一次。");
  }).catch(() => {
    document.getElementById("primary").innerHTML = `<div class="analysis">没有连上 GitHub。</div>`;
  }).finally(() => {
    button.disabled = false;
    button.textContent = "手动刷新";
  });
});
function applyDailyTheme() {
  const text = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Shanghai" }).format(new Date());
  const day = Number(text.slice(-2));
  const light = document.getElementById("lightTheme");
  if (light) light.media = day % 2 ? "all" : "not all";
}
applyDailyTheme();
setInterval(() => {
  applyDailyTheme();
  renderRefresh(board && board.beijing_now);
}, 60000);
renderOrders();
loadBoard().catch(() => {
  document.getElementById("primary").innerHTML = `<div class="analysis">没有读到数据。</div>`;
});
