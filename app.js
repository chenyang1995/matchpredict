const money = (n) => "¥" + Number(n).toFixed(2);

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
function openListed(row) {
  return onHome(row) && !kickoffStarted(row);
}
function whyDrop(row) {
  const books = ((row.book_odds || {}).books || []).map((book) => `${book.name} ${book.home} / ${book.draw} / ${book.away}`).join("<br>");
  const text = row.context || "";
  if (!text && !books) return "";
  return `<details class="why"><summary>更多数据</summary><div>${books}${books && text ? "<br>" : ""}${text}</div></details>`;
}
function zones(row) {
  const single = row.single_pick?.[0] || row.pick?.[0] || "主胜";
  const cover = (row.pick || []).find((name) => name !== single) || "平";
  return { single, cover };
}
const compactLayout = matchMedia("(max-width: 960px)");
let compactView = "scheduleView", recommendationView = "listedView";
function showMatchView() {
  const compact = compactLayout.matches;
  document.getElementById("scheduleView").hidden = compact && compactView !== "scheduleView";
  document.getElementById("todayPage").hidden = compact && compactView === "scheduleView";
  for (const id of ["listedView","singlesView","combosView"]) {
    document.getElementById(id).hidden = id !== recommendationView;
  }
  document.querySelectorAll(".switcher button").forEach(item=>{
    const view = item.closest("#compactTabs") ? compactView : recommendationView;
    item.setAttribute("aria-pressed", String(item.getAttribute("aria-controls") === view));
  });
}
document.querySelectorAll(".switcher button").forEach(button=>{
  button.addEventListener("click",()=>{
    compactView = button.getAttribute("aria-controls");
    if (compactView !== "scheduleView") recommendationView = compactView;
    showMatchView();
  });
});
compactLayout.addEventListener("change", showMatchView);
showMatchView();
function singleCard(row) {return fixtureLine(row,true,true)}
let board = { board: [], primary: [], secondary: [], history: {}, ledger: {} };
let recoveredParlays = [];
let storedHistory = null;
let historyOpenDate = "";
let simOpenDate = "";
let matchSearchRows = [];
function renderBoard() {
  if (!simOrders.length) loadSim();
  renderHomeFixtures();
  fillSimChoices();
  updateSimBook(settleSimOrders);
  renderOrders();
}
// Match numbers repeat each week. Only remove confirmed results for the same issue.
function issueKey(row) {
  return issueDate(row) + "/" + row.match_no;
}
let closedMatches = new Set();
function onHome(row) {
  return !row.started && !kickoffStarted(row) && !row.result && !row.void && !closedMatches.has(issueKey(row));
}
function renderHomeFixtures() {
  const qualified = listedPool().filter(onHome).sort((a, b) => String(a.kickoff || "").localeCompare(String(b.kickoff || "")));
  const core = document.getElementById("primary");
  const expanded = new Set([...core.querySelectorAll(".fixture[open]")].map(x=>x.dataset.match));
  core.innerHTML = fullListing().filter(onHome).map(r=>fixtureLine(r,true,false,true)).join("") || "暂无未开赛的上榜球队";
  core.querySelectorAll(".fixture").forEach(x=>x.open=expanded.has(x.dataset.match));
  renderCombos();
  const grid = document.getElementById("singleGrid");
  const open = new Set([...grid.querySelectorAll(".fixture[open]")].map(x=>x.dataset.match));
  grid.innerHTML = qualified.map(singleCard).join("") || `<div class="analysis">暂无未开赛的单场推荐。</div>`;
  grid.querySelectorAll(".fixture").forEach(x=>x.open=open.has(x.dataset.match));
  renderSaleList();
  renderGoals();
}

function saleRows() {
  const rows = [];
  const seen = new Set();
  for (const row of [...(board.primary || []), ...(board.secondary || []), ...(board.board || [])]) {
    const key = issueKey(row);
    if (seen.has(key)) continue;
    seen.add(key);
    rows.push(row);
  }
  return rows.sort((a, b) => String(a.kickoff || "").localeCompare(String(b.kickoff || "")) || String(a.match_no || "").localeCompare(String(b.match_no || "")));
}
function issueDate(row){
  const day=row.kickoff?.slice(0,10)||row.date;
  const weekday="日一二三四五六".indexOf(row.match_no?.[1]);
  if(!day||weekday<0)return day||"";
  const delta=(new Date(day+"T00:00:00Z").getUTCDay()-weekday+7)%7;
  return delta===1?shiftDay(day,-1):day;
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
function listingReason(r,on,pick) {
  if(!on) return r.why_out || (r.qualified ? "本轮未进入推荐名单" : "暂无明确的未上榜原因");
  const model = (r.seven?.tags?r.points:r.model_points)?.[pick], market = r.market_points?.[pick];
  if(model == null || market == null) return r.reason?.split("。")[0] || "缺少赛前概率记录";
  const stable = r.move?.endsWith("正常") ? "，赔率变动正常" : "";
  return `${r.seven?.tags?"七维":"模型"}与市场均看${pick}（${model}% / ${market}%）${stable}`;
}
function fixtureLine(r,on,single=false,listed=false) {
  const pick = r.single_pick?.[0] || r.pick?.[0];
  const odds = r.odds || {};

  const other = ["主胜","平","客胜"].find(name=>!(r.pick||[]).includes(name));
  const stats = listed && pick ? `<span class="core-stats">基础 ${r.model_points?.[pick]??"—"}%　市场 ${r.market_points?.[pick]??"—"}%　${other||""} ${r.points?.[other]??"—"}%</span>` : "";

  const handicap = odds.handicap_home ? `让球（${r.handicap||""}） ${odds.handicap_home} / ${odds.handicap_draw} / ${odds.handicap_away}` : "";

  const choices = pick ? `<b>单选 ${pick} ${r.single_rate||""}${r.single_rate?"%":""}</b><span class="dual">双选 ${r.pick.join(" / ")} ${r.dual_rate?r.dual_rate+"%":""}</span>` : (r.handicap && odds.handicap_home?"让球 "+r.handicap+" · 胜平负待补":"暂无完整预测");
  const reason = listingReason(r,on,pick);
  const info = r.reason || [r.context,r.injury,r.weather,r.lineup].filter(Boolean).join("。") || "暂无详细资料";
  const probs = ["主胜","平","客胜"].map(name=>`${name} ${r.points?.[name]??"—"}%`).join("　");
  const featured = on && !r.archived;
  const drawBadge = featured ? drawWarning(r) : "";
  return `<details data-match="${issueKey(r)}" class="fixture compact ${on?"ranked":""}${featured?" featured-fixture":""}">
    ${featured ? rankedSummary(r, choices, drawBadge) : compactSummary(r,on,choices,r.archived?r.score||matchPhase(r):"")}
    <div class="explanation">
      <p>${r.kickoff}　${r.league||""}　${r.score||""} ${r.result||""}　${on?"上榜":"未上榜"}</p>
      <p><b>${on?"上榜原因":"未上榜原因"}</b>　${r.archived?r.why_out||r.reason||"当时未保存理由":reason}</p>
      ${r.archived?"":riskLine(r)+stats}
      ${r.archived?"":`      ${oddsLine(r)}${handicap}<br>${r.move||""}
      <p>${probs}</p>${analysisDetail(r)}<p>${info}</p>
      ${whyDrop({...r,context:info.includes(r.context)?"":r.context})}`}
    </div>
  </details>`;
}
function handicapNotice(row) {
  const market = (board.goal_fixtures || []).find(item =>
    item.kickoff === row.kickoff && item.match_no === row.match_no);
  const tip = market?.line_tip;
  const skip = reason => "让球暂不投入 · " + reason;
  if (!market?.line_open) return skip(market?.line_open === false ? "未开售" : "开售清单待同步");
  if (!tip || tip.value !== Number(row.handicap)) return skip("盘口待核对");
  const index = tip.pick;
  const probability = tip.prob?.[index];
  const price = Number(tip.prices?.[index]);
  const current = Number(row.odds?.[["handicap_home","handicap_draw","handicap_away"][index]]);
  if (!Number.isFinite(price) || price <= 1 || current !== price || !(probability > 0 && probability <= 100))
    return skip("概率或赔率待核对");
  if (!market.line_ranked) return skip(market.line_reason || "未达到让球上榜条件");
  if (row.seven?.tags?.includes("数据不足") || !row.seven?.tags) return skip("七维资料不足");
  if (probability * price <= 100) return skip("模型概率未超过保本概率");
  return `让球仅供模拟 · ${["让胜","让平","让负"][index]} ${probability}% · 保本概率 ${(100 / price).toFixed(1)}%`;
}
function rankedSummary(row, choices, drawBadge) {
  const odds = row.odds || {};
  const labels = [["主","home"],["平","draw"],["客","away"]];
  const handicap = row.handicap && labels.some(([,key])=>odds["handicap_"+key] != null);
  const price = value => Number(value) > 1 ? Number(value).toFixed(2) : "—";
  const kick = (row.kickoff || "").replace(/^\d{4}-(\d{2})-(\d{2}) /,(_,m,d)=>`${Number(m)}月${Number(d)}日 `);
  return `<summary class="featured-summary">
    <span class="featured-meta">
      <span><b>${row.match_no}</b><span>${row.league || ""}</span><span>${matchPhase(row)}</span></span>
      <time>${kick}</time>
    </span>
    <span class="featured-teams"><strong>${row.home}</strong><em>VS</em><strong>${row.away}</strong></span>
    <span class="featured-odds">${labels.map(([label,key])=>`<span>${label}<b>${price(odds[key])}</b></span>`).join("")}</span>
    ${handicap ? `<span class="featured-handicap"><b>让球 ${Number(row.handicap)>0?"+":""}${Number(row.handicap)}</b>
        <span>${labels.map(([label,key])=>`<span>${{主:"让胜",平:"让平",客:"让负"}[label]} <b>${price(odds["handicap_"+key])}</b></span>`).join("")}</span></span>` : ""}
    ${handicap ? `<small class="line-notice">${handicapNotice(row)}</small>` : ""}
    ${drawBadge}
    <span class="featured-footer"><span class="compactpick">${choices}</span><span class="resultmark">${row.confidence!=null?row.confidence+"分":""} <span class="star">★ 上榜</span></span></span>
  </summary>`;
}
function compactSummary(r,on,choices,state=""){
  return `<summary><span class="clockcode">${r.match_no}<b>${kickTime(r)}</b></span>
    <span class="matchbody"><strong>${r.home} <em>VS</em> ${r.away}</strong><span class="compactpick">${choices}</span></span>
    <span class="resultmark">${state|| (r.confidence!=null?r.confidence+"分":"")}${on?'<span class="star">★ 上榜</span>':'<i>›</i>'}</span></summary>`;
}
const searchToggle=document.getElementById("searchToggle");
searchToggle.onclick=()=>{
  const show=document.getElementById("refreshBar").classList.toggle("opened");
  searchToggle.setAttribute("aria-expanded",String(show));
  if(show)matchSearch.focus();
};
document.querySelector(".logo").onclick=e=>{
  const box=document.getElementById("posterBox");
  box.hidden=!box.hidden;
  e.currentTarget.setAttribute("aria-expanded",String(!box.hidden));
  if(!box.hidden){document.querySelector('[data-page="home"]').click();loadSlide(posterIndex)}
};
const saleDay=document.getElementById("saleDay"), onlyListed=document.getElementById("onlyListed");
let activeDay="", calendarStart="";
saleDay.onchange=()=>{activeDay=saleDay.value;calendarStart="";renderSaleList()};
onlyListed.onchange=renderSaleList;
const dayStrip=document.getElementById("issueDays");
dayStrip.onclick=e=>{
  const btn=e.target.closest("button");
  if(!btn)return;
  if(btn.dataset.jump)calendarStart=shiftDay(calendarStart,Number(btn.dataset.jump));
  else {activeDay=btn.dataset.issue;onlyListed.checked=false}
  renderSaleList();
};
function archivedFixtures(){
  const index=new Map();
  for(const s of matchSearchRows){
    if(!s.kickoff||!s.match_no||(!kickoffStarted(s)&&!s.result&&!s.void))continue;
    const key=issueKey(s), prev=index.get(key);
    if(prev?.date===issueDate(s)||prev && s.date!==issueDate(s)&&prev.date>s.date)continue;
    const dual=Number((s.reason||"").match(/双选[^。]*?胜率\s*(\d+)%/)?.[1]);
    index.set(key,{...s,archived:true,single_pick:s.pick||[],pick:s.dual||[],dual_rate:dual});
  }
  for(const d of storedHistory?.draws||[]){
    if(!d.kickoff||!d.match_no||(!kickoffStarted(d)&&!d.result&&!d.void))continue;
    const key=issueKey(d),r=index.get(key);
    index.set(key,{...r,...d,archived:true});
  }
  return index;
}
function drawWarning(row) {
  if (!row.seven?.tags?.includes("防平") && !row.analysis?.draw_alert) return "";
  const probability = Number(row.analysis?.draw ?? row.points?.["平"]);
  if (!(probability > 0 && probability <= 100)) return "";
  const reasons = (row.analysis?.reasons || []).filter(reason => reason !== "七维模型提示防平").slice(0,2);
  if (row.pick?.length === 2 && !row.pick.includes("平")) reasons.push("双选未覆盖平局");
  return `<span class="draw-badge"><b>⚠ 留意平局 ${probability}%</b>${reasons.length?`<small>${reasons.join(" · ")}</small>`:""}</span>`;
}
function renderSaleList(){
  const keys=new Set(fullListing().filter(onHome).map(issueKey));
  const all=archivedFixtures();
  for(const r of saleRows().filter(onHome))all.set(issueKey(r),r);
  const rows=[...all.values()].sort((a,b)=>issueKey(a).localeCompare(issueKey(b)));
  const days=[...new Set(rows.map(issueDate))].sort();
  const today=beijingToday();
  if(!activeDay)activeDay=days.find(d=>d>=today)||days.at(-1)||today;
  if(!calendarStart)calendarStart=shiftDay(activeDay,-2);
  saleDay.replaceChildren(...days.map(d=>new Option(d,d)));
  saleDay.value=activeDay;
  const week="日一二三四五六";
  dayStrip.innerHTML='<button aria-label="前五天" data-jump="-5">‹</button>'+Array.from({length:5},(_,i)=>{
    const d=shiftDay(calendarStart,i);
    return `<button data-issue="${d}" aria-label="${d}" aria-pressed="${d===activeDay}" ${days.includes(d)?"":"disabled"}>周${week[new Date(d+"T00:00:00Z").getUTCDay()]}<b>${Number(d.slice(-2))}</b></button>`;
  }).join("")+'<button aria-label="后五天" data-jump="5">›</button>';
  const group=rows.filter(r=>issueDate(r)===activeDay);
  const ranked=r=>r.archived?Boolean(r.listed)&&activeDay<today:keys.has(issueKey(r));
  const count=group.filter(ranked).length;
  document.getElementById("saleCount").innerHTML=`<b>${recordLabel(activeDay)}　${group.length} 场</b>　${activeDay<today?"曾上榜":"上榜"} ${count} 场`;
  const box=document.getElementById("saleList");
  const expanded=new Set([...box.querySelectorAll(".fixture[open]")].map(x=>x.dataset.match));
  box.innerHTML=group.filter(r=>!onlyListed.checked||ranked(r)).map(r=>fixtureLine(r,ranked(r))).join("")||(group.length?"当天暂无上榜场次":"暂无场次");
  box.querySelectorAll(".fixture").forEach(x=>x.open=expanded.has(x.dataset.match));
}

const resultDay=document.getElementById("resultDay");
resultDay.onchange=renderResults;
function renderResults(){
  const h=storedHistory||{}, map=new Map();
  for(const r of [...saleRows(),...matchSearchRows,...(board.history?.recent||[]),...(h.listed||[]),...(h.sale||[]),...(h.draws||[])]){
    if(!r.match_no||!r.kickoff||(!r.result&&!r.void&&!kickoffStarted(r)))continue;
    const k=issueKey(r), old=map.get(k);
    if(!old || (!old.result && !old.void) || r.result || r.void)map.set(k,r);
  }
  const rows=[...map.values()].sort((a,b)=>a.match_no.localeCompare(b.match_no));
  closedMatches = new Set(rows.filter(r => r.result || r.void).map(issueKey));
  const days=[...new Set(rows.map(issueDate))].sort().reverse(), prev=resultDay.value;
  resultDay.replaceChildren(...days.map(d=>new Option(d,d)));
  if(days.includes(prev))resultDay.value=prev;
  document.getElementById("resultsList").innerHTML=rows.filter(r=>issueDate(r)===resultDay.value).map(r=>
    `<div class="scoreline"><span>${r.match_no}<small>${r.league||""}</small></span><b>${r.home}　${r.score||"vs"}　${r.away}<small>${r.kickoff.slice(5)} ${r.half?" · 半场 "+r.half:""}</small></b><span>${r.void?"作废":r.result||matchPhase(r)}</span></div>`).join("")||"暂无赛果";
}
function fullListing() {
  const rows = [];
  const seen = new Set();
  for (const row of [...(board.primary || []), ...(board.secondary || [])]) {
    const key = issueKey(row);
    if (seen.has(key)) continue;
    seen.add(key);
    rows.push(row);
  }
  return rows.sort((a, b) => (b.confidence || 0) - (a.confidence || 0));
}
function listedPool() {
  return fullListing();
}
function listedKeys() {
  return new Set(fullListing().map((row) => row.match_no || head(row)));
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
  if(row.choices)return {names:row.choices,dual:row.choices.length>1};
  if(!row.pick?.length)return {names:[],dual:false};
  const { single, cover } = zones(row);
  if ((row.single_rate || 0) >= 60) return { names: [single], dual: false };
  return { names: [single, cover], dual: true };
}
function legOdds(row, names) {
  const map = { "主胜": "home", "平": "draw", "客胜": "away" };
  return names.map((name) => Number((row.odds || {})[(row.useLine?"handicap_":"")+map[name]]) || 0);
}
const multiplierInput = document.getElementById("multiple");
function quoteCombination(group,multiple){
  const legs = group.map(row=>{
    const names=legChoice(row).names;
    return {row,names,prices:legOdds(row,names)};
  });
  const count=legs.reduce((n,leg)=>n*leg.names.length,1);
  const quote={legs,count,cost:count*2*multiple,cases:[]};
  if(!Number.isSafeInteger(multiple)||multiple<1||!Number.isSafeInteger(quote.cost)||legs.some(leg=>leg.prices.some(sp=>!(sp>1))))return quote;
  let lowest=Infinity, highest=0, minOdds=Infinity, maxOdds=0;
  function record(prices,names){
    const odds=prices.reduce((a,b)=>a*b,1);
    const payout=officialRound(oneBetPrize(prices)*multiple);
    minOdds=Math.min(minOdds,odds);
    maxOdds=Math.max(maxOdds,odds);
    lowest=Math.min(lowest,payout);
    highest=Math.max(highest,payout);
    if(count<=16)quote.cases.push({names,odds,payout});
  }
  function visit(i,prices,names){
    if(i===legs.length)return record(prices,names);
    // On either side of the existing tax threshold payouts are monotone.
    if(count>16){
      const rest=legs.slice(i);
      const lo=prices.concat(rest.map(leg=>Math.min(...leg.prices)));
      const hi=prices.concat(rest.map(leg=>Math.max(...leg.prices)));
      if(officialRound(lo.reduce((p,x)=>p*x,2))>10000 ||
         officialRound(hi.reduce((p,x)=>p*x,2))<=10000){
        record(lo,[]);record(hi,[]);return;
      }
    }
    legs[i].prices.forEach((price,j)=>visit(i+1,prices.concat(price),names.concat(legs[i].names[j])));
  }
  visit(0,[],[]);
  return {...quote,lowest,highest,minOdds,maxOdds};
}
function priceText(n){return String(Number(n.toFixed(5)))}
function comboGroupCard(group){
  const multiple=Number(multiplierInput.value);
  const score=Math.round(group.reduce((n,r)=>n+(r.confidence||0),0)/group.length);
  const q=quoteCombination(group,multiple);
  const lines=q.legs.map(({row,names,prices})=>{
    const options=names.map((name,i)=>name+" "+(prices[i]?prices[i].toFixed(2):"—")).join(" / ");
    return `<div class="combo-leg"><span><small>${row.match_no} · ${row.league} · ${row.kickoff.slice(5)}</small><b>${row.home} vs ${row.away}</b></span><strong>${row.useLine?"让球 "+row.handicap+" · ":""}${options}</strong></div>`;
  }).join("");
  const range=(lo,hi,format)=>format(lo)+(lo===hi?"":" 至 "+format(hi));
  let summary="缺少对应玩法赔率，暂无法计算。";
  if(!Number.isSafeInteger(multiple)||multiple<1||!Number.isSafeInteger(q.cost))summary="请输入有效的正整数倍数。";
  else if(q.lowest!=null){
    const outcomes=q.cases.length>1?`<details class="outcomes"><summary>逐注返奖 · ${q.count} 注</summary>${q.cases.map(c=>`<p>${c.names.join(" × ")}　${priceText(c.odds)} 倍　${money(c.payout)}</p>`).join("")}</details>`:"";
    summary=`<div class="calc-line">组合赔率 <b>${range(q.minOdds,q.maxOdds,priceText)}</b></div>
      <div class="calc-line">${q.count} 注 × 2 元 × ${multiple} 倍 <b>合计 ${money(q.cost)}</b></div>
      <div class="calc-line payout">命中返奖 <b>${range(q.lowest,q.highest,money)}</b></div>
      <div class="calc-line">命中净盈亏 <b>${range(q.lowest-q.cost,q.highest-q.cost,signedMoney)}</b></div>${outcomes}`;
  }
  return `<article class="slip"><div class="card-top"><b>${group.length}串1 · 组合试算</b><span>均分 ${score}</span></div>${lines}<div class="estimate">${summary}</div></article>`;
}
const comboList = document.getElementById("custom");
const comboResult = document.getElementById("customResult");
const clearCombo = document.getElementById("clearCombo");
const calculateCombo = document.getElementById("calculateCombo");
const comboPresets = document.getElementById("comboPresets");
let comboPool = [];
let comboSignature = "";
function comboKey(row) {
  return JSON.stringify([row.match_no, row.kickoff, row.home, row.away]);
}
const results3=["主胜","平","客胜"];
const choicesByGame=new Map();
function gameState(row){
  const key=comboKey(row);
  if(!choicesByGame.has(key)){
    const useLine=!(row.odds?.home>1);
    choicesByGame.set(key,{useLine,choices:useLine?[]:[...legChoice(row).names]});
  }
  return choicesByGame.get(key);
}
function selectedGames() {
  return [...comboList.querySelectorAll("input:checked")].map(input=>{
    const r=comboPool[input.value];
    return {...r,...gameState(r)};
  });
}
function showChoices(input){
  const row=comboPool[input.value], state=gameState(row);
  const root=input.closest(".selection");
  const editor=root.querySelector(".choice-editor");
  editor.hidden=!input.checked;
  const plain=legOdds(row,results3), line=legOdds({...row,useLine:true},results3);
  const available=line.every(n=>n>1) && /^[+-]?\d+$/.test(row.handicap);
  const prices=state.useLine?line:plain;
  root.querySelector("label b").textContent=(state.useLine?"让 "+row.handicap+" ":"")+(state.choices.join("或")||"待选");
  root.querySelector(".small-sp").textContent=(state.useLine?"让球":"胜平负")+"　"+prices.map(x=>x||"—").join(" / ");
  if(editor.hidden)return;
  editor.innerHTML=`<div><button type="button" data-play="0" aria-pressed="${!state.useLine}" ${plain.every(x=>x>1)?"":"disabled"}>胜平负</button>
    <button type="button" data-play="1" aria-pressed="${state.useLine}" ${available?"":"disabled"}>让球 ${available?row.handicap:"暂缺"}</button></div>
    <div>${results3.map((name,i)=>`<button type="button" data-pick="${i}" aria-pressed="${state.choices.includes(name)}" ${prices[i]>1?"":"disabled"}>${state.useLine?["让胜","让平","让负"][i]:name} <small>${prices[i]||"—"}</small></button>`).join("")}</div>`;
}
comboList.addEventListener("click",e=>{
  const b=e.target.closest("button");
  if(!b)return;
  const input=b.closest(".selection").querySelector("input");
  const row=comboPool[input.value], state=gameState(row);
  if(b.dataset.play!=null){
    const useLine=b.dataset.play==="1";
    if(state.useLine!==useLine){
      state.useLine=useLine;
      state.choices=useLine?[]:[...legChoice(row).names];
    }
  }else{
    const name=results3[Number(b.dataset.pick)];
    state.choices=state.choices.includes(name)?state.choices.filter(x=>x!==name):[...state.choices,name];
  }
  showChoices(input);
  updateComboSelection();
  input.closest(".selection").querySelector(b.dataset.play!=null?`[data-play="${b.dataset.play}"]`:`[data-pick="${b.dataset.pick}"]`)?.focus({preventScroll:true});
});
function validGroup(group){
  return group.length>=2 && group.length<=8 && group.every(r=>openListed(r) && r.choices.length>0 &&
    (!r.useLine||/^[+-]?\d+$/.test(r.handicap)) && legOdds(r,r.choices).every(n=>n>1));
}
function updateComboSelection() {
  const count = selectedGames().length;
  document.getElementById("selectedCount").textContent = count >= 2
    ? `已选 ${count} 场 · ${count}串1` : count === 1 ? "已选 1 场 · 再选 1 场" : "至少选 2 场";
  clearCombo.disabled = count === 0;
  if(count>8)document.getElementById("selectedCount").textContent="最多选 8 场";
  else if(count>=2 && !validGroup(selectedGames()))document.getElementById("selectedCount").textContent="请为每场选择有效方向";
  calculateCombo.disabled = !validGroup(selectedGames()) || !multiplierInput.validity.valid ||
    !Number.isSafeInteger(multiplierInput.valueAsNumber);
  comboResult.replaceChildren();
}
function setComboSelection(keys) {
  for (const input of comboList.querySelectorAll("input")) {
    input.checked = keys.has(comboKey(comboPool[input.value]));
    showChoices(input);
  }
  updateComboSelection();
}
function renderCombos() {
  const ranked=fullListing().filter(openListed);
  const rows = [...ranked,...saleRows().filter(r=>openListed(r)&&!ranked.includes(r)&&(r.odds?.home>1||r.odds?.handicap_home>1))];
  // Keep the checked rows, keyboard focus and scroll position during timer refreshes.
  const signature = JSON.stringify(rows.map(r => [
    comboKey(r), r.handicap, r.league, r.confidence, r.single_rate, legChoice(r).names, r.odds
  ]));
  if (signature === comboSignature) return;
  const keys = new Set(selectedGames().map(comboKey));
  for(const row of rows){
    const prev=comboPool.find(x=>comboKey(x)===comboKey(row));
    if(prev && prev.handicap!==row.handicap && gameState(prev).useLine){
      choicesByGame.delete(comboKey(row));keys.delete(comboKey(row));
    }
  }
  comboSignature = signature;
  comboPool = rows;
  comboList.innerHTML = rows.map((r,i) => `<div class="selection"><label>
    <input type="checkbox" value="${i}">
    <span><small>${r.match_no} · ${r.league} · ${r.kickoff.slice(5)} ${ranked.includes(r)?" · 上榜":""}</small>
      <strong>${r.home} <em>vs</em> ${r.away}</strong><small class="small-sp"></small></span><b></b>
  </label><div class="choice-editor" hidden></div></div>`).join("") || "暂无未开赛的上榜比赛";
  setComboSelection(keys);
  if (keys.size !== selectedGames().length) comboResult.textContent = "已移除开赛或下榜的场次，请重新确认。";
  if (comboPresets.open) renderComboPresets();
}
comboList.addEventListener("change", e=>{showChoices(e.target);updateComboSelection()});
multiplierInput.addEventListener("input", updateComboSelection);
clearCombo.addEventListener("click", () => {choicesByGame.clear();setComboSelection(new Set())});
document.getElementById("comboForm").addEventListener("submit", event => {
  event.preventDefault();
  const group = selectedGames();
  if (group.some(kickoffStarted)) {
    renderCombos();
    return;
  }
  if (group.length < 2 || calculateCombo.disabled) return;
  comboResult.innerHTML = comboGroupCard(group);
});

function renderComboPresets() {
  const size = Number(comboPresets.querySelector("button.active").dataset.size);
  const groups = combinations(bettableListed(), size);
  const cards = document.getElementById("comboCards");
  cards.innerHTML = groups.map(group => `<div class="preset-row">
    <div>${group.map(r => `<div><small>${r.match_no}</small> ${r.home} vs ${r.away}<small> ${legChoice(r).names.map(n=>n+" "+legOdds(r,[n])[0]).join(" / ")}</small></div>`).join("")}</div>
    <button type="button">选用</button>
  </div>`).join("") || `未开赛的精选场次不足 ${size} 场`;
  cards.querySelectorAll("button").forEach((button, i) => button.onclick = () => {
    const group = groups[i];
    if (group.some(kickoffStarted)) {
      renderCombos();
      comboResult.textContent = "精选场次已开赛，请重新选择。";
      return;
    }
    group.forEach(r=>choicesByGame.delete(comboKey(r)));
    setComboSelection(new Set(group.map(comboKey)));
    comboPresets.open = false;
    comboList.querySelector(":checked")?.scrollIntoView({block:"nearest"});
    calculateCombo.focus();
  });
}
comboPresets.addEventListener("toggle", () => {
  if (comboPresets.open) renderComboPresets();
});
const presetButtons = comboPresets.querySelectorAll("[data-size]");
presetButtons.forEach(button => button.addEventListener("click", () => {
  for (const item of presetButtons) {
    item.classList.toggle("active", item === button);
    item.setAttribute("aria-pressed", String(item === button));
  }
  renderComboPresets();
}));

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
  return dual.length === 2 ? dual : [];
}
function shownPick(row, mode) {
  if(mode==="single")return singlePick(row);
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
  return now < start + 115 * 60 * 1000 ? "比赛中" : "待同步赛果";
}
function resultState(row, mode) {
  const phase = matchPhase(row);
  if (phase !== "done") return phase;
  return matchHit(row, mode)==null?"缺预测":matchHit(row, mode) ? "中" : "未中";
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
  const rows = [...(stored.primary || []), ...(stored.secondary || []), ...(history.recent || []), ...(history.listed || []), ...(stored.listed || []), ...(stored.sale || [])];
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
  return `命中 ${hits}　未中 ${settled - hits}　中奖率 ${(hits / settled * 100).toFixed(1)}%`;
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
    if (states.some(item => item.phase === "待同步赛果")) return { ...ticket, settled:false, hit:null, phase:"待同步赛果" };
    const playing = states.some(item => item.phase === "比赛中");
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
  const archive = archiveListed();
  const listed = capListedByDate(archive);
  const parlayMode = mode === "2" || mode === "3" || mode === "4";
  const kind = mode === "2" ? "2串1" : mode === "3" ? "3串1" : mode === "4" ? "4串1" : "";
  const title = parlayMode ? kind : mode === "single" ? "单场" : "上榜双向";
  // Keep the original daily top ten for rates. Other stored rows are view-only.
  const records = parlayMode ? archiveParlays().filter(row => (row.kind || "2串1") === kind) : archive;
  const pool = [], others = [];
  for (const row of records) {
    const counted = parlayMode ? parlayInListed(row, listed) : listed.includes(row);
    const target = counted ? pool : others;
    target.push(parlayMode ? settleTicket(row, counted ? listed : archive) : row);
  }
  const dates = [...new Set(records.map(recordKey).filter(Boolean))].sort((a, b) => b.localeCompare(a));
  if (historyOpenDate && !dates.includes(historyOpenDate)) historyOpenDate = "";
  const recent = parlayMode
    ? pool.filter((row) => inLastDays(row, 15))
    : listedForDate(pool.filter((row) => inLastDays(row, 15)), "all");
  const recentRate = historyRate(mode, recent);
  document.getElementById("historyStats").innerHTML = `<strong>${title} · 近 15 日中奖率</strong><span>${historyRateLine(recentRate)}</span>`;
  const body = document.getElementById("historyBody");
  if (!body) return;
  if (!historyOpenDate) {
    const buttons = dates.map((day) => {
      const rows = pool.filter((row) => recordKey(row) === day);
      const rate = historyRate(mode, rows);
      return `<button type="button" data-date="${day}"><b>${day}</b><span>${historyRateLine(rate)}</span></button>`;
    }).join("");
    body.innerHTML = `<div class="history-days">${buttons || `<div class="history-empty">还没有按日期记下的记录</div>`}</div>`;
    return;
  }
  const forDay = rows => rows.filter(row => recordKey(row) === historyOpenDate)
    .sort((a,b) => String(b.kickoff || "").localeCompare(String(a.kickoff || "")));
  const visible = forDay(pool);
  const extra = forDay(others);
  const dayRate = historyRate(mode, visible);
  const options = dates.map((day) => `<option value="${day}"${day === historyOpenDate ? " selected" : ""}>${day}</option>`).join("");
  function historyCard(row, source) {
    const legs=parlayMode ? row.legs||[] : [row];
    const state=parlayMode?ticketState(row):resultState(row,mode);
    const misses=[];
    const detail=legs.map((leg,i)=>{
      const game=parlayMode?findListed(source,leg,row.date)||leg:row;
      const picks=parlayMode?row.picks?.[i]||leg.pick||[]:shownPick(row,mode);
      const verdict=game.result?(picks.includes(game.result)?"命中":"未中 · 选择未覆盖"+game.result):matchPhase(game);
      const forecast = matchSearchRows.find(r=>r.date===row.date && r.home===leg.home && r.away===leg.away && r.match_no===leg.match_no);
      const missed = game.result && !picks.includes(game.result);
      if (missed && !game.void && picks.length) {
        const home=picks.includes("主胜"), away=picks.includes("客胜");
        const name=home!==away ? (home?leg.home:leg.away) : leg.home+" vs "+leg.away;
        misses.push(`<span class="miss"><b>${name} 未中</b>　预测 ${picks.join("或")} · 实际 ${game.score||""} ${game.result}</span>`);
      }
      const review = missed ? postMatch(game,picks)+(forecast?.single_rate ? `<br>赛前单选 ${forecast.pick?.[0]||""} ${forecast.single_rate}%${forecast.reason?" · "+forecast.reason:""}`:""):"";
      return `<p>${game.kickoff||leg.kickoff||""}　${leg.match_no||""} ${leg.home} vs ${leg.away}　综合分 ${game.confidence??leg.confidence??"—"}　预测 ${picks.join("或")||"—"}　${game.score||""} ${game.result||""}　<b>${verdict}</b>${review}</p>`;
    }).join("");
    const names = legs.map(l=>l.home+" vs "+l.away).join(" / ") || (row.api_fixture_ids||[]).join(" / ") || kind;
    const meta = parlayMode ? "" : `<small class="history-meta">${row.kickoff||""}　${row.match_no||""}　综合分 ${row.confidence??"—"}　预测 ${shownPick(row,mode).join("或")||"—"}　赛果 ${row.score||"—"} ${row.result||""}</small>`;
    return `<details class="sheet"><summary>${names}　<b>${misses.length && !row.settled && parlayMode?"整票待结算":state}</b>${meta}${misses.join("")}</summary>${detail||"缺少逐场记录"}</details>`;
  }
  let table = visible.map(row => historyCard(row, listed)).join("");
  if (extra.length) {
    table += `<section id="otherRecords"><h3>其他存档 · ${extra.length} ${parlayMode?"张":"场"} <small>不计入中奖率</small></h3>${extra.map(row => historyCard(row,archive)).join("")}</section>`;
  }
  body.innerHTML = `<div class="history-daybar"><label class="date-select">日期<select id="historyDate" aria-label="日期">${options}</select></label><button type="button" class="history-back" data-back="1">返回日期</button><span>${historyRateLine(dayRate)}</span></div>${table}`;
}

function searchListedPick(row) {
  const single = row.pick || [];
  const dual = row.dual && row.dual.length ? row.dual : single;
  return dual.length ? dual : single;
}
function searchState(row) {
  if (row.result) return searchListedPick(row).includes(row.result) ? "中" : "未中";
  const phase = matchPhase(row);
  return phase;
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
  const byFixture = new Map();
  for(const r of matchSearchRows){
    const id=r.api_fixture_id||[r.kickoff,r.home,r.away].join("/");
    const old=byFixture.get(id);
    if(!old||(!old.listed && r.listed)||(old.listed===r.listed && r.date>old.date)) byFixture.set(id,r);
  }
  const results=new Map((storedHistory?.draws||[]).filter(r=>r.api_fixture_id && r.result).map(r=>[r.api_fixture_id,r]));
  const hits = [...byFixture.values()].map(r=>({...r,...results.get(r.api_fixture_id),date:kickDate(r)||r.date})).filter((row) => [row.date, row.match_no, row.home, row.away, row.kickoff].join(" ").toLowerCase().includes(query)).sort((a, b) => String(b.date || "").localeCompare(String(a.date || "")));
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
      <div class="search-teams"><span>${row.kickoff || row.date || ""}</span><strong>${row.home || ""} vs ${row.away || ""}</strong></div>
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
    const label = live ? ["原模型", "七维模型"][i] : ["基础实力", "加状态和休息"][i];
    if (!x) return "";
    return `<tr><td>${label}</td><td>${ratio(x.single,stats.count)}</td><td>${ratio(x.dual,stats.count)}</td>
      <td>${ratio(x.draw_hits,x.draws)}</td><td>${ratio(x.caught,x.surprises)}</td>
      <td>${x.brier ?? "—"}</td><td>${x.stakes ? signedMoney(x.profit) : "—"}</td><td>${x.dual_cost?signedMoney(x.dual_net):"—"}</td></tr>`;
  }).join("");
  return `<div style="overflow-x:auto"><table><thead><tr><th>模型</th><th>单选</th><th>双选</th><th>识别平局</th><th>识别冷门</th><th>Brier ↓</th><th>单选净盈亏</th><th>双选净盈亏</th></tr></thead><tbody>${rows}</tbody></table></div>`;
}
function profileLine(p) {
  const fields = [];
  if (p.samples) fields.push(`近${p.samples}场场均 xG ${p.xg}，进球 ${p.goals}`);
  if(p.on_target!=null)fields.push(`场均射正 ${p.on_target} · 射门转化 ${(p.conversion*100).toFixed(1)}%`);
  if (p.lost != null) fields.push(`未首发或缺阵球员贡献占比 ${Math.round(p.lost*100)}%`);
  if(p.absent?.length)fields.push("未首发或缺阵 "+p.absent.map(x=>safeName(x.name)+" "+x.share+"%").join("、"));
  if(p.promoted?.length)fields.push("近期替补转首发 "+p.promoted.map(safeName).join("、"));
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
      七维单选 / 双选　${picks[0].label} / ${picks.slice(0,2).map(p=>p.label).join("或")}　前两项相差 ${pair.gap} 个百分点<br>
      ${picks.map(p=>p.label+" "+(p.value*100).toFixed(1)+"%").join("　")}<br>
      ${pair.performance?`模型 / 市场 / 实战　${pair.model_pick} / ${pair.market_pick||"—"} / ${pair.performance.pick}<br>${pair.performance.risks.join(" · ")}<br>`:""}
      主队 · ${profileLine(pair.profiles[0])}<br>客队 · ${profileLine(pair.profiles[1])}<br>
      ${pair.notes.join(" · ")}<br>未单独调整 · ${pair.missing.join("、") || "无"}</details>`;
  }).join("");
  const replay = comparisonReplay ? `<details><summary>历史回测 · ${comparisonReplay.count} 场</summary>
    仅有赛果和赛程，按周滚动训练。缺少赛前赔率、首发和机会数据，回测只比较基础实力与状态、休息修正。
    ${comparisonTable(comparisonReplay,false)}</details>` : "";
  panel.innerHTML = `<b>七维模型对照　已结算 ${stats.count} / 300 场</b>
    ${stats.count ? comparisonTable(stats,true) : "<div>开赛前 90 分钟内首次扫描锁定两组预测，完场后计入统计。</div>"}
    ${["old","new"].map((k,i)=>{
       const a=stats[k];if(!a?.dual_cost)return "";
       return `<p>${i?"七维":"原模型"}双选 · 支出 ${money(a.dual_cost)} · 返还 ${money(a.dual_return)} · 净额 ${signedMoney(a.dual_net)}<br>首选 / 实际　${labels.map(x=>x+" "+a.bias[x].n+"/"+a.bias[x].actual).join("　")}</p>`;
    }).join("")}
    ${matches}${replay}
    <details><summary>统计口径</summary>平局和冷门按实际发生场次计算单选识别率。冷门指赛前去水概率低于 25% 的结果。Brier 越低越好。单选每场 ¥10，双选两项各 ¥10，只按命中项返还，用锁定的体彩赔率结算，缺赔率跳过。缺项沿用基础概率。累计 300 场后人工评估。</details>`;
}

for (const id of ["saleScope"]) {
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
  if (selected) scope.value = selected;
  if (!scope.value) scope.value = "latest";
  const byDate = dates.includes(scope.value);
  const pool = records;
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
  renderDiagnostics();
  renderValidation();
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
  document.querySelectorAll(".nav button").forEach(item=>item===btn?item.setAttribute("aria-current","page"):item.removeAttribute("aria-current"));
  window.scrollTo(0,0);
  if (page === "goals" || page === "line") { if(marketKind!==page)marketOnly.checked=false;marketKind=page;renderGoals(); }
  if (page === "sim") {loadSim();fillSimChoices();renderOrders();}
  if (["history","sim"].includes(page)) refreshResults();
  document.getElementById("homePage").style.display = page === "home" ? "" : "none";

  document.getElementById("historyPage").style.display = page === "history" ? "block" : "none";
  document.getElementById("simulationPage").style.display = page === "sim" ? "block" : "none";
  document.getElementById("goalsPage").hidden = page !== "goals" && page !== "line";
}));
let simBalance = 1000, simInvested = 0, simCount = 0, simStrategy = "单场模拟";
let simOrders = [], dailyAutoInvested = 0;
const SIM_KEY = "mp-sim-book";
const SIM_BACKUP_KEY = SIM_KEY+"-backup";
function readSimBook() {
  for (const [name,key] of [["localStorage",SIM_KEY],["sessionStorage",SIM_KEY],["localStorage",SIM_BACKUP_KEY]]) {
    try {
      const saved = JSON.parse(window[name].getItem(key) || "null");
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
  const saved=readSimBook();
  if (saved) {
    applySimBook(saved);
    try {
      if (!localStorage.getItem(SIM_BACKUP_KEY)) localStorage.setItem(SIM_BACKUP_KEY,simSnapshot());
    } catch {}
  }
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
    try { localStorage.setItem(SIM_BACKUP_KEY, after); } catch {}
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
    const row = (storedHistory?.draws||[]).find(r => r.api_fixture_id === leg.directionId);
    return row?.void ? {voided:true} : row;
  }
  const recent = [...(storedHistory?.draws || []), ...(storedHistory?.sale || []), ...(storedHistory?.listed || []),
    ...(storedHistory?.primary || []), ...(storedHistory?.secondary || []), ...(board.history?.recent || [])];
  const exact = recent.find(item => item.kickoff === leg.kickoff && item.home === leg.home &&
    item.away === leg.away && (item.result || item.void));
  if (exact) return exact.void ? {voided:true} : exact;
  return recent.find((item) => item.settled && item.match_no && item.match_no === leg.match_no && item.kickoff === leg.kickoff)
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
      if(leg.line!=null){
        const score=/^(\d+):(\d+)$/.exec(row.score||"");
        if(!score)return "";
        const d=Number(score[1])+leg.line-Number(score[2]);
        return d>0?"主胜":d===0?"平":"客胜";
      }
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
  const rate = settled.length ? `命中 ${won}　未中 ${settled.length - won}　中奖率 ${(won / settled.length * 100).toFixed(1)}%` : "还没有完场记录";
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
  document.getElementById("simBalance").textContent = money(simBalance);
  document.getElementById("saveBook").disabled = !simOrders.length;
  document.getElementById("bookInfo").textContent = location.host+" · "+(simOrders.length?simOrders.length+" 笔本机记录":"当前地址未读取到个人记录");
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
  return Object.fromEntries(results3.map(n=>[n,legOdds(row,[n])[0]]));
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
  if(simStrategy==="自选"){
    const group=selectedGames();
    select.replaceChildren(new Option(validGroup(group)?group.map(r=>r.home).join(" + "):"请先在主页组合推荐中选择 2–8 场","custom"));
    syncSimAmount();return;
  }
  const previous=select.selectedOptions[0]?.text;
  function restore() {
    const option=[...select.options].find(item=>item.text===previous);
    if(option) select.value=option.value;
    syncSimAmount();
  }
  const listed = bettableListed().slice().sort((a, b) => String(a.kickoff || "").localeCompare(String(b.kickoff || "")));
  if (simStrategy === "2串1" || simStrategy === "3串1" || simStrategy === "4串一") {
    const size = simStrategy === "3串1" ? 3 : simStrategy === "4串一" ? 4 : 2;
    const groups = listed.length >= size ? combinations(listed, size) : [];
    select.innerHTML = groups.map((group, index) => {
      const label = group.map((row) => `${kickDate(row)} ${row.home}`).join(" + ");
      return `<option value="${index}">组合${index + 1} ${label}</option>`;
    }).join("");
    restore();
    return;
  }
  select.innerHTML = listed.map((row) => `<option value="${row.match_no || ""}">${kickDate(row)} ${row.league} · ${row.home} VS ${row.away}</option>`).join("");
  restore();
}
function signedMoney(value) {
  return (value > 0 ? "+" : "") + money(value);
}
function selectedTicket() {
  const listed = bettableListed().slice().sort((a, b) => String(a.kickoff || "").localeCompare(String(b.kickoff || "")));
  const value = document.getElementById("simMatch").value;
  const size = Number.parseInt(simStrategy, 10) || 1;
  const rows = simStrategy==="自选"?selectedGames():size === 1 ? listed.filter(row => row.match_no === value).slice(0, 1)
    : value === "" ? [] : combinations(listed, size)[Number(value)];
  if (!rows?.length || (simStrategy==="自选"&&!validGroup(rows))) return null;
  const legs = rows.map(row => ({
    match_no: row.match_no, home: row.home, away: row.away, kickoff: row.kickoff,
    names: [...legChoice(row).names], sp: lockSp(row), line:row.useLine?Number(row.handicap):null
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
  const odds = legs.map(leg => leg.home + (leg.line==null?" ":" 让球 "+leg.line+" ") + leg.names.map(name => name + " " + leg.sp[name].toFixed(2)).join(" / ")).join(" × ");
  target.textContent = "本站采集赔率（非实时） · " + odds;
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
  const label = legs.map((leg) => `${kickDate(leg)} ${leg.home} VS ${leg.away} ${leg.line==null?"":"让球 "+leg.line+" "}${leg.names.map(name => name + "@" + leg.sp[name].toFixed(2)).join("或")}`).join(" + ");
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
  return { ms: date.getTime(), text: String(raw).slice(5,16).replace("T"," ") };
}
function nowBeijingText() {
  const text = new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Shanghai", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false }).format(new Date());
  return text.replace("T", " ").slice(0, 16);
}
function renderRefresh(scriptRaw) {
  const h=board.health;
  const failed=Object.values(board.sources||{}).some(x=>x.ok===false);
  const dt=beijingParts(h?h.last_success:failed?null:scriptRaw);
  document.getElementById("lastRefresh").textContent=dt?.text||"—";
  const status=document.getElementById("sourceStatus");
  const late=dt && Date.now()-dt.ms>3600000;
  document.getElementById("oddsNotice").textContent="胜平负为采集时赔率，可能与体彩当前值不同。";
  const snapshot = beijingParts(scriptRaw);
  const weekday = snapshot && new Intl.DateTimeFormat("zh-CN", {weekday:"short",timeZone:"Asia/Shanghai"}).format(snapshot.ms);
  document.getElementById("clock").textContent = snapshot ? `${scriptRaw.slice(0,16)} ${weekday}（北京时间）` : "—";
  document.getElementById("count").textContent = (board.on_sale_count ?? "—")+" 场";
  let manual;
  try { manual = localStorage.getItem("mp-manual-refresh"); } catch {}
  document.getElementById("manualRefresh").hidden = !beijingParts(manual);
  document.getElementById("manualRefreshTime").textContent = manual || "";
  status.textContent=h?.status||(failed?"异常":scriptRaw?"正常":"—");
  if(late && status.textContent==="正常") status.textContent="更新延迟";
  status.style.color=status.textContent==="正常"?"var(--green)":"var(--gold)";
  document.getElementById("updatedCount").textContent=(h?.count??board.on_sale_count??"—")+" 场";
}
function fetchGithubJson(name) {
  if (["localhost","127.0.0.1"].includes(location.hostname)) return fetchLocalJson(name);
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
    if (!data || (!history && storedHistory)) throw new Error("刷新未完成");
    if (board.beijing_now && board.beijing_now > data.beijing_now) return;
    board = data;
    showQuota(data.quota);
    recoveredParlays = Array.isArray(tickets) ? tickets : [];
    storedHistory = history && (history.listed || history.primary || history.parlays) ? history : null;
    matchSearchRows = history?.search || (Array.isArray(searchRows) ? searchRows : []);
    renderResults();
    renderBoard();
    renderHistory();
    renderMatchSearch();
    renderComparison();
    renderRate();
    renderOrders();
    renderRefresh(data.beijing_now);
  });
}
let lastResultRead = 0;
async function refreshResults() {
  if (Date.now() - lastResultRead < 60000) return;
  lastResultRead = Date.now();
  const [history,latest]=await Promise.all(["history.json","board.json"].map(n=>fetchGithubJson(n).catch(()=>null)));
  if(latest?.updated_at && latest.updated_at>board.updated_at){
    board=latest;
    renderRefresh(board.beijing_now);
    showQuota(board.quota);
  }
  if (!history?.draws) return;
  storedHistory = history;
  matchSearchRows = history.search || matchSearchRows;
  renderResults();
  renderHomeFixtures();
  renderHistory();
  renderMatchSearch();
  renderComparison();
  renderRate();
  updateSimBook(settleSimOrders);
}
setInterval(() => {
  if (!document.hidden) refreshResults();
}, 300000);
document.getElementById("manualRefreshBtn").addEventListener("click", async () => {
  const button = document.getElementById("manualRefreshBtn");
  button.disabled = true;
  button.textContent = "更新中";
  const before = board.beijing_now;
  try {
    await loadBoard();
    lastResultRead = Date.now();
    try { localStorage.setItem("mp-manual-refresh", nowBeijingText()); } catch {}
    renderRefresh(board.beijing_now);
    const message = board.beijing_now === before ? "后台暂无新一轮数据" : "已读取新一轮数据";
    showToast(message + " · " + board.beijing_now);
  } catch {
    showToast("刷新失败，请稍后重试");
  } finally {
    button.disabled = false;
    button.textContent = "手动刷新";
  }
});
const posters = ["football-home-clean", "football-1", "football-2", "football-3"];
const poster = document.querySelector(".home-poster");
const posterDots = document.querySelector(".poster-dots");
let posterIndex = 0;
let posterDay;
const slides = [poster.querySelector(".poster-slide")];
for (const file of posters.slice(1)) {
  const slide = document.createElement("div");
  slide.className = "poster-slide";
  slide.hidden = true;
  slide.innerHTML = `<img draggable="false" decoding="async" alt=""><div class="poster-title">AI足球预测平台<small>用数据模型洞察赛事趋势，让赛前判断更有依据</small></div>`;
  poster.append(slide);
  slides.push(slide);
}
function loadSlide(i){
  const image=slides[i].querySelector("img");
  if(image.hasAttribute("srcset"))return;
  image.sizes="(max-width: 700px) 100vw, 720px";
  image.srcset=`${posters[i]}-800.webp 800w, ${posters[i]}-1440.webp 1440w`;
  image.src=posters[i]+"-800.webp";
}
let preload;
function showPoster(index) {
  const previous = posterIndex;
  posterIndex = (index + posters.length) % posters.length;
  if(!poster.closest("[hidden]"))loadSlide(posterIndex);
  clearTimeout(preload);
  preload=setTimeout(()=>{if(!document.hidden && poster.offsetWidth)loadSlide((posterIndex+1)%posters.length)},4000);
  const direction = index < previous ? -1 : 1;
  slides.forEach((slide, i) => {
    slide.getAnimations().forEach(animation => animation.cancel());
    slide.hidden = i !== posterIndex;
  });
  if (slides[previous].querySelector("img").naturalWidth && previous !== posterIndex && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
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
  document.documentElement.dataset.theme=Math.floor((Date.now()+28800000)/86400000)%2?"blue":"mint";
}
applyDailyTheme();
setInterval(() => {
  applyDailyTheme();
  renderRefresh(board && board.beijing_now);
  if (board && (board.primary || board.board)) {
    renderBoard();
    renderComparison();
  }
}, 60000);
renderOrders();
window.addEventListener("pageshow", () => {
  loadSim();
  renderOrders();
});
loadBoard().catch(() => {
  document.getElementById("saleList").innerHTML = `<div class="analysis">没有读到数据。</div>`;
});
if (location.hash === "#combos") {
  document.querySelector('#todayPage [aria-controls="combosView"]').click();
  if(compactLayout.matches)document.getElementById("compactTabs").scrollIntoView();
}

// Supplementary markets use the same pre-match goal distribution as the main model.
function handicapHint(row){
  const a=row.analysis, p=a?.handicap;
  if(!p?.length || a.line!==Number(row.handicap))return "";
  const prices=legOdds({...row,useLine:true},results3);
  const order=[0,1,2].sort((i,j)=>p[j]-p[i]);
  const [top,second]=order;
  const leader=["让胜","让平","让负"][top];
  if(prices.some(n=>n<=1))return `让球 ${row.handicap} · 赔率待补`;
  const gap=p[top]-p[second];
  const agrees=prices[top]===Math.min(...prices);
  const unclear=gap<10||!agrees||p[top]<45;
  return `让球 ${row.handicap} · ${leader} ${p[top]}%　${unclear?"分歧或优势小 · 观察":"模型与盘口同向"}`;
}
function riskLine(r){
  const pair=r.seven?.tags?r.seven:board.comparison?.recent?.find(x=>x.api_fixture_id===r.api_fixture_id);
  const hint=handicapHint(r);
  const risks=[];
  if(r.analysis?.draw_alert||pair?.tags?.includes("防平")) risks.push("留意平局");
  if(pair?.tags?.includes("报价分歧"))risks.push("报价分歧");
  if(pair?.tags?.includes("冷门风险"))risks.push("冷门风险");
  if(pair?.performance?.risks?.length)risks.push(...pair.performance.risks.slice(0,2));
  if(/缺阵|有伤停/.test(r.injury||"")){
    const injuries=r.injury;
    const defenders=(injuries.match(/后卫|门将/g)||[]).length;
    risks.push(defenders>=2?`后场缺阵 ${defenders} 人`:"有伤停");
  }else if(/未取到|不完整|暂未核实/.test(r.injury||""))risks.push("伤停待核");
  if(!r.lineup_confirmed && r.lineup!=="已确认")risks.push("首发待定");
  if(!risks.length && !hint)return "";
  return `<span class="subline"><span>${hint}</span><span>${risks.join(" · ")}</span></span>`;
}
function analysisDetail(r){
  const a=r.analysis;
  if(!a)return "";
  const f=a.form;
  return `<div class="insight">
    ${r.seven?.tags?`<p><b>七维主模型 · ${r.seven.at?"赛前锁定":"赛前初评"}</b>　${r.seven.tags.join(" · ")}<br>前两项相差 ${r.seven.gap} 个百分点。${r.seven.missing.length?"沿用基础概率的维度有 "+r.seven.missing.join("、"):"七项数据齐全"}</p>`:""}
    ${a.handicap.length?`<p>主队 ${r.handicap}　${a.handicap.map((p,i)=>["让胜","让平","让负"][i]+" "+p+"%").join("　")}<br>主队常规时间进球加让球数，再与客队比较。</p>`:""}
    <p>模型 / 市场 / 近况　<b>${a.votes.map(x=>x||"待补").join(" / ")}</b><br>
    ${f?`近 ${f.sizes.join(" / ")} 场均进失球　主 ${f.home.join(" / ")}　客 ${f.away.join(" / ")}`:"近况样本不足，暂不判断"}</p>
    <p>${a.draw_alert?"留意平局":"平局观察"}　${a.draw==null?"—":a.draw+"%"}　${a.reasons.join("、")}<br>
    ${a.ties.map((x,i)=>i+":"+i+"　"+x+"%").join("　·　")}
    ${a.sample?`<br>历史样本 ${a.sample} 场 · 平局 ${a.freq}%`:""}</p>
    <p>${r.injury||"暂无伤停信息"}　首发${r.lineup||"待确认"}</p>
  </div>`;
}
const deskLink=document.getElementById("deskLink");
if(location.hostname==="127.0.0.1" || location.hostname==="localhost")deskLink.search="?preview=1";
const goalDay=document.getElementById("goalDay"),marketOnly=document.getElementById("marketOnly");
let marketKind="goals";
goalDay.onchange=marketOnly.onchange=renderGoals;
function renderGoals(){
  const line=marketKind==="line", title=line?"让球":"进球数";
  const stats=board.validation?.markets?.[line?"rank_line":"rank_goal"];
  const fixtures=new Map(saleRows().filter(onHome).map(r=>[issueKey(r),r]));
  for(const r of board.goal_fixtures||[])if(onHome(r))fixtures.set(issueKey(r),{...fixtures.get(issueKey(r)),...r});
  const all=Array.from(fixtures.values()).sort((a,b)=>issueKey(a).localeCompare(issueKey(b)));
  const days=[...new Set(all.map(issueDate))],prev=goalDay.value;
  goalDay.replaceChildren(new Option("全部日期",""),...days.map(d=>new Option(d,d)));
  if(days.includes(prev))goalDay.value=prev;
  const root=document.getElementById("goalsList");
  root.classList.toggle("goal-cards", !line);
  const open=new Set([...root.querySelectorAll("[open]")].map(x=>x.dataset.id));
  const group=all.filter(r=>!goalDay.value||issueDate(r)===goalDay.value);
  const ranked=r=>line?r.line_ranked:r.goal_ranked;
  const visible=group.filter(r=>!marketOnly.checked||ranked(r));
  document.getElementById("marketTitle").textContent=title+"推荐";
  document.getElementById("goalCount").innerHTML=`共 ${group.length} 场　<b>上榜 ${group.filter(ranked).length} 场</b>`;
  document.getElementById("marketRate").textContent=title+"上榜命中率　"+(stats?.[1]?`${stats[0]}/${stats[1]} · ${(100*stats[0]/stats[1]).toFixed(1)}%`:"待结算")+"　·　查看规则";
  document.getElementById("marketRules").textContent=(line?"主队进球加让球数后比较。模型首选至少 45%，领先至少 10 个百分点且与最低赔率方向一致才上榜。":"相邻两档进球数合计概率至少 45%，球队模型与体彩赔率估算的首选区间相同才上榜。3 球及以上包含刚好 3 球。")+"仅按本玩法首次上榜方向统计，常规时间含补时。";
  root.innerHTML=visible.map(r=>{
    const id=marketKind+issueKey(r),a=r.estimate||(!r.goal_reason&&r.analysis),tip=r.line_tip;
    const reason=(line?r.line_reason:r.goal_reason)||"资料待补";
    let choices=`<span>${reason}</span>`,detail="",pct="";
    if(line&&tip){
      const names=["让胜","让平","让负"],signed=tip.value>0?"+"+tip.value:tip.value;
      choices=`<b>主 ${signed} · ${names[tip.pick]} ${tip.prob[tip.pick]}%</b><span>领先 ${tip.gap} 个百分点</span>`;
      choices += `<small class="line-notice">${handicapNotice(r)}</small>`;
      detail=`<div class="linePrices">${names.map((n,i)=>`<span>${n}　${tip.prob[i]}%<br>赔率 ${tip.prices[i]??"—"}</span>`).join("")}</div>`;
    } else if (!line) {
      const label = `<span><small>${r.match_no}　${r.league}　${r.kickoff.slice(5)}</small>
        <b>${r.home} <em>vs</em> ${r.away}</b></span>`;
      if (!a?.totals) return `<div class="goal-row sheet">${label}<small>${reason}</small></div>`;
      const low = Number(a.low);
      const goalSide = (name, pct) => `<span class="${pct>50?"favored":""}">${name}
        <strong>${pct>50?"倾向 · ":pct===50?"持平 · ":""}${pct.toFixed(1)}%</strong></span>`;
      const chart = a.totals.map((n,i)=>`<div><small>${n}%</small>
        <i style="height:${n*2}px" class="${i===a.span||i===a.span+1?"best":""}"></i>${i===7?"7+":i}</div>`).join("");
      const source = a.source==="market" ? "体彩赔率估算" : "球队模型";
      const expected = a.expected ? `预期进球　主 ${a.expected[0]} · 客 ${a.expected[1]}` : source;
      return `<details class="sheet ${ranked(r)?"goal-listed":""}" data-id="${id}" ${open.has(id)?"open":""}>
        <summary class="goal-row">${label}
          <span class="goal-range">${a.span}–${a.span+1} 球　${a.span_pct}%
            <small>${source}${ranked(r)?" · ★ 上榜":""}</small></span>
          <span class="goal-pct">${goalSide("3 球以下（0–2 球）",low)}${goalSide("3 球及以上",100-low)}
            <i style="--low:${low}%"></i></span>
        </summary>
        <div class="goal-chart">${chart}</div>
        <p class="goal-note">${expected}　${reason}${r.market_span!=null?"　市场 "+r.market_span+"–"+(r.market_span+1)+" 球":""}</p>
      </details>`;
    }
    return `<details class="compact ${ranked(r)?"ranked":""}" data-id="${id}" ${open.has(id)?"open":""}>
      ${compactSummary({...r,confidence:null},ranked(r),choices)}
      <div class="explanation">${r.kickoff}　${r.league||""}　${reason}${detail}</div></details>`;
  }).join("")||(group.length?"当前没有上榜场次":"暂无待开赛场次");
}

function renderDiagnostics(){
  const scores=new Map((storedHistory?.draws||[]).filter(r=>r.result&&!r.void).map(r=>[r.api_fixture_id,r.result]));
  const all=(storedHistory?.diagnostics||[]).filter(r=>r.analysis?.draw!=null);
  const done=all.filter(r=>scores.has(r.api_fixture_id));
  const drawn=r=>scores.get(r.api_fixture_id)==="平";
  const alert=r=>r.analysis.draw_alert;
  const draws=done.filter(drawn), flags=done.filter(alert), hits=draws.filter(alert).length;
  const pct=(n,d)=>d?`${n}/${d}（${(100*n/d).toFixed(1)}%）`:"—";
  const comparable=done.filter(r=>r.analysis.votes.every(Boolean));
  const consistent=r=>new Set(r.analysis.votes).size===1;
  function rate(rows){return pct(rows.filter(r=>r.single_pick[0]===scores.get(r.api_fixture_id)).length,rows.length)}
  const groups=[comparable.filter(consistent),comparable.filter(r=>!consistent(r))];
  document.getElementById("diagnostics").innerHTML=`<p>锁定首份赛前预测 ${all.length} 场，已结算 ${done.length} 场。近况与七维实战判断分开统计。</p>
    <p>实际平局 ${pct(draws.length,done.length)}　提示命中 ${pct(hits,flags.length)}　平局识别 ${pct(hits,draws.length)}</p>
    <p>双选漏平 ${draws.filter(r=>!r.pick.includes("平")).length} 场　误报 ${flags.length-hits} 场</p>
    <p>基础、市场、近况一致时单选命中 ${rate(groups[0])}　有分歧时 ${rate(groups[1])}</p>`;
}
let swipeStart;
document.addEventListener("touchstart",e=>{
  const skip=e.target.closest("button,input,select,textarea,.home-poster,.nav,.switcher,#custom,.rate-tabs,table,[contenteditable]");
  swipeStart=!skip && e.touches.length===1?e.touches[0]:null;
},{passive:true});
document.addEventListener("touchend",e=>{
  if(!swipeStart)return;
  const dx=e.changedTouches[0].clientX-swipeStart.clientX,dy=e.changedTouches[0].clientY-swipeStart.clientY;
  swipeStart=null;
  if(Math.abs(dx)<70||Math.abs(dx)<2*Math.abs(dy))return;
  const buttons=[...document.querySelectorAll(".nav button")];
  buttons[buttons.findIndex(b=>b.classList.contains("active"))-Math.sign(dx)]?.click();
},{passive:true});

function showQuota(q){
    document.getElementById("quota").textContent=q?`本轮足球 API ${q.spent+q.results} 次 · 今日脚本已记录 ${q.today??"—"}/7500 · 开球超 3 小时待同步 ${q.overdue??"—"} 场 · 余量 ${q.remaining??"未返回"}${q.limited?" · 已限制采集":""}`:"";
}
function safeName(value){
  const el=document.createElement("span");
  el.textContent=String(value);
  return el.innerHTML;
}
function postMatch(game,picks){
  const p=(storedHistory?.comparison||[]).find(x=>x.api_fixture_id && x.api_fixture_id===game.api_fixture_id && x.kickoff===game.kickoff);
  if(!p)return "<br>未保留完整赛前快照，无法核实失误原因。";
  const i=["主胜","平","客胜"].indexOf(game.result);
  if(i<0)return "";
  const facts=[`赛前对照 · 七维给实际方向 ${(100*p.new[i]).toFixed(1)}%，原模型给 ${(100*p.old[i]).toFixed(1)}%`];
  if(i===1)facts.push(p.tags.includes("防平")||p.analysis?.draw_alert?"赛前已提示防平，所选方向未覆盖":"平局漏报");
  else if(p.tags.includes("冷门风险"))facts.push("赛前已有冷门预警");
  if(p.gap<12)facts.push("前两项仅差 "+p.gap+" 个百分点");
  if(p.missing.length)facts.push("缺少独立数据 · "+p.missing.join("、"));
  facts.push(...(p.performance?.risks||[]));
  return "<br>"+facts.map(safeName).join("。");
}
function renderValidation(){
  const v=board?.validation;
  const roi=document.getElementById("returns"),markets=document.getElementById("marketRates");
  if(!v){roi.textContent=markets.textContent="等待首轮赛前记录";return}
  const rate=a=>a?.[1]?`${a[0]}/${a[1]} · ${(100*a[0]/a[1]).toFixed(1)}%`:"待结算";
  const list=(obj,labels)=>Object.entries(labels).map(([k,label])=>`<div class="reading"><span>${label}</span><b>${rate(obj?.[k])}</b></div>`).join("");
  markets.innerHTML=list(v.markets,{range:"进球区间",rank_goal:"上榜 · 进球数",model:"其中 · 球队模型",market:"其中 · 赔率估算",size:"大小 2.5 球",handicap:"让球首选",rank_line:"上榜 · 让球",firm:"其中 · 非观察场次"})+"<p>首次赛前记录，按常规时间结算。大小概率相等时不计。</p>";
  const strategies = [["single","单场单选"],["dual","单场双向"],["pair","2 串 1"]];
  function replayRows(group) {
    return strategies.map(([kind,label]) => {
      const item = group?.[kind];
      if (!item || item.cost !== item.count * 100) return `<p>${label} · 等待更新</p>`;
      const pending = item.pending ? ` · 待结算 ${item.pending}` : "";
      const stats = item.count
        ? `投入 ${money(item.cost)} · 返奖 ${money(item.cost + item.net)} · 净盈亏 ${signedMoney(item.net)}`
        : "暂无已结算记录";
      const rate = item.count ? (item.roi > 0 ? "+" : "") + item.roi.toFixed(2) + "%" : "—";
      return `<div class="replay-row"><span>${label} · ${item.count} ${kind==="pair"?"组":"场"}${pending}</span>
        <b>收益率 ${rate}</b><small>${stats}</small></div>`;
    }).join("");
  }
  roi.innerHTML = `<h3>七维模型 · 上线后</h3>${replayRows(v.live)}
    <details><summary>全部赛前样本 · 含上线后</summary>
      <h3>七维模型</h3>${replayRows(v.new)}
      <h3>原模型</h3>${replayRows(v.old)}
    </details>`;
  document.getElementById("diagnostics").insertAdjacentHTML("beforeend",list(v.review,{home:"七维首选主胜",actual_home:"实际主胜",low:"首选低于 1.50 · 命中",other:"首选 1.50 及以上 · 命中"})+
    "<p>以下仅统计新版临场锁定样本。冷门按实际结果去水概率低于 25% 计算。</p>"+list(v.review,{warn_draw:"防平提示命中",recall:"实际平局识别",cold:"冷门提示命中",cold_recall:"实际冷门识别",third:"实战独立判断命中",consensus:"三方一致 · 七维命中",split:"三方分歧 · 七维命中",thin:"资料不足 · 命中",rich:"资料较全 · 命中"}));
}
