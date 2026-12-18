const money = (n) => "¥" + Number(n || 0).toFixed(2);
const pickText = (row) => (row.pick || []).join(" 或 ");
const oddsText = (row) => {
  const o = row.odds || {};
  const n = (v) => (v ? Number(v).toFixed(2) : "—");
  return `胜平负 ${n(o.home)} / ${n(o.draw)} / ${n(o.away)}　让球 ${row.handicap || "—"} ${n(o.handicap_home)} / ${n(o.handicap_draw)} / ${n(o.handicap_away)}`;
};
const titleOf = (row) => `${row.match_no || ""} ${row.league || ""} ${row.kickoff || ""} · ${row.home} VS ${row.away}`;

function bar(points) {
  const p = points || {主胜: 0, 平: 0, 客胜: 0};
  return `<div class="bar"><span style="width:${p.主胜 || 0}%"></span><span style="width:${p.平 || 0}%"></span><span style="width:${p.客胜 || 0}%"></span></div>
    <div class="bar-labels"><b>${p.主胜}% 主胜</b><b>${p.平}% 平</b><b>${p.客胜}% 客胜</b></div>`;
}

function matchCard(row) {
  const p = row.points || {};
  const first = row.pick?.[0];
  const second = row.pick?.[1];
  return `<article class="match">
    <div class="match-head"><span>${titleOf(row)}</span><span class="score">把握 ${row.confidence} 分</span></div>
    <div class="prob">${p[first] || 0}% <small>${first || ""}</small>　或 ${p[second] || 0}% <small>${second || ""}</small></div>
    ${bar(p)}
    <div class="meta">${oddsText(row)}<br>${row.weather || "—"} · 首发${row.lineup || "未公布"} · ${row.move || "盘口 —"}${row.low_price ? " · 低赔谨慎" : ""}</div>
    <div class="analysis">${row.reason || ""}${row.why_out ? `<div class="down">未进主推：${row.why_out}</div>` : ""}</div>
  </article>`;
}

function miniCard(row, cls) {
  return `<article class="${cls}"><div class="card-top"><b>${titleOf(row)}</b><span class="score">${row.confidence} 分</span></div>
    <div class="big">${pickText(row)}</div>${bar(row.points)}
    <div class="subtext">${row.why_out ? "降级：" + row.why_out + "。" : ""}${row.weather || ""} · ${row.lineup || ""}<br>${row.reason || ""}</div></article>`;
}

function empty(text) {
  return `<div class="empty">${text}</div>`;
}

let board = null;
let mode = "2";

function renderCombos() {
  const combos = board?.combos || {};
  document.querySelectorAll("[data-mode]").forEach((btn) => {
    const item = combos[btn.dataset.mode];
    btn.disabled = !item;
    btn.classList.toggle("active", btn.dataset.mode === mode);
  });
  const item = combos[mode];
  const names = {2: "2串1", 3: "3串1", 4: "4串1"};
  if (!item) {
    document.getElementById("comboTitle").textContent = names[mode] + " 场次不足";
    document.getElementById("comboScore").textContent = "不硬凑";
    document.getElementById("comboCards").innerHTML = empty("上榜池场次不够组成这一串，按钮保持不可用。");
    return;
  }
  document.getElementById("comboTitle").textContent = `${names[mode]} · ${item.legs.length} 场`;
  document.getElementById("comboScore").textContent = `平均把握 ${item.confidence} · 保守参考赔率 ${item.odds}`;
  document.getElementById("comboCards").innerHTML = item.legs.map((leg) => `<article class="green-card"><div class="card-top"><b>${titleOf(leg)}</b><span class="score">${leg.confidence} 分</span></div><div class="big">${pickText(leg)}</div><p class="subtext">${leg.weather || ""} · ${leg.move || ""}</p></article>`).join("");
}

function renderHistory() {
  const h = board?.history || {};
  const card = (name, stat) => `<article class="today-card"><div class="card-top"><b>${name}</b><span class="score">${stat?.rate == null ? "—" : stat.rate + "%"}</span></div>
    <div class="big">已结算 ${stat?.settled || 0} · 命中 ${stat?.hits || 0}</div>
    <div class="subtext">每 10 场一批。${(stat?.batches || []).map((b) => `第 ${b.batch_no} 批 ${b.hits}/10 = ${b.rate}%`).join("；") || "还没有满 10 场的批次。"}
    ${stat?.progress ? `<br>进行中第 ${stat.progress.batch_no} 批：${stat.progress.hits}/${stat.progress.completed}，当前 ${stat.progress.rate}%` : ""}</div></article>`;
  const parlay = h.parlay || {};
  document.getElementById("historyCards").innerHTML = [
    card("主推单场命中率", h.primary),
    card("副推单场命中率", h.secondary),
    `<article class="today-card"><div class="card-top"><b>串关整票命中率</b><span class="score">${parlay.rate == null ? "—" : parlay.rate + "%"}</span></div><div class="big">已结算 ${parlay.settled || 0} · 全中 ${parlay.hits || 0}</div><div class="subtext">2串1 必须两场都落在各自双选里才算这张票命中。单场命中另算，不跟着整票一起判负。</div></article>`,
  ].join("");
  const rows = h.recent || [];
  document.getElementById("historyTable").innerHTML = `<thead><tr><th>日期</th><th>轨道</th><th>对阵</th><th>双选</th><th>比分</th><th>结果</th></tr></thead><tbody>${
    rows.length ? rows.map((row) => `<tr><td>${row.kickoff || ""}</td><td>${row.track || ""}</td><td>${row.match_no || ""} ${row.home} VS ${row.away}</td><td>${(row.pick || []).join(" / ")}</td><td>${row.score || "—"}</td><td>${row.settled ? (row.hit ? "命中" : "未中") : "待赛果"}</td></tr>`).join("") : `<tr><td colspan="6" class="empty">还没有推荐记录。主推或副推产生后会记在这里。</td></tr>`
  }</tbody>`;
}

function renderLedger() {
  const ledger = board?.ledger || {};
  document.getElementById("simBalance").textContent = money(ledger.balance ?? 1000);
  document.getElementById("simInvested").textContent = money(ledger.invested);
  document.getElementById("simPayout").textContent = money(ledger.payout);
  document.getElementById("simProfit").textContent = (ledger.profit > 0 ? "+" : "") + money(ledger.profit);
  document.getElementById("simCount").textContent = `${(ledger.orders || []).length} 笔`;
  const orders = ledger.orders || [];
  document.getElementById("ledger").innerHTML = `<thead><tr><th>时间</th><th>类型</th><th>内容</th><th>投入</th><th>状态</th><th>派彩</th><th>盈亏</th></tr></thead><tbody>${
    orders.length ? orders.map((order) => `<tr><td>${order.time || ""}</td><td>${order.type || ""}</td><td>${order.label || ""}</td><td>${money(order.stake)}</td><td>${order.status || ""}</td><td>${money(order.payout)}</td><td>${money(order.profit)}</td></tr>`).join("") : `<tr><td colspan="7" class="empty">还没有虚拟订单。出现主推或体彩单场后，下一次数据更新会按 ¥50 记账。</td></tr>`
  }</tbody>`;
}

function render() {
  const primary = board?.primary || [];
  const secondary = board?.secondary || [];
  const singles = board?.singles || [];
  const list = board?.board || [];
  document.getElementById("clock").textContent = (board?.beijing_now || "—") + " 北京时间";
  document.getElementById("updated").textContent = "上次更新 " + (board?.updated_at || "还没有");
  document.getElementById("count").textContent = "今日开售 " + (board?.on_sale_count ?? "—");
  const sources = board?.sources || {};
  document.getElementById("sources").innerHTML = ["lottery", "api_football", "weather"].map((key) => {
    const item = sources[key] || {};
    const name = {lottery: "体彩", api_football: "API", weather: "天气"}[key];
    return `<i class="${item.ok ? "ok" : "bad"}" title="${item.message || ""}">${name} ${item.ok ? "正常" : "待接通"}</i>`;
  }).join("");
  document.getElementById("primary").innerHTML = primary.length ? primary.map(matchCard).join("") : empty("主推池是空的。需要市场与实力模型前两名一致、把握至少 80、首发已确认，并且没有高危升水。");
  document.getElementById("secondary").innerHTML = secondary.length ? secondary.map((row) => miniCard(row, "today-card")).join("") : empty("副推池是空的。把握 70 到 79，或只差首发确认的场次会出现在这里。");
  document.getElementById("singles").innerHTML = singles.length
    ? `<div class="single-grid">${singles.map((row) => miniCard(row, "single-card")).join("")}</div>`
    : empty("今日没有单场");
  document.getElementById("board").innerHTML = `<thead><tr><th>编号</th><th>对阵</th><th>比分方向</th><th>把握</th><th>天气 / 首发 / 盘口</th><th>未入选原因</th></tr></thead><tbody>${
    list.length ? list.map((row) => `<tr><td>${row.match_no}<br>${row.league}</td><td>${row.kickoff}<br>${row.home} VS ${row.away}</td><td>${pickText(row)}<br>${bar(row.points)}</td><td>${row.confidence}</td><td>${row.weather}<br>${row.lineup}<br>${row.move}</td><td>${row.why_out || row.reason || ""}</td></tr>`).join("") : `<tr><td colspan="6" class="empty">${board ? "开售场次都已上榜，或名单还没读到。" : "正在读取 data/board.json"}</td></tr>`
  }</tbody>`;
  renderCombos();
  renderHistory();
  renderLedger();
}

document.querySelectorAll(".nav button").forEach((btn) => btn.addEventListener("click", () => {
  document.querySelectorAll(".nav button").forEach((item) => item.classList.toggle("active", item === btn));
  ["today", "history", "sim", "plan"].forEach((id) => {
    document.getElementById(id).style.display = btn.dataset.page === id ? (id === "today" ? "block" : "block") : "none";
  });
  document.getElementById("today").style.display = btn.dataset.page === "today" ? "block" : "none";
}));
document.querySelectorAll("[data-mode]").forEach((btn) => btn.addEventListener("click", () => {
  if (btn.disabled) return;
  mode = btn.dataset.mode;
  renderCombos();
}));

fetch("data/board.json?t=" + Date.now())
  .then((res) => {
    if (!res.ok) throw new Error(String(res.status));
    return res.json();
  })
  .then((data) => { board = data; render(); })
  .catch(() => {
    document.getElementById("primary").innerHTML = empty("没有读到 data/board.json。用 GitHub Pages 打开，或在这个目录执行 python3 -m http.server。");
  });
