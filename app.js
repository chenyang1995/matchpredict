const money = (n) => "¥" + Number(n).toFixed(2);

function kickTime(row) {
  const text = row.kickoff || "";
  const hit = text.match(/(\d{1,2}:\d{2})/);
  return hit ? hit[1] : text;
}
function jingcaiSaleStop(row) {
  const text = String(row?.match_no || "");
  const weekend = /周六|周日/.test(text);
  let day = String(row?.issue_date || "").slice(0, 10);
  if (!/^\d{4}-\d{2}-\d{2}$/.test(day)) {
    day = String(row?.kickoff || "").slice(0, 10);
    const names = ["周日", "周一", "周二", "周三", "周四", "周五", "周六"];
    const want = names.findIndex((name) => text.includes(name));
    if (want >= 0 && /^\d{4}-\d{2}-\d{2}$/.test(day)) {
      const [year, month, date] = day.split("-").map(Number);
      const utc = new Date(Date.UTC(year, month - 1, date));
      if (utc.getUTCDay() !== want) {
        utc.setUTCDate(utc.getUTCDate() - 1);
        day = utc.toISOString().slice(0, 10);
      }
    }
  }
  const clock = weekend ? "23:00" : "22:00";
  return day ? day + " " + clock : clock;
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
  return onHome(row) && !kickoffStarted(row) && (row.combo_allowed===true||Object.values(row.lottery_pools||{}).some(p=>p.combo===true));
}
function whyDrop(row) {
  const books = ((row.book_odds || {}).books || []).map((book) => `${book.name} ${book.home} / ${book.draw} / ${book.away}`).join("<br>");
  const text = row.context || "";
  const extra = row.archived ? "" : analysisDetail(row);
  if (!text && !books && !extra) return "";
  return `<details class="why"><summary>更多数据</summary><div>${books}${books && text ? "<br>" : ""}${text}${extra}</div></details>`;
}
function zones(row) {
  const single = row.single_pick?.[0] || row.pick?.[0] || "主胜";
  const cover = (row.pick || []).find((name) => name !== single) || "平";
  return { single, cover };
}
function openAnalysis(view="mixed") {
  const pane=document.getElementById("analysisPanel");
  pane.open=true;
  document.querySelector('[data-unified-view="'+view+'"]').click();
  pane.scrollIntoView({block:"start",behavior:"smooth"});
}
let board = { board: [], primary: [], secondary: [], history: {}, ledger: {} };
let storedHistory = null;
let matchSearchRows = [];
function renderBoard() {
  window.ComboAudit?.jc(board);
  renderHomeFixtures();
}
// Match numbers repeat each week. Only remove confirmed results for the same issue.
function issueKey(row) {
  return issueDate(row) + "/" + row.match_no;
}
let closedMatches = new Set();
function savedPrematchOffer(row){
  if(freshResearchOffer(row))return true;
  if(!isResearchEpoch(row)||row.sale_verified!==true||!row.official_match_id||row.forecast_version!==150||!row.forecast_revision)return false;
  const prices=row.odds?[row.odds.home,row.odds.draw,row.odds.away]:row.lottery_pools?.had?.prices;
  return Array.isArray(prices)&&prices.length===3&&prices.every(p=>typeof p==="number"&&Number.isFinite(p)&&p>1);
}
function onHome(row) {
  return isResearchEpoch(board) && savedPrematchOffer(row) && !row.started && !kickoffStarted(row) && !row.result && !row.void && !closedMatches.has(issueKey(row));
}
function savedReviewPoster(day,history){
  const poster=history?.daily_posters?.[day];
  return Boolean(withinReviewDays(day,5) && poster?.day===day && typeof poster.source==="string" && poster.source.includes("<svg"));
}
function homeRanking(){
  return [...fullListing(),...(board.board||[]).filter(r=>r.line_fallback?.ranked)].filter(onHome)
    .sort((a,b)=>(b.line_fallback?.score??b.confidence)-(a.line_fallback?.score??a.confidence));
}
function renderHomeFixtures() {
  renderSaleList();
  renderCombos();
  renderGoals();
}

function saleRows() {
  const rows = [];
  if(!isResearchEpoch(board))return rows;
  const seen = new Set();
  for (const row of [...(board.primary || []), ...(board.secondary || []), ...(board.board || [])]) {
    const key = row.api_fixture_id?String(row.api_fixture_id):issueKey(row);
    if (seen.has(key) || !onHome(row)) continue;
    seen.add(key);
    rows.push(row);
  }
  return rows.sort((a, b) => String(a.kickoff || "").localeCompare(String(b.kickoff || "")) || String(a.match_no || "").localeCompare(String(b.match_no || "")));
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
  const text = !odds.home ? "普通胜平负暂无报价" : `体彩 ${odds.home ?? "—"} / ${odds.draw ?? "—"} / ${odds.away ?? "—"}`;
  return `<div class="odds-line">${text}${oddsMove(row)}</div>`;
}
function listingReason(r,on,pick) {
  if(!on) return r.why_out || (r.qualified ? "本轮未进入推荐名单" : "暂无明确的未上榜原因");
  const model = (r.seven?.tags?r.points:r.model_points)?.[pick], market = (r.external_market_points || (r.market_direction_source ? null : r.market_points))?.[pick];
  if(model == null || market == null) return r.reason?.split("。")[0] || "缺少赛前概率记录";
  const stable = !r.market_direction_source && r.move?.endsWith("正常") ? "，赔率变动正常" : "";
  return `${r.seven?.tags?"七维":"模型"}与${r.market_direction_source?"外部市场":"当时记录的市场"}均看${pick}（${model}% / ${market}%）${stable}`;
}
// The homepage is a pre-match recommendation view, even for archived issue days.
function homeRowOdds(row) {
  const odds=row.odds||{};
  const fields=[["主","home"],["平","draw"],["客","away"],["让胜","handicap_home"],["让平","handicap_draw"],["让负","handicap_away"]];
  const valid=key=>Number.isFinite(Number(odds[key]))&&Number(odds[key])>1;
  const render=arr=>arr.map(([label,key])=>`<span>${label} <b>${valid(key)?Number(odds[key]).toFixed(2):"—"}</b></span>`).join("");
  const ordinary=fields.slice(0,3),line=fields.slice(3);
  const main=ordinary.some(([,k])=>valid(k))?render(ordinary):"胜平负赔率待补";
  const handicap=line.some(([,k])=>valid(k))?`<span class="home-odds-split">/</span><span class="home-odds-part home-odds-line">${render(line)}</span>`:"";
  return `<span class="home-row-odds"><span class="home-odds-part home-odds-main">${main}</span>${handicap}</span>`;
}
function homeLiveDirections(row,pick) {
  const bits=[];
  const dual=Array.isArray(row.pick)?row.pick.filter(Boolean):[];
  if(!row.line_fallback && pick) bits.push('<b class="rec-mark">单选 '+safeName(pick)+'</b>');
  if(!row.line_fallback && dual.length===2) bits.push('<span class="dual rec-mark">双选 '+safeName(dual.join(" / "))+'</span>');
  const related=(board.goal_fixtures||[]).find(m=>issueKey(m)===issueKey(row));
  const line=row.line_fallback || related?.line_tip || row.line_tip;
  const labels=["让胜","让平","让负"];
  const value=Number(line?.value);
  const direction=labels[line?.pick];
  if(line && direction && Number.isFinite(value) && value===Number(row.handicap)){
    const signed=value>0?"+"+value:String(value);
    const ranked=Boolean(related?.line_ranked||row.line_fallback?.ranked);
    bits.push('<span class="home-line-direction rec-mark">让球 '+safeName(signed)+' '+direction+'</span>');
  }
  return bits.join("")||"暂无赛前推荐";
}
function fixtureLine(r,on,rankVisible=true) {
  const fallback = r.line_fallback;
  if(fallback) r={...r,confidence:fallback.score??r.confidence,single_rate:fallback.rate};
  const pick = fallback ? mixedLabels.hhad[fallback.pick] : r.single_pick?.[0] || r.pick?.[0];
  const odds = r.odds || {};

  const other = ["主胜","平","客胜"].find(name=>!(r.pick||[]).includes(name));
  const stats = on && pick ? `<span class="core-stats">基础 ${r.model_points?.[pick]??"—"}%　外部市场 ${r.external_market_points?.[pick]??"—"}%　${other||""} ${r.points?.[other]??"—"}%</span>` : "";

  const handicap = odds.handicap_home ? `让球（${r.handicap||""}） ${odds.handicap_home} / ${odds.handicap_draw} / ${odds.handicap_away}` : "";

  const choices = r.archived ? briefReview(r,[0,1,2],true) : homeLiveDirections(r,pick);
  const originalDetail=r.archived ? "" : r.line_fallback
    ? `让球 ${fallback.value} · ${safeName(pick||"待定")} ${fallback.rate??"—"}% · 保本 ${fallback.threshold??"—"}%`
    : `单选 ${safeName(pick||"待定")} ${r.single_rate!=null?r.single_rate+"%":"—"}　双选 ${safeName((r.pick||[]).join(" / ")||"待定")} ${r.dual_rate!=null?r.dual_rate+"%":"—"}`;

  const reason = fallback?.reason || listingReason(r,on,pick);
  const info = r.reason || [r.context,r.injury,r.weather,r.lineup].filter(Boolean).join("。") || "暂无详细资料";
  const probs = fallback ? "" :
    r.pick?.length ? ["主胜","平","客胜"].map(name=>`${name} ${r.points?.[name]??"—"}%`).join("　") : "";
  const drawBadge = !r.archived && onHome(r) ? drawWarning(r) : "";
  const singleBadge = !r.archived && r.single === true
    ? '<small class="lottery-single" title="体彩胜平负支持单场投注">体彩单关</small>'
    : "";
  return `<details data-match="${issueKey(r)}" class="fixture compact ${on?"ranked":""}">
    ${compactSummary(r,on,choices,"",homeRowOdds(r))}
    <div class="explanation">
      <p>开赛 ${r.kickoff}　停售 ${jingcaiSaleStop(r)}　${rankVisible?(on?"上榜":"未上榜"):"历史场次"}${r.confidence!=null?"　综合 "+r.confidence+" 分":""}</p>
      ${rankVisible?`<p><b>${on?"上榜原因":"未上榜原因"}</b>　${r.archived?fallback?.reason||r.why_out||r.reason||"当时未保存理由":reason}</p>`:""}
      ${r.archived?"":`<p>${originalDetail}</p>${oddsLine(r)}${handicap?`<p>${handicap}</p>`:""}${riskLine(r)}${drawBadge}${singleBadge}${on?listedGoalDetail(r):""}${whyDrop(r)}`}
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
  if (!market.lottery_pools?.hhad?.single) return skip("单关未开放");
  if (probability * price <= 100) return skip("模型概率未超过保本概率");
  return `让球仅供模拟 · ${["让胜","让平","让负"][index]} ${probability}% · 保本概率 ${(100 / price).toFixed(1)}%`;
}
function rankBadge(value=null, label="上榜", note="综合分") {
  const valid=value!=null && value!=="" && Number.isFinite(Number(value));
  const score=valid ? Number(value) : null;
  const shown=valid ? (Number.isInteger(score)?String(score):score.toFixed(1)) : "";
  const unit=valid && (label==="参考" || /概率$/.test(note)) ? "%" : "";
  return '<span class="rank-card'+(valid?' rank-card-scored':' rank-card-plain')+'" aria-label="'+(valid?label+'，'+note+' '+shown+unit:label)+'">'+
    '<span class="rank-card-kicker">'+label+'</span>'+
    (valid?'<b class="rank-card-score">'+shown+unit+'</b>':'')+
    '<span class="rank-card-bar" aria-hidden="true"></span>'+
    (valid?'<small class="rank-card-note">'+note+'</small>':'')+
    '</span>';
}
function compactSummary(r,on,choices,state="",prices="",badge=""){
  return `<summary><span class="clockcode">${safeName(r.match_no)}<b>${kickTime(r)}</b></span>
    <span class="matchbody"><strong>${safeName(r.home)} <em>VS</em> ${safeName(r.away)}</strong><span class="compactpick">${choices}${prices}</span></span>
    <span class="resultmark">${on?(state?'<span class="rank-result">'+safeName(state)+'</span>':'')+(badge||rankBadge(r.confidence,"上榜",r.rank_note||"综合分")):(state||(r.confidence!=null?r.confidence+"分":""))+'<i>›</i>'}</span></summary>`;
}
const searchToggle=document.getElementById("searchToggle");
searchToggle.onclick=()=>{
  const show=document.getElementById("refreshBar").classList.toggle("opened");
  searchToggle.setAttribute("aria-expanded",String(show));
  if(show)matchSearch.focus();
};
document.querySelector(".logo").onclick=()=>document.querySelector('[data-page="home"]').click();
const saleDay=document.getElementById("saleDay"), onlyListed=document.getElementById("onlyListed");
let activeDay="", calendarStart="", currentIssue="", manualFixtureDate=false;
saleDay.onchange=()=>{manualFixtureDate=true;activeDay=saleDay.value;calendarStart="";renderSaleList();renderCombos();renderGoals()};
onlyListed.onchange=renderSaleList;
const dayStrip=document.getElementById("issueDays"),scoreDays=document.getElementById("scoreDays");
function selectFixtureDate(day){
  if(!day)return;
  manualFixtureDate=true;activeDay=day;
  calendarStart="";
  onlyListed.checked=false;
  renderSaleList();
  renderCombos();
  renderGoals();
}
dayStrip.onclick=scoreDays.onclick=e=>{
  const btn=e.target.closest("button[data-issue]");
  if(btn&&!btn.disabled)selectFixtureDate(btn.dataset.issue);
};
dayStrip.onchange=scoreDays.onchange=e=>{
  if(e.target.matches(".date-picker-select"))selectFixtureDate(e.target.value);
};
function archivedFixtures(){
  const h=storedHistory;
  if(!isResearchEpoch(h))return new Map();
  const index=new Map();
  for(const r of [...h.sale,...h.listed,...h.market_locks,...h.score_locks,...h.draws]){
    if(!r.match_no||!r.kickoff||(!kickoffStarted(r)&&!r.result&&!r.void))continue;
    const key=issueKey(r),old=index.get(key)||{};
    index.set(key,{...old,...r,archived:true});
  }
  for(const r of index.values()){
    const listed=savedRow("listed",r),sale=savedRow("sale",r);
    r.listed=Boolean(listed);
    r.single_pick=listed?.pick || (sale?.single?[sale.single]:[]);
    r.pick=listed?.dual || sale?.dual || [];
    r.single_rate=listed?.single_rate; r.confidence=listed?.confidence;
    r.line_fallback=undefined;
  }
  return index;
}
function drawWarning(row) {
  const probability = Number(row.analysis?.draw ?? row.points?.["平"]);
  const alert=row.seven?.tags?.includes("防平") || row.analysis?.draw_alert || row.pick?.includes("平") || probability>=25;
  if(!alert)return "";
  const label=probability>0 && probability<=100 ? probability+"%" : "概率待补";
  const reasons = (row.analysis?.reasons || []).filter(reason => reason !== "七维模型提示防平").slice(0,2);
  if (row.pick?.length === 2 && !row.pick.includes("平")) reasons.push("双选未覆盖平局");
  const route=row.draw_switch;
  reasons.push(route ? "模拟转"+(route.market==="ttg"?"进球数":"比分")+" "+route.labels.join(" / ") : "换玩法模拟待有效赔率或预测");
  return `<span class="draw-badge"><b>⚠ 可能平 ${label}</b>${reasons.length?`<small>${reasons.join(" · ")}</small>`:""}</span>`;
}
let selectedArchive=[];
let publicSchedule=null;
function validCalendarDay(day){
  if(typeof day!=="string"||!/^\d{4}-\d{2}-\d{2}$/.test(day))return false;
  const t=Date.parse(day+"T00:00:00Z");
  return Number.isFinite(t)&&new Date(t).toISOString().slice(0,10)===day;
}
// Audited public fixture facts are separate from any market/forecast snapshot.
// No odds, sale verification, model data or recommendation can enter this path.
function setPublicSchedule(data,now=Date.now()){
  if(!isResearchEpoch(data)||data.schema!=="public-schedule-v1"||!Array.isArray(data.rows))return false;
  const observed=epochTime(data.checked_at),prior=epochTime(publicSchedule?.checked_at);
  if(!Number.isFinite(observed)||observed<epochTime(RESEARCH_EPOCH_AT)||observed>now||(Number.isFinite(prior)&&observed<prior))return false;
  const clean=[],keys=new Set();
  for(const r of data.rows){
    if(!r||!/^周[一二三四五六日][0-9]{3}$/.test(r.match_no||"")||
       !/^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$/.test(r.kickoff||"")||
       !/^\d{4}-\d{2}-\d{2}$/.test(r.issue_date||"")||
       ![r.home,r.away,r.league].every(v=>typeof v==="string"&&v.trim()&&v.length<=60)||
       !Number.isFinite(epochTime(r.kickoff))||!validCalendarDay(r.issue_date)||!validCalendarDay(r.kickoff.slice(0,10))||!/^([01]\d|2[0-3]):[0-5]\d$/.test(r.kickoff.slice(11))||r.issue_date!==issueDate(r)||
       !Array.isArray(r.sources)||r.sources.length<2)return false;
    const sources=r.sources.filter(x=>typeof x==="string"&& !/["<>\s]/.test(x) && /^https:\/\/(?:m\.dongqiudi\.com|cp\.zgzcw\.com|app-live-m\.500\.com|www\.qinghemc\.com|www\.jingcai\.com|www\.sporttery\.cn)\//.test(x));
    const hosts=new Set(sources.map(x=>new URL(x).hostname));
    if(hosts.size<2)return false;
    const key=issueKey(r);if(keys.has(key))return false;keys.add(key);
    clean.push({match_no:r.match_no,kickoff:r.kickoff,issue_date:r.issue_date,home:r.home,away:r.away,league:r.league,
      sources,schedule_status:"crosschecked_public_schedule",schedule_observed_at:data.checked_at});
  }
  // An incomplete later source must never delete already observed fixture facts.
  const merged=new Map((publicSchedule?.rows||[]).map(r=>[issueKey(r),r]));
  for(const r of clean)merged.set(issueKey(r),r);
  publicSchedule={checked_at:data.checked_at,rows:[...merged.values()]};
  return true;
}
// Factual sale display is deliberately independent of model eligibility/onHome().
function verifiedSaleFacts(now=Date.now(),source=board){
  if(!isResearchEpoch(source)||source.sources?.lottery?.ok!==true)return [];
  const today=HomeVisual.beijingDay(now),result=new Map();
  const goalByKey=new Map((source.goal_fixtures||[]).map(r=>[issueKey(r),r]));
  const validPrice=v=>typeof v==="number"&&Number.isFinite(v)&&v>1?v:null;
  for(const row of [...(source.board||[]),...(source.goal_fixtures||[])]){
    const quote=epochTime(row.quote_at),offered=epochTime(row.sale_source_at),kick=epochTime(row.kickoff),cut=epochTime(row.cutoff),day=issueDate(row);
    if(!isResearchEpoch(row)||row.sale_verified!==true||!row.official_match_id||!row.match_no||!row.home||!row.away||
       ![quote,offered,kick,cut].every(Number.isFinite)||quote<epochTime(RESEARCH_EPOCH_AT)||offered<epochTime(RESEARCH_EPOCH_AT)||quote>now||offered>now||kick<=now||cut<=now||
       !HomeVisual.withinScheduleHorizon(day,today)||row.started||row.result||row.void||
       (typeof closedMatches!=="undefined"&&closedMatches.has(issueKey(row))))continue;
    const k=issueKey(row),previous=result.get(k),poolRow=goalByKey.get(k);
    if(previous&&String(previous.official_match_id)!==String(row.official_match_id))continue;
    const pools=poolRow?.sale_verified===true&&String(poolRow.official_match_id)===String(row.official_match_id)&&isResearchEpoch(poolRow)?poolRow.lottery_pools:row.lottery_pools;
    const odds=row.odds||previous?.odds||{};
    const had=pools?.had?.prices||[],hhad=pools?.hhad?.prices||[];
    const displayOdds={home:validPrice(had[0])??validPrice(odds.home),draw:validPrice(had[1])??validPrice(odds.draw),away:validPrice(had[2])??validPrice(odds.away),
      handicap_home:validPrice(hhad[0])??validPrice(odds.handicap_home),handicap_draw:validPrice(hhad[1])??validPrice(odds.handicap_draw),handicap_away:validPrice(hhad[2])??validPrice(odds.handicap_away)};
    if(!Object.values(displayOdds).some(Boolean)&&!Object.values(pools||{}).some(p=>p?.prices?.some(v=>validPrice(v))))continue;
    // Never let this display row create a forecast, eligibility, or lock.
    const merged=previous||row;
    result.set(k,{...merged,issue_date:day,odds:displayOdds,lottery_pools:pools||{},handicap:row.handicap??hhad.line??pools?.hhad?.line??previous?.handicap,
      saleFactOnly:true,confidence:null,forecast_at:null,forecast_version:null,forecast_revision:null,qualified:false,line_ranked:false,goal_ranked:false,pick:[],single_pick:[]});
  }
  return [...result.values()];
}
function saleFactLine(row){
  const label="已开售 · 模型待更新";
  return '<details class="fixture compact sale-fact-only" data-match="'+safeName(issueKey(row))+'">'+compactSummary(row,false,'<span>'+label+'</span>',"待更新",homeRowOdds(row))+
    '<div class="explanation"><p>开售名单采集 '+safeName(String(row.sale_source_at).replace("T"," ").slice(0,19))+'（北京时间）</p><p>开球 '+safeName(row.kickoff)+' · 停售 '+safeName(row.cutoff)+'</p><p>已读取体彩报价，独立赛前模型尚未完成，未上榜。</p></div></details>';
}
function verifiedPoolFactDetail(row,market){
  const pool=row.lottery_pools?.[market];
  if(!Array.isArray(pool?.prices))return "<p>该玩法尚无已核实报价。</p>";
  const labels=market==="hhad"?["让胜","让平","让负"]:market==="ttg"?["0球","1球","2球","3球","4球","5球","6球","7+球"]:pool.labels||[];
  const prices=pool.prices.map((v,i)=>typeof v==="number"&&Number.isFinite(v)&&v>1&&labels[i]?safeName(labels[i])+" "+v.toFixed(2):"").filter(Boolean);
  return prices.length?'<p>体彩报价快照 · '+safeName(String(pool.at||row.quote_at).replace("T"," ").slice(0,19))+'（北京时间）</p><p>'+prices.join(" / ")+'</p>':"<p>该玩法尚无已核实报价。</p>";
}
function currentPublishedSchedule(now=Date.now()){
  const today=HomeVisual.beijingDay(now);
  const official=(isResearchEpoch(board)&&Array.isArray(board.published_schedule)?board.published_schedule:[]).filter(r=>{
    const at=epochTime(r.schedule_observed_at),kick=epochTime(r.kickoff);
    return isResearchEpoch(r)&&r.schedule_status==="published"&&r.official_match_id&&r.match_no&&r.home&&r.away&&
      /^https:\/\/webapi\.sporttery\.cn\/gateway\/jc\/football\/getMatchCalculatorV1\.qry\?poolCode=had&channel=c$/.test(r.source||"")&&
      Number.isFinite(at)&&at>=epochTime(RESEARCH_EPOCH_AT)&&at<=now&&kick>now&&r.issue_date===issueDate(r)&&HomeVisual.withinScheduleHorizon(r.issue_date,today);
  });
  // Display-only snapshot generated by quote_snapshot_display.py.
  const preparedAt=marketReference?.prepared_at;
  const fallback=preparedAt&&now>=epochTime(preparedAt)?marketReference.rows.map(({reference,...row})=>({...row,
    schedule_status:"manual_public_schedule",prepared_at:preparedAt,api_coverage_checked_at:now>=epochTime(marketReference.api_coverage_checked_at)?marketReference.api_coverage_checked_at:null})):[];

  const same=(a,b)=>issueKey(a)===issueKey(b)||(a.kickoff===b.kickoff&&a.home===b.home&&a.away===b.away);
  // Official identity takes precedence, then existing quoted snapshots, then
  // unpriced public schedule facts. Preserve date/number identity across midnight.
  const visible=r=>epochTime(r.kickoff)>now&&(HomeVisual.withinScheduleHorizon(r.issue_date,today)||r.issue_date===HomeVisual.beijingDay(now-86400000))&&r.issue_date===issueDate(r);
  const result=[...official,...fallback.filter(r=>visible(r)&&!official.some(v=>same(v,r)))];
  for(const r of publicSchedule?.rows||[]){
    if(visible(r)&&epochTime(r.schedule_observed_at)<=now&&!result.some(v=>same(v,r)))result.push(r);
  }
  return result.sort((a,b)=>a.issue_date.localeCompare(b.issue_date)||a.match_no.localeCompare(b.match_no,"zh-CN",{numeric:true}));
}
let marketReference=null;
let manualQuoteReference26={};
function setMarketReference(data){
  if(!data||data.schema!=="market-reference-v1"||!Array.isArray(data.rows)||data.rows.length!==6||data.issue_date!=="2026-12-26")return false;
  if(data.rows.some(r=>r.issue_date!==data.issue_date||!r.reference||!r.kickoff||!r.match_no))return false;
  // Sources publish independently; keep the prior verified reference if a read regresses.
  for(const k of ["official_quote_at","api_quote_at","api_coverage_checked_at"]){
    const next=epochTime(data[k]),previous=epochTime(marketReference?.[k]);
    if(!Number.isFinite(next)||(Number.isFinite(previous)&&next<previous))return false;
  }
  marketReference=data;
  manualQuoteReference26=Object.fromEntries(data.rows.map(r=>[r.match_no,r.reference]));
  return true;
}
// Historical quote references are never revived beyond the published issue cutoff.
function expiredMarketReference(row,now=Date.now()){
  if(row.schedule_status!=="manual_public_schedule")return null;
  const k=issueKey(row),kick=epochTime(row.kickoff);
  const known=[...(board.board||[]),...(board.goal_fixtures||[])].filter(r=>isResearchEpoch(r)&&r.sale_verified===true&&r.official_match_id&&issueKey(r)===k&&epochTime(r.kickoff)===kick&&Number.isFinite(epochTime(r.cutoff))&&Number.isFinite(epochTime(r.sale_source_at))&&epochTime(r.sale_source_at)<=now).sort((a,b)=>epochTime(b.sale_source_at)-epochTime(a.sale_source_at))[0];
  if(known&&epochTime(known.cutoff)<=now)return {label:"已过停售时间",cutoff:known.cutoff};
  // A historical UI reference is not a current offer. Once the issue day
  // reaches its usual closing window, withhold its highlight even if the
  // latest snapshot no longer carries this fixture. Do not assert sale status.
  const close=epochTime(jingcaiSaleStop(row));
  if(!known&&Number.isFinite(kick)&&now>=Math.min(kick-20*60000,Number.isFinite(close)?close-20*60000:Infinity))return {label:"历史参考已过时",cutoff:null};
  return null;
}
function marketSnapshotRank(row){
  if(expiredMarketReference(row))return null;
  if(row.issue_date!=="2026-12-26"||row.schedule_status!=="manual_public_schedule"||!row.api_coverage_checked_at)return null;
  return manualQuoteReference26[row.match_no]?.rank||null;
}
function marketRankBadge(rank){
  return rankBadge(rank.probability,"参考","市场概率");
}
function publishedScheduleLine(row){
  const expired=expiredMarketReference(row);
  if(expired)return '<details class="fixture compact schedule-preview" data-match="'+safeName(issueKey(row))+'">'+compactSummary(row,false,'<span>'+safeName(expired.label)+'</span>',"历史参考","")+'<div class="explanation"><p>开赛 '+safeName(row.kickoff)+(expired.cutoff?' · 停售 '+safeName(expired.cutoff):'')+'</p><p>旧报价不作当前资料展示。</p></div></details>';
  const manual=row.schedule_status==="manual_public_schedule";
  const publicFact=row.schedule_status==="crosschecked_public_schedule";
  const label=manual?(row.api_coverage_checked_at?"历史官网快照 · API对照":"赛程已核对"):(publicFact?"开售待核验":"未开售");
  const ref=manual?manualQuoteReference26[row.match_no]:null;
  const rank=marketSnapshotRank(row);
  const table=ref?homeRowOdds({odds:{home:ref.sp[0],draw:ref.sp[1],away:ref.sp[2],handicap_home:ref.handicap_sp[0],handicap_draw:ref.handicap_sp[1],handicap_away:ref.handicap_sp[2]}}):"";
  const choices=ref?(rank?'<b>单向 '+rank.direction+'</b><span class="dual">双向 '+rank.dual.join(' / ')+'</span>':'<span>未上榜</span>')+'<span class="home-line-direction">让球 '+(ref.handicap>0?'+':'')+ref.handicap+' —</span><small>历史报价 '+safeName(String(marketReference?.official_quote_at||"").slice(5,10))+'</small>':'<span>'+label+'</span>';
  const badge=rank?marketRankBadge(rank):"";
  const detail='<p>开赛 '+safeName(row.kickoff)+'　当日停售 '+safeName(jingcaiSaleStop(row))+'　'+safeName(row.league||"")+'</p>'+(ref?'':'<p>赛程已公布，开售后显示赔率与预测。</p>');
  return `<details class="fixture compact schedule-preview ${rank?"ranked":""}" data-match="${safeName(issueKey(row))}">${compactSummary(row,Boolean(rank),choices,rank?"":manual?"历史参考":publicFact?"待核验":"未开售",table,badge)}<div class="explanation">${detail}</div></details>`;

}
function renderSaleList(){
  const keys=new Set(homeRanking().map(issueKey));
  const all=archivedFixtures();
  for(const row of saleRows()){
    const k=issueKey(row);
    const old=all.get(k);
    if(onHome(row)) all.set(k,row);

  }
  for(const row of verifiedSaleFacts())if(!all.has(issueKey(row)))all.set(issueKey(row),row);
  const rows=[...all.values()].sort((a,b)=>issueKey(a).localeCompare(issueKey(b)));
  const today=HomeVisual.beijingDay();
  const schedule=currentPublishedSchedule();
  const occupied=new Set(rows.map(issueKey));
  const preview=schedule.filter(r=>!occupied.has(issueKey(r))&&!rows.some(v=>v.kickoff===r.kickoff&&v.home===r.home&&v.away===r.away));
  const upcoming=[...rows.filter(r=>!r.archived).map(issueDate),...schedule.map(r=>r.issue_date)];
  const latest=HomeVisual.defaultScheduleDate(upcoming,today);
  const days=[...new Set([...rows.map(issueDate).filter(d=>d<=today||HomeVisual.withinScheduleHorizon(d,today)),...schedule.map(r=>r.issue_date),latest])].filter(Boolean).sort();
  if((!manualFixtureDate&&activeDay!==latest) || !days.includes(activeDay)){
    if(!days.includes(activeDay))manualFixtureDate=false;
    marketOnly.checked=false;
    activeDay=latest;
    calendarStart="";
    onlyListed.checked=false;
  }
  currentIssue=latest;
  if(!calendarStart)calendarStart=shiftDay(activeDay,-2);
  saleDay.replaceChildren(...days.map(d=>new Option(d,d)));
  saleDay.value=activeDay;
  dayStrip.innerHTML=scoreDays.innerHTML=calendarButtons(calendarStart,days,activeDay);
  const group=rows.filter(r=>issueDate(r)===activeDay).sort((a,b)=>a.match_no.localeCompare(b.match_no,"zh-CN",{numeric:true}));
  const previewGroup=preview.filter(r=>r.issue_date===activeDay);
  selectedArchive=group.filter(r=>r.archived);
  const rankVisible=showRankHistory(activeDay);
  onlyListed.disabled=!rankVisible;
  if(!rankVisible)onlyListed.checked=false;
  const ranked=r=>rankVisible && !r.saleFactOnly && (r.archived?Boolean(r.listed):keys.has(issueKey(r)));
  const snapshotRanked=r=>rankVisible&&Boolean(marketSnapshotRank(r));
  const snapshotCount=previewGroup.filter(snapshotRanked).length;
  const count=rankVisible?group.filter(ranked).length:null;
  const referenceOnly=rankVisible&&count===0&&snapshotCount>0;
  const filterLabel=document.getElementById("onlyListedLabel");
  if(filterLabel)filterLabel.textContent=referenceOnly?"只看参考":"只看上榜";
  renderDailyHero(activeDay,group.length+previewGroup.length,count,group.filter(r=>!r.archived&&(r.saleFactOnly||onHome(r))).length+previewGroup.length);
  document.getElementById("saleCount").innerHTML=`<b>${recordLabel(activeDay)}　${group.length+previewGroup.length} 场</b>　${rankVisible?(activeDay<today?"曾上榜":"上榜")+" "+count+" 场"+(snapshotCount?" · 市场参考 "+snapshotCount:""):"上榜仅展示近15天"}<small class="sale-window">竞彩按当日销售窗口停售，工作日一般 22:00，周末一般 23:00。开赛时间不是停售时间，延期以官方公告为准。</small>`;
  const box=document.getElementById("saleList");
  const expanded=new Set([...box.querySelectorAll(".fixture[open]")].map(x=>x.dataset.match));
  const shown=[...group.filter(r=>!onlyListed.checked||ranked(r)).map(r=>({key:issueKey(r),html:r.saleFactOnly?saleFactLine(r):fixtureLine(r,ranked(r),rankVisible)})),...previewGroup.filter(r=>!onlyListed.checked||(referenceOnly&&snapshotRanked(r))).map(r=>({key:issueKey(r),html:publishedScheduleLine(r)}))];
  box.innerHTML=shown.sort((a,b)=>a.key.localeCompare(b.key,"zh-CN",{numeric:true})).map(r=>r.html).join("")||"未来5天暂无已核实公布赛程或符合条件的赛前观察";
  box.querySelectorAll(".fixture").forEach(x=>x.open=expanded.has(x.dataset.match));
  window.PaperCombo?.render(board,activeDay);
  showScoredCombos();
}

function calendarButtons(start,days,active) {
  return HomeVisual.datePicker(days,active);
}
function renderDailyHero(day,total,listed,pending){
  const hero=document.getElementById("dailyHomeHero");
  const mode=HomeVisual.dayMode();
  const today=new Intl.DateTimeFormat("sv-SE",{timeZone:"Asia/Shanghai",year:"numeric",month:"2-digit",day:"2-digit"}).format(new Date());
  const key=[mode,day,total,listed,pending,today].join("|");
  if(hero.dataset.key!==key){
    hero.dataset.key=key;
    hero.dataset.mode=mode;
    hero.innerHTML=HomeVisual.heroContent(mode,day,total,listed,pending,day===today);
  }
  updateHeroStatus();
}
function updateHeroStatus(){
  const label=document.getElementById("heroSourceStatus");
  if(!label)return;
  const status=document.getElementById("sourceStatus")?.textContent;
  const matches=currentPublishedSchedule().filter(r=>r.issue_date===activeDay);
  const coverage=matches.some(r=>r.schedule_status==="manual_public_schedule"&&r.api_coverage_checked_at);
  const publicFacts=matches.some(r=>r.schedule_status==="crosschecked_public_schedule");
  label.textContent=status==="正常"?"数据状态正常":coverage?"数据源 官网快照":publicFacts?"数据源 赛程已核对":status&&status!=="—"?"数据源 "+status:"数据待更新";
  label.parentElement.classList.toggle("healthy",status==="正常");
}

function briefReview(r,indices,onlyPicks=false){
  const {fields,done}=reviewData(r);
  return indices.map(i=>{
    const [title,value,hit]=fields[i];
    if(!value)return "";
    if(onlyPicks)return `<span class="brief-pick">${safeName(title)} ${safeName(value)}</span>`;
    const status=r.void?"作废":!done?"待赛果":hit?"✓ 中":"× 未中";
    return `<span class="brief-pick">${title} ${safeName(value)} <em class="${done && hit?"won":""}">${status}</em></span>`;
  }).join("")||"无赛前推荐";
}

function reviewCard(r,review) {
  const {fields,done,hits,total,warn,listed,scores} = review;
  const marks = fields.map(([label,value,hit],i)=>{
    const state = !value?"":!done?(r.void?"作废":"待赛果"):hit?"✓ 命中":"× 未中";
    const chips = scores.map(([x,y],j)=>`<span class="${done && r.score===x+":"+y?"correct":""}"><small>${["首选","次选","第三"][j]}</small> ${x}:${y}</span>`).join("");
    return `<div class="audit-field"><span>${label}</span><b>${i===4 && chips?chips:safeName(value||"未记录")}</b><span class="${done && value && hit?"correct":""}">${state}</span></div>`;
  }).join("");
  return `<details class="audit" data-game-key="${issueKey(r)}">
    <summary>
      <span class="audit-meta">${safeName(r.match_no)} · ${safeName(r.league||"")}　${listed && showRankHistory(issueDate(r))?rankBadge():''}<time>${r.kickoff.slice(5)}</time></span>
      <span class="audit-match"><strong>${safeName(r.home)}</strong><em>${r.void?"作废":r.score||"VS"}</em><strong>${safeName(r.away)}</strong><i></i></span>
      <span class="audit-meta">${r.void?"作废":r.result||"已开赛"}${r.half?" · 半场 "+r.half:""}${warn?"<b>　平局预警</b>":""}<span>${total?"命中 "+hits+"/"+total:"赛前记录"}</span></span>
    </summary>
    <div class="audit-body">${marks}</div>
  </details>`;
}

let legacyResults=[];
function setLegacyResults(doc,now=Date.now()){
  if(doc?.schema!=="jc-legacy-results-v1"||doc.source!=="previous user archive V149"||!Array.isArray(doc.rows))return false;
  const clean=[],keys=new Set();
  for(const r of doc.rows){
    if(!/^周[一二三四五六日]\d{3}$/.test(r.match_no)||!/^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$/.test(r.kickoff)||
       !Number.isFinite(epochTime(r.kickoff))||epochTime(r.kickoff)>=Math.min(now,epochTime(RESEARCH_EPOCH_AT))||
       r.issue_date!==issueDate(r)||!/^\d+:\d+$/.test(r.score)||![r.home,r.away].every(x=>typeof x==="string"&&x.trim()&&x.length<=60))return false;
    const k=issueKey(r);if(keys.has(k))return false;keys.add(k);
    clean.push({match_no:r.match_no,kickoff:r.kickoff,home:r.home,away:r.away,score:r.score,legacy:true});
  }
  legacyResults=clean;return true;
}
let resultStart="", resultDate="", newestResult="";
const resultStrip=document.getElementById("resultDays");
function selectResultDate(day){
  if(!day)return;
  resultDate=day;
  renderResults();
}
resultStrip.onclick=e=>{
  const button=e.target.closest("button[data-issue]");
  if(button&&!button.disabled)selectResultDate(button.dataset.issue);
};
resultStrip.onchange=e=>{
  if(e.target.matches(".date-picker-select"))selectResultDate(e.target.value);
};
function dailyComboAudit(day,history){
  const mixed=(history.mixed_recommendations||[]).filter(t=>t.day===day).map(t=>({
    label:(t.scope==="listed"?"上榜":"全场")+" · "+t.size+"串1 · "+(t.strategy==="trio"?"三玩法":"混合")+(t.width===2?"双向":"单向"),
    legs:t.legs.map(leg=>{
      const item=ticketLeg(leg);
      return {name:item.home+" vs "+item.away,pick:item.names.join(" / "),score:item.score,voided:item.voided,settled:item.settled,hit:item.hitIndex>=0};
    })
  }));
  const normal=(history.parlays||[]).filter(t=>t.date===day&&t.legs?.length).map(t=>({
    label:t.kind||t.legs.length+"串1",
    legs:t.legs.map((leg,i)=>{
      const actual=savedRow("draws",leg,history),picks=t.picks?.[i]||leg.pick||[];
      return {name:leg.home+" vs "+leg.away,pick:picks.join(" / "),score:actual?.score,voided:actual?.void,settled:!!actual?.result&&!actual?.void&&picks.length>0,hit:picks.includes(actual?.result)};
    })
  }));
  const tickets=[...normal,...mixed];
  if(!tickets.length)return "";
  const state=t=>t.legs.some(l=>l.voided)?"作废":t.legs.some(l=>!l.settled)?"待赛果":t.legs.every(l=>l.hit)?"命中":"未中";
  const won=tickets.filter(t=>state(t)==="命中").length, lost=tickets.filter(t=>state(t)==="未中").length;
  const rows=tickets.map(t=>`<details class="daily-combo-row"><summary>${safeName(t.label)} <small>${state(t)}</small></summary>`+t.legs.map(l=>
    `<p>${safeName(l.name)} · ${safeName(l.pick)}<br>${safeName(l.score||"—")} · <b>${l.voided?"作废":!l.settled?"待赛果":l.hit?"✓ 命中":"× 未中"}</b></p>`).join("")+"</details>").join("");
  return `<details class="rules daily-combo-audit"><summary>当日组合复盘 <small>中 ${won} · 未中 ${lost}</small></summary><div class="daily-combo-scroll">${rows}</div></details>`;
}
function renderResults(){
  const h=storedHistory||{}, map=new Map();
  for(const r of [...saleRows(),...matchSearchRows,...(h.listed||[]),...(h.sale||[]),...(h.draws||[])]){
    if(!r.match_no||!r.kickoff||(!r.result&&!r.void&&!kickoffStarted(r)&&!r.started))continue;
    const k=issueKey(r), old=map.get(k);
    if(!old || (!old.result && !old.void) || r.result || r.void)map.set(k,r);
  }
  const rows=[...map.values()].sort((a,b)=>a.match_no.localeCompare(b.match_no));
  closedMatches = new Set(rows.filter(r => r.result || r.void).map(issueKey));
  const legacy=legacyResults.filter(r=>!map.has(issueKey(r))&&withinReviewDays(issueDate(r),30));
  const days=[...new Set([...rows,...legacy].map(issueDate))].sort();
  if(!days.includes(resultDate) || (newestResult===resultDate && newestResult!==days.at(-1))){
    resultDate=days.at(-1)||beijingToday();
    resultStart=shiftDay(resultDate,-2);
  }
  newestResult=days.at(-1);
  resultStrip.innerHTML=calendarButtons(resultStart,days,resultDate);
  const selected = rows.filter(r=>issueDate(r)===resultDate);
  const historical=legacy.filter(r=>issueDate(r)===resultDate);
  const reviews = selected.map(r=>reviewData(r));
  document.getElementById("resultCount").textContent = selected.length+" 场"+(historical.length?" · 旧档 "+historical.length+" 场":"");
  document.getElementById("resultSplit").textContent=recordLabel(resultDate);
  const caveat=document.querySelector(".results-panel .source-caveat");
  if(caveat)caveat.textContent=selected.some(r=>r.result_source)?"含开奖公告交叉核对赛果，最终以体彩官方公告为准":"常规时间比分，最终以体彩公告为准";
  const root=document.getElementById("resultsList");
  const posterButton=document.getElementById("showReviewPoster");
  const inWindow=withinReviewDays(resultDate,5);
  posterButton.disabled=!(completedReview(resultDate,h)||savedReviewPoster(resultDate,h));
  posterButton.textContent=inWindow?"复盘海报":"海报仅保留近5天";
  const displayed=[...selected,...historical].sort((a,b)=>a.match_no.localeCompare(b.match_no));
  root.innerHTML=displayed.length?displayed.map(r=>`<div class="simple-result">
    <span class="result-number">${safeName(r.match_no)}${r.legacy?" · 旧档":""}</span>
    <strong>${safeName(r.home)}</strong>
    <b class="simple-score">${safeName(r.void?"作废":/^\d+:\d+$/.test(r.score||"")?r.score:"待赛果")}</b>
    <strong>${safeName(r.away)}</strong>
    </div>`).join(""):"暂无赛果";
  const breakdown=document.getElementById("dailyBreakdown");
  if(breakdown.dataset.day!==resultDate){breakdown.open=false;breakdown.dataset.day=resultDate}
  const counts=reviewCounts(reviews);
  const hits=counts.reduce((n,r)=>n+r.hits,0), total=counts.reduce((n,r)=>n+r.count,0);
  document.getElementById("dailyBreakdownLabel").textContent=total?"中 "+hits+" · 未中 "+(total-hits):"暂无结算预测";
  const audit=document.getElementById("dailyAudit");
  const combosOpen=!!audit.querySelector(".daily-combo-audit[open]");
  const open=new Set([...audit.querySelectorAll(".audit[open]")].map(d=>d.dataset.gameKey));
  const summary=counts.map(({label,hits,count})=>
    `<span>${label}<b>${count?hits+"/"+count:"—"}</b></span>`).join("");
  audit.innerHTML=selected.length?`<div class="audit-counts">${summary}</div>`+selected.map((r,i)=>reviewCard(r,reviews[i])).join("")+dailyComboAudit(resultDate,h):historical.length?"旧周期赛果保留，仅查看比分；不计新周期统计。":"暂无赛果";
  audit.querySelectorAll(".audit").forEach(d=>d.open=open.has(d.dataset.gameKey));
  const comboAudit=audit.querySelector(".daily-combo-audit");if(comboAudit)comboAudit.open=combosOpen;
}

function recommendedOption(r,market,index) {
  const lock=savedRow("market_locks",r);
  const current=(board.goal_fixtures||[]).find(x=>comboKey(x)===comboKey(r));
  const listed=savedRow("listed",r);
  const live=homeRanking().find(x=>comboKey(x)===comboKey(r));
  if(market==="had")return (listed?.dual||live?.pick||[]).includes(mixedLabels.had[index]);
  if(market==="hhad"){
    const tip=lock?.rank_line || (current?.line_ranked && current.line_tip) || (live?.line_fallback?.ranked && live.line_fallback);
    return tip?.pick===index && tip.value===Number(r.lottery_pools?.hhad?.line??r.handicap);
  }
  if(market==="ttg"){
    const span=lock?.rank_goal?.span ?? (current?.goal_ranked?current.estimate?.span:null);
    return Number.isInteger(span) && (index===span || index===span+1);
  }
  if(market==="crs" && (listed || live || lock?.fallback?.ranked || r.line_fallback?.ranked)){
    const picks=savedRow("score_locks",r)?.picks || r.analysis?.scores || [];
    return picks.some(([x,y])=>x+":"+y===mixedScores[index]);
  }
  return false;
}
function rankCorner(r,m,i){
  return recommendedOption(r,m,i)?'<span class="rank-corner">上榜</span>':"";
}
function fullListing() {
  const rows = [];
  const seen = new Set();
  for (const row of [...(board.primary || []), ...(board.secondary || [])]) {
    const key = row.api_fixture_id?String(row.api_fixture_id):issueKey(row);
    if (seen.has(key) || !onHome(row)) continue;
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
  if (row.extraPlay) {
    const offer = row.lottery_pools?.[row.extraPlay];
    const labels = extraPlayLabels(row, row.extraPlay);
    return names.map(name => offer?.combo ? offer.prices[labels.indexOf(name)] || 0 : 0);
  }
  const map = { "主胜": "home", "平": "draw", "客胜": "away" };
  return names.map((name) => Number((row.odds || {})[(row.useLine?"handicap_":"")+map[name]]) || 0);
}
const multiplierInput = document.getElementById("multiple");
function quoteCombination(group,multiple){
  const legs = group.map(row=>{
    const names=legChoice(row).names;
    return {row,names,prices:legOdds(row,names)};
  });
  return quoteLegs(legs, multiple);
}
function quoteLegs(legs, multiple) {
  const count=legs.reduce((n,leg)=>n*leg.names.length,1);
  const quote={legs,count,cost:count*2*multiple,cases:[]};
  if(!Number.isSafeInteger(multiple)||multiple<1||!Number.isSafeInteger(quote.cost)||legs.some(leg=>leg.prices.some(sp=>!(sp>1))))return quote;
  let lowest=Infinity, highest=0, minOdds=Infinity, maxOdds=0;
  function record(prices,names){
    const odds=prices.reduce((a,b)=>a*b,1);
    const payout=oneBetPrize(prices,multiple);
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
      if(officialRound(lo.reduce((p,x)=>p*x,2))*multiple>10000 ||
         officialRound(hi.reduce((p,x)=>p*x,2))*multiple<=10000){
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
    const options=names.map((name,i)=>(row.useLine?mixedLabels.hhad[results3.indexOf(name)]:name)+" "+(prices[i]?prices[i].toFixed(2):"—")).join(" / ");
    return `<div class="combo-leg"><span><small>${row.match_no} · ${row.league} · ${row.kickoff.slice(5)}</small><b>${safeName(row.home)} vs ${safeName(row.away)}</b></span><strong>${row.extraPlay ? (row.extraPlay === "crs" ? "比分 · " : "总进球 · ") : row.useLine ? "让球 "+row.handicap+" · " : ""}${options}</strong></div>`;
  }).join("");
  const legs=q.legs.map(({row,names,prices})=>({
    match_no:row.match_no,kickoff:row.kickoff,home:row.home,away:row.away,
    market:row.extraPlay || (row.useLine?"hhad":"had"),line:row.handicap,
    names:row.useLine?names.map(n=>mixedLabels.hhad[results3.indexOf(n)]):names,prices
  }));
  const range=(lo,hi,format)=>format(lo)+(lo===hi?"":" 至 "+format(hi));
  let summary="缺少对应玩法赔率，暂无法计算。";
  if(!Number.isSafeInteger(multiple)||multiple<1||!Number.isSafeInteger(q.cost))summary="请输入有效的正整数倍数。";
  else if(q.lowest!=null){
    const outcomes=q.cases.length>1?`<details class="outcomes"><summary>逐注返奖 · ${q.count} 注</summary>${q.cases.map(c=>`<p>${c.names.join(" × ")}　${priceText(c.odds)} 倍　${money(c.payout)}</p>`).join("")}</details>`:"";
    summary=`<div class="calc-line">组合赔率 <b>${range(q.minOdds,q.maxOdds,priceText)}</b></div>
      <div class="calc-line">${q.count} 注 × 2 元 × ${multiple} 倍 <b>合计 ${money(q.cost)}</b></div>
      <div class="calc-line payout">命中返奖 <b>${range(q.lowest,q.highest,money)}</b></div>
      <div class="calc-line">命中净盈亏 <b>${range(q.lowest-q.cost,q.highest-q.cost,signedMoney)}</b></div>${outcomes}${storeButton(legs,multiple)}`;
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
    const useLine = !(row.odds?.home > 1) && row.odds?.handicap_home > 1;
    const extraPlay = !(row.odds?.home > 1) && !useLine
      ? ["crs","ttg"].find(code => row.lottery_pools?.[code]?.combo) : null;
    choicesByGame.set(key,{useLine,extraPlay,choices:useLine || extraPlay ? [] : [...legChoice(row).names]});
  }
  return choicesByGame.get(key);
}
function selectedGames() {
  return [...comboList.querySelectorAll("input:checked")].map(input=>{
    const r=comboPool[input.value];
    return {...r,...gameState(r)};
  });
}
function extraPlayLabels(row, market) {
  const offer = row.lottery_pools?.[market];
  return offer?.labels || (market === "ttg" ? Array.from({length:8}, (_, i) => i === 7 ? "7+ 球" : i + " 球") : []);
}
function comboPlayOptions(row, play) {
  if (play === "crs" || play === "ttg") {
    const names = extraPlayLabels(row, play);
    return {names, prices:legOdds({...row,extraPlay:play},names)};
  }
  return {
    names:results3,
    prices:legOdds({...row,useLine:play === "1"},results3),
  };
}
function showChoices(input) {
  const row = comboPool[input.value], state = gameState(row);
  const root = input.closest(".selection");
  const editor = root.querySelector(".choice-editor");
  editor.hidden = !input.checked;
  const play = state.extraPlay || (state.useLine ? "1" : "0");
  const {names, prices} = comboPlayOptions(row, play);
  const labels = {"0":"胜平负", "1": "让球 " + (row.handicap || "暂缺"), ttg:"总进球",crs:"比分"};
  root.querySelector("label b").textContent = (state.useLine || state.extraPlay ? labels[play] + " · " : "") + (state.choices.join("或") || "待选");
  root.querySelector(".small-sp").textContent = labels[play] + "　" +
    (state.extraPlay ? state.choices.map(name => name + " @" + legOdds({...row,...state}, [name])[0]).join(" / ") : prices.map(price => price || "—").join(" / "));
  if (editor.hidden) return;
  const buttons = Object.entries(labels).map(([key, label]) => {
    const published = comboPlayOptions(row,key).prices;
    const valid = ["crs","ttg"].includes(key) ? published.some(price => price > 1)
      : published.every(price => price > 1) && (key !== "1" || /^[+-]?\d+$/.test(row.handicap));
    return `<button type="button" data-play="${key}" aria-pressed="${key === play}" ${valid ? "" : "disabled"}>${safeName(label)}</button>`;
  }).join("");
  const picks = names.map((name,i) => `<button type="button" data-pick="${i}" aria-pressed="${state.choices.includes(name)}" ${prices[i]>1 ? "" : "disabled"}>${rankCorner(row,state.extraPlay||(state.useLine?"hhad":"had"),i)}${safeName(state.useLine ? ["让胜","让平","让负"][i] : name)} <small>${prices[i] || "—"}</small></button>`).join("");
  editor.innerHTML = `<div class="choice-markets">${buttons}</div><div class="${state.extraPlay ? "choice-extra" : ""}">${picks}</div>`;
}
comboList.addEventListener("click", event => {
  const button = event.target.closest("button");
  if (!button) return;
  const root = button.closest(".selection");
  const input = root.querySelector("input");
  const row = comboPool[input.value], state = gameState(row);
  const previous = state.extraPlay || (state.useLine ? "1" : "0");
  if (button.dataset.play != null) {
    const play = button.dataset.play;
    if (previous !== play) {
      state.useLine = play === "1";
      state.extraPlay = ["crs","ttg"].includes(play) ? play : null;
      state.choices = play === "0" ? [...legChoice(row).names] : [];
    }
  } else {
    const name = comboPlayOptions(row, previous).names[Number(button.dataset.pick)];
    if (state.choices.includes(name)) state.choices = state.choices.filter(item => item !== name);
    else if (!state.extraPlay || state.choices.length < 2) state.choices = [...state.choices,name];
  }
  showChoices(input);
  updateComboSelection();
  const refocus = button.dataset.play != null ? `[data-play="${button.dataset.play}"]` : `[data-pick="${button.dataset.pick}"]`;
  root.querySelector(refocus)?.focus({preventScroll:true});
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
  const ranked=homeRanking().filter(r=>openListed(r)&&(!activeDay||issueDate(r)===activeDay));
  const offered = new Map((board.goal_fixtures || []).map(row => [issueKey(row),row.lottery_pools]));
  const rowsByMatch = new Map();
  for (const row of [...ranked,...saleRows(),...(board.goal_fixtures || [])]) {
    if (!openListed(row) || (activeDay&&issueDate(row)!==activeDay) || rowsByMatch.has(issueKey(row))) continue;
    const lottery_pools = offered.get(issueKey(row));
    const extra = ["crs","ttg"].some(code => lottery_pools?.[code]?.combo && lottery_pools[code].prices.some(price => price > 1));
    if (ranked.includes(row) || row.odds?.home > 1 || row.odds?.handicap_home > 1 || extra)
      rowsByMatch.set(issueKey(row), {...row,lottery_pools,comboRanked:ranked.includes(row)});
  }
  const rows = [...rowsByMatch.values()];
  const past=document.getElementById("archivedCombos");
  const showPast=!rows.length && selectedArchive.length>0;
  past.hidden=!showPast;
  document.getElementById("comboForm").hidden=comboPresets.hidden=showPast;
  if(showPast)past.textContent="本期比赛已开赛，可在混合组合中查看赛前推荐及模拟复盘。";
  // Keep the checked rows, keyboard focus and scroll position during timer refreshes.
  const signature = JSON.stringify(rows.map(r => [
    comboKey(r), r.handicap, r.league, r.confidence, r.single_rate, legChoice(r).names, r.odds, r.lottery_pools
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
    <span><small>${r.match_no} · ${r.league} · ${r.kickoff.slice(5)} ${r.comboRanked?" · 上榜":""}</small>
      <strong>${safeName(r.home)} <em>vs</em> ${safeName(r.away)}</strong><small class="small-sp"></small></span><b></b>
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
  const groups = combinations(bettableListed().filter(r=>!activeDay||issueDate(r)===activeDay), size);
  const cards = document.getElementById("comboCards");
  cards.innerHTML = groups.map(group => `<div class="preset-row">
    <div>${group.map(r => `<div><small>${r.match_no}</small> ${safeName(r.home)} vs ${safeName(r.away)}<small> ${legChoice(r).names.map(n=>n+" "+legOdds(r,[n])[0]).join(" / ")}</small></div>`).join("")}</div>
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
  const map=new Map();
  for(const r of storedHistory?.draws||[])if(r.result&&!r.void)map.set([r.kickoff,r.match_no,r.home,r.away].join("|"),r);
  return map;
}
function archiveListed(){
  const map=new Map(),results=resultIndex();
  for(const r of storedHistory?.listed||[]){
    const key=[r.kickoff,r.match_no,r.home,r.away].join("|"),found=results.get(key);
    if(!map.has(key))map.set(key,restoreListed({...r,result:found?.result||r.result,score:found?.score||r.score}));
  }
  return [...map.values()];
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
  return (storedHistory?.parlays||[]).filter(researchTicket);
}
function beijingToday() {
  return HomeVisual.beijingDay(Date.now());
}
function recentDate(key, days = 10) {
  if (!key) return false;
  const end = beijingToday();
  return key >= shiftDay(end, 1 - days) && key <= end;
}
function historyRate(mode, rows) {
  if (mode === "2" || mode === "3" || mode === "4") {
    const settled = rows.filter((row) => row.settled && !row.void && officialTicketEvidence(row));
    return { settled: settled.length, hits: settled.filter((row) => row.hit).length, unit: "张" };
  }
  const settled = rows.filter((row) => row.result && officialResultEvidence(row) && !row.void && matchHit(row, mode) != null);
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
  const rows = listed.filter(row => {
    if (leg.api_fixture_id && row.api_fixture_id) return row.api_fixture_id === leg.api_fixture_id;
    return row.match_no === leg.match_no && row.home === leg.home && (!leg.kickoff || row.kickoff === leg.kickoff);
  });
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
  if (query === "3d") {
    box.innerHTML = '<article class="match-search-card"><div class="search-teams"><a href="https://chenyang1995.github.io/public-statistics/" rel="noreferrer" referrerpolicy="no-referrer"><strong>打开独立统计站 ›</strong></a></div></article>';
    return;
  }
  if (!query) {
    box.innerHTML = "";
    return;
  }
  const byFixture = new Map();
  for(const r of [...matchSearchRows,...saleRows()]){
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
    const state = row.result ? "已有赛果" : matchPhase(row);
    const score = row.score ? `${row.score} ${row.result || ""}` : (row.result || "—");
    let reason = "";
    if (row.listed) reason = `<p>上榜理由：${row.reason || "当时没有留下上榜理由"}</p>`;
    if (!row.listed) reason = `<p>未上榜理由：${row.why_out || row.reason || "当时没有留下原因"}</p>`;
    const outcome = row.result ? [score, row.listed ? state : ""].join(" ").trim() : state;
    return `<article class="match-search-card">
      <div class="search-teams"><span>${row.kickoff || row.date || ""}</span><strong>${safeName(row.home)} vs ${safeName(row.away)}</strong></div>
      <div class="search-pick">${listed}${pick ? " · 推荐 " + pick : ""}<strong>${outcome}</strong></div>
      <details><summary>查看理由</summary>${row.match_no || ""}${reason}</details>
    </article>`;
  }).join("");
}
function directionTrend(single, dual) {
  const days = [...new Set([...single,...dual].map(issueDate))].sort();
  const series = [
    ["单向",single,r=>r.single===r.result],
    ["双向",dual,r=>r.dual.includes(r.result)]
  ].map(([label,rows,hit],index)=>{
    let total=0, hits=0;
    const points=[];
    days.forEach((day,i)=>{
      const batch=rows.filter(r=>issueDate(r)===day);
      total+=batch.length;
      hits+=batch.filter(hit).length;
      if(total) points.push([days.length===1 ? 150 : 6+288*i/(days.length-1),86-80*hits/total,day,hits,total]);
    });
    return {
      key:`<div class="series-${index}"><span>${label}</span><b>${total ? (100*hits/total).toFixed(1)+"%" : "—"}</b></div>`,
      path:`<g class="series-${index}"><polyline points="${points.map(([x,y])=>x+","+y).join(" ")}" fill="none" stroke="currentColor" stroke-width="2" vector-effect="non-scaling-stroke"/>
        ${points.map(([x,y,date,h,n])=>`<path d="M${x} ${y}h0.01" stroke="currentColor" stroke-linecap="round" stroke-width="7" vector-effect="non-scaling-stroke"><title>${date} ${label} ${h}/${n} · ${(100*h/n).toFixed(1)}%</title></path>`).join("")}</g>`
    };
  });
  return `<div class="trend-head"><h4>方向累计命中率</h4>${series.map(s=>s.key).join("")}</div>
    ${days.length ? `<div class="trend-plot"><div><span>100%</span><span>50%</span><span>0%</span></div>
    <svg viewBox="0 0 300 92" preserveAspectRatio="none" role="img" aria-label="按有结算记录的场次日期累计">
      <path d="M0 6H300 M0 46H300 M0 86H300" stroke="var(--line)" stroke-dasharray="3 3"/>
      ${series.map(s=>s.path).join("")}</svg></div>
    <div class="trend-axis">${days.map((d,i)=>`<span>${i===days.length-1 || (i%Math.ceil(days.length/5)===0 && days.length-1-i>=Math.ceil(days.length/5)) ? d.slice(5).replace("-","/") : ""}</span>`).join("")}</div>` : "<p>暂无已结算方向预测</p>"}`;
}
function renderApiCompare(history,fixtures){
  const records=(history.api_predictions||[]).filter(r=>recentDate(issueDate(r),15));
  const rows=records.map(r=>({r,result:fixtures.get(issueKey(r))})).filter(({r,result})=>
    result && result.home===r.home && result.away===r.away && !result.void && /^\d+:\d+$/.test(result.score||""));
  const direction=rows.map(({r,result})=>{
    const p=r.probabilities;
    if(!p)return null;
    const top=Object.keys(p).filter(k=>p[k]===Math.max(...Object.values(p)));
    if(top.length!==1)return null;
    return ({home:"主胜",draw:"平",away:"客胜"})[top[0]]===result.result;
  }).filter(v=>v!==null);
  const totals=rows.map(({r,result})=>{
    const p=r.total_goals;if(!p)return null;
    const total=result.score.split(":").map(Number).reduce((a,b)=>a+b,0);
    if(total===p.value)return null;
    return p.side==="under"?total<p.value:total>p.value;
  }).filter(v=>v!==null);
  const stat=a=>a.length?a.filter(Boolean).length+" / "+a.length:"未有样本";
  document.getElementById("apiCompareTitle").textContent="API-Football 独立对照 · "+records.length+" 场";
  document.getElementById("apiCompare").innerHTML=records.length?
    `<p>已采集 ${records.length} 场 · 已完场 ${rows.length} 场</p><div class="coverage-list"><div><span>胜平负方向</span><b>${stat(direction)}</b></div><div><span>大小球</span><b>${stat(totals)}</b></div></div><p>独立接口结果，不参与本站推荐、评分或模拟投入。</p>`:
    "<p>暂无赛前接口记录。待体彩新场次开售后自动采集；不会补造以往预测。</p>";
}
function renderRate() {
  const history = storedHistory || {};
  const fixtures = new Map();
  for (const row of [...(history.sale || []), ...(history.draws || [])]) {
    if (!row.kickoff || !row.match_no || !recentDate(issueDate(row),15)) continue;
    const key = issueKey(row);
    const previous = fixtures.get(key) || {};
    fixtures.set(key, {
      ...previous, ...row,
      result: row.result || previous.result,
      score: row.score || previous.score,
      void: row.void || previous.void,
      single: savedRow("sale",row,history)?.single??savedRow("listed",row,history)?.pick?.[0],
      dual: savedRow("sale",row,history)?.dual??savedRow("listed",row,history)?.dual
    });
  }
  const all=[...new Map([...fixtures.values()].map(r=>[r.api_fixture_id?String(r.api_fixture_id):issueKey(r),r])).values()];
  const settled = all.filter(row=>row.result && !row.void);
  const single = settled.filter(row=>typeof row.single==="string" && row.single);
  const dual = settled.filter(row=>row.dual?.length===2);
  const goalCounts=[0,0], lineCounts=[0,0], goalSeen=new Set(),lineSeen=new Set();
  const goalSamples=[], lineSamples=[];
  for (const lock of history.market_locks || []) {
    const result = fixtures.get(issueKey(lock));
    if (!result || result.void || result.home!==lock.home || result.away!==lock.away) continue;
    const score = /^(\d+):(\d+)$/.exec(result.score || "");
    if (!score) continue;
    const [, home, away] = score.map(Number);
    const goal = lock.goal, line = lock.line;
    const unique=result.api_fixture_id?String(result.api_fixture_id):issueKey(result);
    if (Number.isInteger(goal?.span) && researchLock(lock,goal.at??null) && !goalSeen.has(unique)) {
      goalSeen.add(unique);
      goalSamples.push(result);
      goalCounts[1]++;
      if (Math.min(7,home+away) === goal.span || Math.min(7,home+away) === goal.span+1) goalCounts[0]++;
    }
    if (Number.isInteger(line?.value) && [0,1,2].includes(line.pick) && researchLock(lock,line.at??null) && !lineSeen.has(unique)) {
      lineSeen.add(unique);
      lineSamples.push(result);
      lineCounts[1]++;
      const adjusted = home+line.value-away;
      if ((adjusted>0 ? 0 : adjusted===0 ? 1 : 2) === line.pick) lineCounts[0]++;
    }
  }
  const archive = archiveListed();
  const allTickets = archiveParlays();
  const tickets = allTickets.filter(row=>recentDate(recordKey(row),15));
  const undatedTickets=allTickets.filter(row=>!recordKey(row)).length;
  const matchRates = [
    ["单向",single.filter(row=>row.single===row.result).length,single.length],
    ["双向",dual.filter(row=>row.dual.includes(row.result)).length,dual.length],
    ["进球数区间",...goalCounts],
  ];
  const scoreSamples=[];
  for (const [width, label] of [[1,"比分首选"],[3,"比分前三"]]) {
    const distinctScores=new Set();
    const samples=(history.score_locks||[]).filter(lock=>{
      const row=fixtures.get(issueKey(lock));
      const key=String(lock.official_match_id);
      const ok=row && exactResearchMatch(row,lock) && !row.void && /^\d+:\d+$/.test(row.score||"") && researchLock(lock) && lock.picks?.length>=width&&!distinctScores.has(key);
      if(ok)distinctScores.add(key);return ok;
    });
    if(width===1)scoreSamples.push(...samples);
    matchRates.push([label,samples.filter(lock=>lock.picks.slice(0,width).some(p=>p[0]+":"+p[1]===fixtures.get(issueKey(lock)).score)).length,samples.length]);
  }
  matchRates.push(["让球胜平负",...lineCounts]);
  const comboRates = [];
  for (const size of [2,3,4]) {
    const label = size+"串1";
    const pairs = tickets.filter(row=>(row.kind || "2串1")===label)
      .map(row=>settleTicket(row,archive)).filter(row=>row.settled);
    comboRates.push([label,pairs.filter(row=>row.hit).length,pairs.length]);
    const mixed = board.mixed_rates?.[size];
    comboRates.push(["混合 "+label,mixed?.[0] || 0,mixed?.[1] || 0]);
  }
  const tied=dual.filter(r=>r.result==="平");
  const audit=board.mixed_replay?.draw_audit;
  document.getElementById("drawSummary").textContent=
    "双向样本中有 "+tied.length+" 场平局，覆盖 "+tied.filter(r=>r.dual.includes("平")).length+" 场，漏掉 "+tied.filter(r=>!r.dual.includes("平")).length+" 场。"+
    (audit?.samples ? "有赛前提醒记录的 "+audit.samples+" 场中，提醒 "+audit.alerts+" 场，实际平局 "+audit.draws+" 场，提前提醒 "+audit.caught+" 场。":"")+
    "当前规则：平局概率达到 25%、双向含平或模型提示防平时提醒。";
  comboRates.push(["混合 5串1",...(board.mixed_rates?.[5]||[0,0])]);
  for(const n of [3,4,5]){
    const trio=(board.mixed_replay?.open?.selected||[]).filter(t=>t.strategy==="trio"&&t.size===n);
    if(trio.length)comboRates.push(["三种 "+n+"串1",trio.reduce((a,t)=>a+t.hit,0),trio.reduce((a,t)=>a+t.done,0)]);
  }
  const voided = all.filter(row=>row.void).length;
  const summary = [
    ["锁定观察场次", all.length],
    ["已有赛果", settled.length],
    ["待赛果", all.length - settled.length - voided],
    ["作废", voided],
  ];
  document.getElementById("saleSummary").innerHTML = summary.map(([label, value]) =>
    `<div><dt>${label}</dt><dd>${value}<small> 场</small></dd></div>`).join("");
  document.getElementById("directionTrend").innerHTML = directionTrend(single,dual);
  const rateGroup = (title, rows, unit) => `<section class="rate-group">
    <h4>${title}<small>命中 / 结算（${unit}）</small></h4><div class="rate-grid">${rows.map(([label,hits,count]) => {
      const rate = count ? (100 * hits / count).toFixed(1) : null;
      return `<article class="rate-card">
        <span>${label}</span><strong>${rate === null ? "—" : rate + "%"}</strong>
        <span class="rate-meter" aria-hidden="true"><i style="width:${rate || 0}%"></i></span>
        <small>${count ? hits+" / "+count : "未有样本"}</small>
      </article>`;
    }).join("")}</div></section>`;
  document.getElementById("rateCards").innerHTML=rateGroup("单场预测",matchRates,"场");
  document.getElementById("comboRateCards").innerHTML=rateGroup("串关组合",comboRates,"组");
  const days=all.map(issueDate).filter(Boolean).sort();
  const range=days.length?recordLabel(days[0])+" – "+recordLabel(days.at(-1)):"暂无场次";
  document.getElementById("statsPeriod").textContent=range+" · 按体彩编号日";
  const coverage=(label,rows)=>{
    const dates=rows.map(issueDate).filter(Boolean).sort();
    const period=dates.length?recordLabel(dates[0])+(dates.at(-1)!==dates[0]?" – "+recordLabel(dates.at(-1)):""):"尚未记录";
    return `<div><span>${label}</span><b>${rows.length} / ${settled.length} 场</b><small>${period}</small></div>`;
  };
  document.getElementById("statsCoverage").innerHTML=
    `<p>独立比赛按赛事识别去重；模型观察与组合记录分开统计，同场不同玩法不可相加。未记录的场次不补算。</p><div class="coverage-list">${coverage("单向",single)}${coverage("双向",dual)}${coverage("进球数",goalSamples)}${coverage("让球",lineSamples)}${coverage("比分",scoreSamples)}</div>`+
    (undatedTickets?`<p>另有 ${undatedTickets} 组旧组合未保存编号日，保留在历史账本，不混入近15日统计。</p>`:"")+
    "<p>赛果来自比赛数据与开奖公告交叉核对，官方公告为准；预测由本站模型独立计算。</p>";
  renderApiCompare(history,fixtures);
  renderMarketArchive();
  renderMixedResults();

}
const matchSearch = document.getElementById("matchSearch");
if (matchSearch) matchSearch.addEventListener("input", renderMatchSearch);
document.querySelectorAll(".nav button").forEach((btn) => btn.addEventListener("click", () => {
  document.querySelectorAll(".nav button").forEach((item) => item.classList.toggle("active", item === btn));
  const page = btn.dataset.page;
  document.documentElement.classList.toggle("beidan-page-active",page==="beidan");
  // Both secondary pages use the exact same header slot, while preserving their date state.
  document.documentElement.classList.toggle("secondary-calendar-page",["history","scores"].includes(page));
  document.getElementById("secondaryCalendarBar").hidden=!["history","scores"].includes(page);
  document.getElementById("secondaryHistoryHeader").hidden=page!=="history";
  document.getElementById("secondaryScoresHeader").hidden=page!=="scores";
  document.querySelectorAll(".nav button").forEach(item=>item===btn?item.setAttribute("aria-current","page"):item.removeAttribute("aria-current"));
  window.scrollTo(0,0);
  if(page==="history")renderResults();
  if (["history","sim"].includes(page)) refreshResults();
  document.getElementById("homePage").style.display = page==="home" ? "" : "none";
  document.getElementById("historyPage").style.display = page === "history" ? "block" : "none";
  document.getElementById("simulationPage").style.display = page === "sim" ? "block" : "none";
  const beidanPage=document.getElementById("beidanPage");
  if(beidanPage)beidanPage.hidden=page!=="beidan";
  if(page==="beidan")window.BeidanUI?.activate();
  const scoresPage=document.getElementById("scoresPage"),analysis=document.getElementById("todayPage"),panel=document.getElementById("analysisPanel");
  if(page==="scores"){
    scoresPage.hidden=false;
    document.getElementById("analysisDestination").append(analysis);
    panel.open=true;
    document.querySelector('[data-unified-view="scores"]').click();
  } else {
    if(analysis.parentElement!==document.getElementById("homePage")){
      document.getElementById("homePage").append(analysis);
      panel.open=false;
    }
    const leavingScores=!scoresPage.hidden;
    scoresPage.hidden=true;
    if(leavingScores)document.querySelector('[data-unified-view="mixed"]').click();
  }
}));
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
function oneBetPrize(sps,multiple=1) {
  let raw = 2;
  sps.forEach((sp) => { raw *= sp; });
  let prize = officialRound(raw);
  if (prize < 2) prize = 2;
  const cap = prizeCap(sps.length);
  if (prize > cap) prize = cap;
  prize=officialRound(prize*multiple);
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
function showToast(msg) {
  const toast = document.getElementById("toast");
  toast.textContent = msg;
  toast.classList.add("show");
  setTimeout(() => toast.classList.remove("show"), 1600);
}
function signedMoney(value) {
  return (value > 0 ? "+" : value < 0 ? "−" : "") + money(Math.abs(value));
}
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
  const notice=document.getElementById("oddsNotice");
  const reference=currentPublishedSchedule().some(r=>r.schedule_status==="manual_public_schedule"&&r.api_coverage_checked_at);
  notice.textContent=reference?"体彩官网快照 "+String(marketReference.official_quote_at).slice(5,19).replace("T"," ")+"；API "+String(marketReference.api_quote_at).slice(5,19).replace("T"," ")+"。市场参考百分比不是正式模型综合分；来源及模型审计独立记录。":"胜平负为采集时赔率，可能与体彩当前值不同。";
  const audit=document.getElementById("quoteAuditDetails");
  if(audit){audit.hidden=!reference; if(reference) {const refs=Object.entries(manualQuoteReference26);const probability=refs.map(([no,ref])=>safeName(no)+' '+ref.max_gap_pp.toFixed(2)+'pp').join('；');const price=refs.filter(([,ref])=>ref.price_comparison).map(([no,ref])=>{const p=ref.price_comparison;return safeName(no)+' '+p.official_overround_percent.toFixed(2)+'% / '+p.external_median_overround_percent.toFixed(2)+'%（返还指数 '+p.official_return_index_percent.toFixed(2)+'% / '+p.external_return_index_from_median_percent.toFixed(2)+'%）'}).join('；');audit.innerHTML='<a href="https://www.sporttery.cn/jc/jsq/zqspf/" rel="noreferrer">体彩官方计算器</a><p>去水后概率最大差：'+probability+'</p><p>超额概率和理论返还指数（体彩／外部）：'+price+'</p>'; }}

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
  updateHeroStatus();
  document.getElementById("updatedCount").textContent=(h?.count??board.on_sale_count??"—")+" 场";
}
function fetchGithubJson(name,force=false) {
  if (["localhost","127.0.0.1"].includes(location.hostname)) return fetchLocalJson(name);
  const stamp = force?`&t=${Date.now()}`:"";
  const api = `https://api.github.com/repos/chenyang1995/matchpredict/contents/data/${name}?ref=main${stamp}`;
  const pages = `https://chenyang1995.github.io/matchpredict/data/${name}${force?`?t=${Date.now()}`:""}`;
  const read = (url, headers) => fetch(url, { cache: force?"no-store":"no-cache", headers }).then((res) => {
    if (!res.ok) throw new Error(String(res.status));
    return res.json();
  });
  return read(api, { Accept: "application/vnd.github.raw" }).catch(() => read(pages));
}
function fetchLocalJson(name) {
  return fetch(`data/${name}?t=${Date.now()}`, { cache: "no-store" }).then((res) => res.ok ? res.json() : null).catch(() => null);
}
function applyDailyTheme() {
  const theme=HomeVisual.dailyTheme();
  if(document.documentElement.dataset.theme!==theme)document.documentElement.dataset.theme=theme;
}

function acceptEpochData(data,history){
  if(!isResearchEpoch(data)||!isResearchEpoch(history))return false;
  const clean=cleanResearchHistory(history);
  if(!clean)return false;
  if(board.updated_at&&data.updated_at&&epochTime(data.updated_at)<epochTime(board.updated_at))return false;
  board={...data,history:{}};
  if(!isResearchEpoch(board.ledger))board.ledger=undefined;
  storedHistory=clean;
  matchSearchRows=clean.search;
  applyDailyTheme();showQuota(data.quota);
  renderResults();renderBoard();renderMatchSearch();renderRate();renderRefresh(data.beijing_now);
  return true;
}
// Read the currently published data files, not a browser cache.
// First paint uses only verified offer facts. No prediction, ranking,
 // historical lock, or simulation state changes until the full snapshot agrees.
let initialPreviewShown=false;
function renderVerifiedLoadingPreview(source){
  if(board.snapshot_id||initialPreviewShown||!source?.snapshot_id)return false;
  const facts=verifiedSaleFacts(Date.now(),source);
  const day=HomeVisual.defaultScheduleDate(facts.map(issueDate),HomeVisual.beijingDay());
  const rows=facts.filter(r=>issueDate(r)===day).sort((a,b)=>a.match_no.localeCompare(b.match_no,"zh-CN",{numeric:true}));
  const list=document.getElementById("saleList"),count=document.getElementById("saleCount");
  if(!rows.length||!list||!count||manualFixtureDate)return false;
  list.innerHTML=rows.map(r=>'<details class="fixture compact sale-fact-only"><summary><span class="clockcode">'+safeName(r.match_no)+'<b>'+kickTime(r)+'</b></span><span class="matchbody"><strong>'+safeName(r.home)+' <em>VS</em> '+safeName(r.away)+'</strong><span class="compactpick"><span>报价已读取 · 校验中</span>'+homeRowOdds(r)+'</span></span><span class="resultmark">校验中 <i>›</i></span></summary><div class="explanation"><p>模型和历史资料正在独立核验，完整结果随后显示。</p></div></details>').join("");
  count.textContent=day.slice(5).replace("-","月")+"日　"+rows.length+" 场 · 正在核验模型与历史";
  initialPreviewShown=true;
  return true;
}
let boardReadPromise=null;
async function readBoardBundle(force=false){
  const names=["board.json","history.json","ledger.json","market_reference.json","public_schedule.json","legacy_results.json"];
  const read=name=>fetchGithubJson(name,force).catch(()=>fetchLocalJson(name));
  const first=read(names[0]);
  if(!force&&!board.snapshot_id){
    // Give the first mobile view a head start instead of downloading 3 MB of history in competition.
    try{const candidate=await first;if(typeof renderVerifiedLoadingPreview==="function")renderVerifiedLoadingPreview(candidate)}catch{}
  }
  const settled=await Promise.allSettled([first,...names.slice(1).map(read)]);
  const [data,history,ledger,reference,schedule,legacy]=settled.map(r=>r.status==="fulfilled"?r.value:null);
  setLegacyResults(legacy);
  const beforeSchedule=JSON.stringify(publicSchedule);
  const scheduleOk=setPublicSchedule(schedule);
  const scheduleChanged=scheduleOk&&beforeSchedule!==JSON.stringify(publicSchedule);
  if(![data,history,ledger].every(isResearchEpoch)||
     !data.snapshot_id||history.snapshot_id!==data.snapshot_id||ledger.snapshot_id!==data.snapshot_id||
     (board.snapshot_id&&epochTime(data.snapshot_id)<epochTime(board.snapshot_id))){
    if(scheduleOk&&typeof renderSaleList==="function"){renderSaleList();renderGoals();}
    if(typeof renderResults==="function")renderResults();
    throw new Error("竞彩数据读取不完整或版本不同，保留上次有效记录");
  }
  const beforeReference=marketReference;
  const marketOk=setMarketReference(reference);
  if(!acceptEpochData({...data,ledger},history))throw new Error("新研究周期数据待同步");
  return {marketOk,marketChanged:marketOk&&JSON.stringify(beforeReference)!==JSON.stringify(marketReference),scheduleOk,scheduleChanged};
}
async function loadBoard(force=false) {
  if(boardReadPromise){
    if(!force)return boardReadPromise;
    try{await boardReadPromise}catch{}
    // A manual request always performs a new network read, even after an automatic refresh.
    if(boardReadPromise){try{await boardReadPromise}catch{}}
  }
  const pending=readBoardBundle(force);
  boardReadPromise=pending;
  try{return await pending}finally{if(boardReadPromise===pending)boardReadPromise=null}
}
let lastResultRead=0;
async function refreshResults(){
  if(Date.now()-lastResultRead<60000)return;
  lastResultRead=Date.now();
  try{await loadBoard()}catch{}
}
setInterval(()=>{if(!document.hidden)refreshResults()},300000);
document.getElementById("manualRefreshBtn").addEventListener("click",async()=>{
  const button=document.getElementById("manualRefreshBtn");
  button.disabled=true;
  button.textContent="更新中";
  const before=board.snapshot_id;
  try{
    const [jc,north]=await Promise.allSettled([loadBoard(true),window.BeidanUI?.activate(true)]);
    if(jc.status!=="fulfilled")throw new Error("竞彩数据读取失败");
    lastResultRead=Date.now();
    const northOk=north.status==="fulfilled"&&north.value===true;
    const marketOk=jc.value.marketOk;
    if(northOk&&marketOk){
      try{localStorage.setItem("mp-manual-refresh",nowBeijingText())}catch{}
    }
    renderRefresh(board.beijing_now);
    const changed=board.snapshot_id!==before||jc.value.marketChanged||jc.value.scheduleChanged;
    showToast(!northOk||!marketOk?"部分资料未更新，保留上次有效数据":changed?"已更新":"已重新读取竞彩，源端暂无新数据");
  }catch{showToast("刷新未完成，保留上次有效数据")}
  finally{button.disabled=false;button.textContent="手动刷新"}
});
setInterval(() => {
  applyDailyTheme();
  renderRefresh(board && board.beijing_now);
  if (board && (board.primary || board.board)) {
    renderResults();
    renderBoard();
  }
}, 60000);
loadBoard().then(openAccountLink).catch(() => {
  if(currentPublishedSchedule().length)renderSaleList();
  else document.getElementById("saleList").innerHTML = `<div class="analysis">暂无符合条件赛前观察 · 新研究周期数据待同步</div>`;
});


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
const marketOnly=document.getElementById("marketOnly");
let mixedDay="";
let marketKind="mixed";
document.querySelectorAll("[data-unified-view]").forEach(button=>button.addEventListener("click",()=>{
  marketKind=button.dataset.unifiedView;
  marketOnly.checked=false;
  document.querySelectorAll("[data-unified-view]").forEach(item=>{
    const active=item===button;
    item.classList.toggle("active",active);
    item.setAttribute("aria-pressed",String(active));
  });
  if(marketKind==="mixed")document.getElementById("ordinaryCombo").open=!document.getElementById("comboForm").hidden;
  renderGoals();
}));
marketOnly.onchange=renderGoals;
function marketArchive(history, line, ranked) {
  const key = row => JSON.stringify([row.kickoff, row.match_no, row.home, row.away]);
  const field = (ranked ? "rank_" : "") + (line ? "line" : "goal");
  const picks = new Map();
  for (const row of history?.market_locks || []) {
    const pick = row[field];
    const kickoff = Date.parse(row.kickoff.replace(" ", "T") + ":00+08:00");
    if (Date.parse(pick?.at) < kickoff && !picks.has(key(row))) picks.set(key(row), pick);
  }
  const draws = new Map();
  for (const row of history?.draws || []) {
    if (recentDate(issueDate(row),15) && !row.void && /^\d+:\d+$/.test(row.score)) {
      draws.set(key(row), row);
    }
  }
  const entries = [];
  for (const [id, row] of draws) {
    const pick = picks.get(id);
    if (!pick) continue;
    const [home, away] = row.score.split(":").map(Number);
    let label, hit;
    if (line) {
      const diff = home + Number(pick.value) - away;
      label = "主 " + (pick.value > 0 ? "+" : "") + pick.value + " · " + ["让胜","让平","让负"][pick.pick];
      hit = pick.pick === (diff > 0 ? 0 : diff === 0 ? 1 : 2);
    } else {
      label = pick.span + "–" + (pick.span===6?"7+":pick.span + 1) + " 球";
      hit = Math.min(7,home+away) >= pick.span && Math.min(7,home+away) <= pick.span + 1;
    }
    entries.push({row, label, hit});
  }
  entries.sort((a,b) => b.row.kickoff.localeCompare(a.row.kickoff));
  return {entries, hits: entries.filter(entry => entry.hit).length, total: draws.size};
}

function renderMarketArchive() {
  const root = document.getElementById("marketHistoryRows");
  const open = new Set([...root.querySelectorAll("details[open]")].map(element => element.dataset.key));
  root.innerHTML = [false, true].flatMap(line => [false, true].map(ranked => {
    const title = (line ? "让球" : "进球数") + (ranked ? "上榜" : "全场");
    const {entries, hits, total} = marketArchive(storedHistory, line, ranked);
    const rate = entries.length
      ? `${hits}/${entries.length} · ${(100 * hits / entries.length).toFixed(1)}%`
      : "暂无已结算预测";
    const rows = entries.map(({row, label, hit}) =>
      `<div style="padding:8px 0;border-top:1px solid var(--line)">
        <small>${safeName(issueDate(row))} · ${safeName(row.match_no)}</small>
        <div>${safeName(row.home)}　<b>${row.score}</b>　${safeName(row.away)}</div>
        ${safeName(label)}　<strong>${hit ? "命中" : "未中"}</strong>
      </div>`).join("");
    return `<details data-key="${title}" ${open.has(title) ? "open" : ""}>
      <summary>${title}命中率　${rate}</summary>
      <p>有效赛果 ${total} 场 · 可核对赛前预测 ${entries.length} 场</p>
      <div style="max-height:55vh;overflow:auto">${rows}</div>
    </details>`;
  })).join("");
}

function goalSplit(low) {
  if (!Number.isFinite(low) || low<0 || low>100) return "";
  return `<div class="totals-tendency" aria-label="全场总进球概率">
    <span class="${low>50?"likely":""}">0–2 球 <b>${low.toFixed(1)}%</b></span>
    <span class="${low<50?"likely":""}">至少 3 球 <b>${(100-low).toFixed(1)}%</b></span>
  </div>`;
}

function scoreModelLabel(source){
  return source==="pacecal-dc-conditional-shadow-v1"?"PaceCal-DC（独立比分/进球研究）":source==="market-eight-outcome"?"体彩八项进球赔率":source==="legacy-direction-conditioned-dc"?"旧方向约束 DC":"来源待核";
}
function listedGoalDetail(row) {
  const market = (board.goal_fixtures || []).find(item => issueKey(item) === issueKey(row));
  const estimate = market?.estimate || row.analysis;
  if (!estimate?.totals) return "";
  const low = Number(estimate.low);
  const scores = row.analysis?.scores || estimate.scores || [];
  return `<p><b>比分参考 · ${scoreModelLabel(row.analysis?.score_total_source??row.analysis?.score_model??estimate.score_total_source)}</b>　${scores.length ? scores.map(([home, away, p]) => `${home}:${away} · ${p.toFixed(1)}%`).join("　") : "暂无预测"}</p>
    <p><b>进球数分析 · ${scoreModelLabel(estimate.score_total_source??(estimate.source==="market"?"market-eight-outcome":estimate.score_model))}</b>　${estimate.span}–${estimate.span===6?"7+":estimate.span+1} 球 · ${estimate.span_pct}%</p>
    ${goalSplit(low)}
    <div class="goal-chart">${estimate.totals.map((n,i)=>`<div><small>${n}%</small><i style="height:${n*2}px" class="${i===estimate.span||i===estimate.span+1?"best":""}"></i>${i===7?"7+":i}</div>`).join("")}</div>
    ${market?.lottery_pools?.ttg?.prices ? `<div class="goal-prices">${market.lottery_pools.ttg.prices.map((price,i) =>
      `<span><strong>${mixedPickName("ttg",i)}</strong><small>${price.toFixed(2)}</small></span>`).join("")}</div>` : ""}
    ${market?.goal_reason ? `<p>${safeName(market.goal_reason)}</p>` : ""}`;
}

function handicapScenarios(line) {
  const threshold = -line;
  if (threshold > 0) {
    return [
      `主队至少净胜 ${threshold + 1} 球`,
      `主队恰好净胜 ${threshold} 球`,
      threshold === 1 ? "主队踢平或输球" : `主队最多净胜 ${threshold - 1} 球，或踢平、输球`,
    ];
  }
  if (threshold < 0) {
    const cushion = -threshold;
    return [
      cushion === 1 ? "主队赢球或踢平" : `主队赢球、踢平，或最多净负 ${cushion - 1} 球`,
      `主队恰好净负 ${cushion} 球`,
      `主队至少净负 ${cushion + 1} 球`,
    ];
  }
  return ["主队赢球", "两队踢平", "主队输球"];
}

function handicapAnalysis(row, tip) {
  const market = row.lottery_pools?.hhad;
  const raw = tip?.value ?? market?.line ?? row.handicap;
  if (!/^[+-]?\d+$/.test(String(raw ?? ""))) {
    return "<p>暂无确认的让球数，无法判断让胜、让平或让负。</p>";
  }
  const line = Number(raw);
  const scenarios = handicapScenarios(line);
  const names = ["让胜","让平","让负"];
  const odds = market && Number(market.line) === line ? market.prices : [];
  const title = line < 0 ? `主队让 ${-line} 球` : line > 0 ? `主队受让 ${line} 球` : "主队让球数为 0";
  const model = tip ? `<p><b>模型首选 ${names[tip.pick]} · ${tip.prob[tip.pick]}%</b>，比第二方向高 ${tip.gap} 个百分点。</p>`
    : "<p>模型数据待补，暂不给方向。</p>";
  return `<div class="handicap-analysis">
    <p><b>让球分析 · ${title}</b>（常规时间）</p>
    ${model}
    <div class="handicap-outcomes">${scenarios.map((scenario, i) => {
      const price = odds[i];
      return `<div><strong>${names[i]}${tip?.pick === i ? " · 首选" : ""}</strong>
        <span>${scenario}</span>
        <small>模型 ${tip?.prob?.[i] != null ? tip.prob[i] + "%" : "待补"}
        · 体彩赔率 ${price > 1 ? price.toFixed(2) + " · 保本 " + (100/price).toFixed(1) + "%" : "待同步"}</small></div>`;
    }).join("")}</div>
    <p>${safeName(tip ? handicapNotice(row) : row.line_reason || "资料待补")}</p>
  </div>`;
}

function showResults(){
  return !document.getElementById("scoresPage").hidden;
}
function renderGoals(){
  const view = marketKind;
  const atHome=!showResults();
  const scores = view === "scores";
  const line = view === "line";
  const mixed = view === "mixed";
  document.getElementById("combosView").hidden=!mixed;
  document.getElementById("marketCards").hidden=mixed;

  const fixtures=new Map(saleRows().filter(onHome).map(r=>[issueKey(r),r]));
  for(const r of board.goal_fixtures||[])if(onHome(r))fixtures.set(issueKey(r),{...fixtures.get(issueKey(r)),...r});
  if(!mixed&&typeof verifiedSaleFacts==="function")for(const r of verifiedSaleFacts())if(!fixtures.has(issueKey(r)))fixtures.set(issueKey(r),r);
  if(!mixed)for(const r of selectedArchive){
    const lock=savedRow("market_locks",r);
    fixtures.set(issueKey(r),{...r,line_ranked:!!lock?.rank_line,goal_ranked:!!lock?.rank_goal});
  }
  // The three analytical tabs share the current factual schedule, without
  // assigning a model value or lock to a display-only fixture.
  if(!mixed)for(const r of currentPublishedSchedule()){
    if(!fixtures.has(issueKey(r)))fixtures.set(issueKey(r),{...r,schedulePreview:true});
  }
  const all=Array.from(fixtures.values()).sort((a,b)=>issueKey(a).localeCompare(issueKey(b)));
  const day=activeDay;
  if (mixed) {
    const isLive=all.some(r=>issueDate(r)===day);
    mixedDay=day||"";
    renderMixedRecommendations(); return;
  }
  const rankVisible=showRankHistory(day);
  marketOnly.parentElement.hidden = scores;
  marketOnly.disabled=!rankVisible;
  if(!rankVisible)marketOnly.checked=false;
  const root=document.getElementById("goalsList");
  const open=new Set([...root.querySelectorAll("[open]")].map(x=>x.dataset.id));
  const group=all.filter(r=>!day||issueDate(r)===day);
  const ranked=r=>rankVisible && !r.saleFactOnly && !scores && (line?r.line_ranked:r.goal_ranked);
  const visible=group.filter(r=>scores||!marketOnly.checked||ranked(r));
  const dateLabel=day ? `<b>${recordLabel(day)}</b>　` : "";
  document.getElementById("goalCount").innerHTML=`${dateLabel}共 ${group.length} 场${scores ? "" : rankVisible ? `　<b>上榜 ${group.filter(ranked).length} 场</b>` : "　上榜仅展示近15天"}`;
  root.innerHTML=visible.map(r=>{
    const id=view+issueKey(r),a=r.estimate||(!r.goal_reason&&r.analysis),tip=r.line_tip;
    if(r.archived)return `<details class="compact ${ranked(r)?"ranked":""}" data-id="${id}" ${open.has(id)?"open":""}>
      ${compactSummary(r,!scores && ranked(r),briefReview(r,[line?2:scores?4:3],true),atHome?"":r.void?"作废":r.score||"已开赛")}
      <div class="explanation">${briefReview(r,[0,1,2,3,4],true)}</div></details>`;
    const expandable=(summary,details,metric=null,note="综合分")=>`<details class="compact ${ranked(r)?"ranked":""}" data-id="${id}" ${open.has(id)?"open":""}>
      ${compactSummary({...r,confidence:metric,rank_note:note},!scores && ranked(r),summary)}
      <div class="explanation">${details}</div></details>`;
    if(r.saleFactOnly){
      const market=line?"hhad":scores?"crs":"ttg";
      const priced=Array.isArray(r.lottery_pools?.[market]?.prices)&&r.lottery_pools[market].prices.some(p=>typeof p==="number"&&Number.isFinite(p)&&p>1);
      const title=(line?"让球":scores?"比分":"进球数")+" · "+(priced?"报价已读取，模型待更新":"该玩法报价待核验");
      return expandable(safeName(title),verifiedPoolFactDetail(r,market)+"<p>已核对开售名单，未生成独立赛前模型记录。</p>");
    }
    if(r.schedulePreview){
      const expired=typeof expiredMarketReference==="function"?expiredMarketReference(r):null;
      if(expired)return expandable(expired.label,"<p>旧报价不作当前资料展示。</p>");
      const ref=r.schedule_status==="manual_public_schedule"?manualQuoteReference26[r.match_no]:null;
      const title=scores?"比分待更新":line?(ref?"让球 "+(ref.handicap>0?"+":"")+safeName(ref.handicap)+" · 报价已读取":"让球分析待更新"):"进球数分析待更新";
      const prices=line&&ref?'<p>官网历史报价 · 让球 '+safeName(ref.handicap)+' · '+ref.handicap_sp.map(x=>Number(x).toFixed(2)).join(" / ")+'</p>':"";
      return expandable(title,prices+"<p>赛程已读取；暂无真实赛前模型记录。</p>");
    }
    if (scores) {
      const model = r.analysis?.scores ? r.analysis : a?.source === "model" ? a : r.analysis;
      const predictions=(model?.scores || []).slice(0,3);
      const tiles = predictions.map(([home, away, probability], index) =>
        `<span class="score-tile" aria-label="${index === 0 ? "首选比分" : "备选比分"} ${home} 比 ${away}，概率 ${probability.toFixed(1)}%"><b>${home}:${away}</b><span>${probability.toFixed(1)}%</span></span>`
      ).join("");
      const picks=predictions.map(([h,a])=>h+":"+a).join(" / ");
      return expandable(picks?"比分 "+safeName(picks):"暂无比分预测",
        tiles?`<p>${scoreModelLabel(model?.score_total_source??model?.score_model)}</p><div class="score-tiles">${tiles}</div>`:"暂无赛前比分记录");
    }
    if (!line) {
      const estimate = a?.totals ? a : r.analysis;
      const low = Number(estimate?.low);
      const hasEstimate = estimate?.totals && Number.isFinite(low) && low >= 0 && low <= 100;
      return expandable(hasEstimate ? `推荐区间 <b>${estimate.span}–${estimate.span===6?"7+":estimate.span+1} 球</b> · ${estimate.span_pct}%` : "暂无进球数推荐",
        hasEstimate ? listedGoalDetail(r)||goalSplit(low) : safeName(r.goal_reason||"暂无赛前记录"),
        hasEstimate ? estimate.span_pct : null, "区间概率");
    }
    const reason = r.line_reason || "资料待补";
    let choices = safeName(reason);
    if(tip){
      const names=["让胜","让平","让负"],signed=tip.value>0?"+"+tip.value:tip.value;
      choices=`<b>主 ${signed} · ${names[tip.pick]} ${tip.prob[tip.pick]}%</b><span>领先 ${tip.gap} 个百分点</span>`;
    }
    return expandable(choices,handicapAnalysis(r,tip), tip?tip.prob?.[tip.pick]:null, "让球概率");
  }).join("")||(group.length?"当前没有上榜场次":"暂无待开赛场次");
}

let swipeStart=null;
const swipePages={home:"homePage",history:"historyPage",scores:"scoresPage",sim:"simulationPage",beidan:"beidanPage"};
function swipeTargets(){
  const page=document.querySelector(".nav button.active")?.dataset.page;
  const target=document.getElementById(swipePages[page]);
  return [target,...(["history","scores"].includes(page)?[document.getElementById("secondaryCalendarBar")]:[])].filter(Boolean);
}
function releaseSwipe(rebound=false){
  if(!swipeStart)return;
  for(const el of swipeStart.targets){
    el.classList.remove("mp-swipe-drag");
    if(rebound&&swipeStart.horizontal){el.classList.remove("mp-swipe-return");void el.offsetWidth;el.classList.add("mp-swipe-return")}
    else el.style.removeProperty("--mp-drag-x");
  }
  swipeStart=null;
}
document.addEventListener("touchstart",e=>{
  releaseSwipe(false);
  const touch=e.touches[0];
  const target=e.target instanceof Element?e.target:e.target?.parentElement;
  const skip=target?.closest("a,button,input,select,textarea,.nav,.switcher,#custom,.rate-tabs,table,.mixed-table,[contenteditable],dialog,#mobileMotionTest,#previewControls");
  if(skip||e.touches.length!==1||!touch||touch.clientX<18||touch.clientX>innerWidth-18)return;
  swipeStart={x:touch.clientX,y:touch.clientY,targets:swipeTargets(),horizontal:false};
},{passive:true});
document.addEventListener("touchmove",e=>{
  if(!swipeStart||e.touches.length!==1){releaseSwipe(true);return}
  const dx=e.touches[0].clientX-swipeStart.x,dy=e.touches[0].clientY-swipeStart.y;
  if(!swipeStart.horizontal){
    if(Math.abs(dy)>12&&Math.abs(dy)>Math.abs(dx)){releaseSwipe(false);return}
    if(Math.abs(dx)<14||Math.abs(dx)<1.5*Math.abs(dy))return;
    swipeStart.horizontal=true;
  }
  if(e.cancelable)e.preventDefault();
  if(window.MatchPredictMotion?.motionEnabled?.()===false)return;
  const buttons=[...document.querySelectorAll(".nav button")],index=buttons.findIndex(b=>b.classList.contains("active"));
  const hasNext=Boolean(buttons[index-Math.sign(dx)]);
  const drag=Math.max(-80,Math.min(80,dx*(hasNext ? .40 : .15)));
  for(const el of swipeStart.targets){el.classList.remove("mp-page-enter","mp-swipe-return");el.style.setProperty("--mp-drag-x",drag+"px");el.classList.add("mp-swipe-drag")}
},{passive:false});
document.addEventListener("touchcancel",()=>releaseSwipe(true),{passive:true});
document.addEventListener("touchend",e=>{
  if(!swipeStart||!e.changedTouches.length)return;
  const dx=e.changedTouches[0].clientX-swipeStart.x,dy=e.changedTouches[0].clientY-swipeStart.y;
  const direction=swipeStart.horizontal?(window.MatchPredictMotion?.swipeIntent(dx,dy)||0):0;
  const buttons=[...document.querySelectorAll(".nav button")];
  const next=direction?buttons[buttons.findIndex(b=>b.classList.contains("active"))+direction]:null;
  if(!next){releaseSwipe(true);return}
  if(e.cancelable)e.preventDefault();
  releaseSwipe(false);next.dataset.mpSwipe="1";next.click();delete next.dataset.mpSwipe;
},{passive:false});

function showQuota(q){
    document.getElementById("quota").textContent=q?`本轮足球 API ${q.spent+q.results} 次 · 今日脚本已记录 ${q.today??"—"}/7500 · 开球超 3 小时待同步 ${q.overdue??"—"} 场 · 余量 ${q.remaining??"未返回"}${q.limited?" · 已限制采集":""}`:"";
}
function safeName(value){
  const el=document.createElement("span");
  el.textContent=String(value);
  return el.innerHTML;
}
const mixedMarketNames = {had:"胜平负", hhad:"让球胜平负", ttg:"总进球",crs:"比分"};
let mixedScope = "listed";

const strategyNames={
 had1:"方向单选",had2:"方向双选",hhad1:"让球单选",hhad2:"让球双选",ttg1:"进球数单选",ttg2:"进球数区间",
 crs1:"比分首选",crs2:"比分前二",crs3:"比分前三",hafu1:"半全场低赔一项",hafu2:"半全场低赔两项",
 firstDraw:"首选为平",alertDraw:"仅平警 · 选平",skip:"跳过平警",switch:"平警改平",hedge:"平警时首选加平",
 autoAlt:"平警择一",goalAlt:"平警转进球数",scoreAlt:"平警转比分",autoAltOnly:"仅平警 · 择一",goalAltOnly:"仅平警 · 进球数",scoreAltOnly:"仅平警 · 比分",
 both3:"双方进球且分胜负 · 3+ 球",trio1:"三玩法 · 单向",trio2:"三玩法 · 双向",best1:"模型混合单选",best2:"模型混合双选"
};
let longMarket="had";
function strategyMarket(name){
  if(/^had[12]$/.test(name)||["firstDraw","alertDraw","skip","switch","hedge"].includes(name))return "had";
  if(/^hhad/.test(name))return "hhad";
  if(/^ttg/.test(name)||["goalAlt","goalAltOnly","both3"].includes(name))return "ttg";
  if(/^crs/.test(name)||["scoreAlt","scoreAltOnly"].includes(name))return "crs";
  if(/^hafu/.test(name))return "hafu";
  return "mixed";
}
function longMarketMatches(names, filter){
  if(filter==="all")return true;
  const markets=new Set(names.map(strategyMarket));
  return filter==="mixed"?markets.size>1||markets.has("mixed"):markets.size===1&&markets.has(filter);
}
function longReport(){
  const group=board.mixed_replay?.[mixedScope];
  const routes=group?.routes||{};
  const n=Number(document.getElementById("longSize").value);
  const samples=(board.mixed_replay?.long_term?.[mixedScope]||[]).filter(r=>r.names.length===n);
  const rows=new Map(samples.map(r=>[r.names.join("+"),r]));
  const keys=Object.keys(strategyNames).filter(k=>(n>1?!k.startsWith("trio")||n>=3:!k.startsWith("best")&&!k.startsWith("trio")) && longMarketMatches([k],longMarket));
  const render=(names,r)=>{
    const label=[...new Set(names)].map(k=>strategyNames[k]+(new Set(names).size>1&&names.filter(a=>a===k).length>1?" ×"+names.filter(a=>a===k).length:"")).join(" + ");
    const stage=!r?"0 / 100":r.samples<100?r.samples+" / 100":"已观察 "+(r.samples-r.check)+" 场 · 验证 "+r.check+" 场";
    const status=!r?"等待合格赛果":r.samples<100?"观察中":r.check<100?"继续验证":r.check_roi>0&&r.train_roi>0?"两期为正 · 待复核":"未持续盈利";
    return `<details class="trial"><summary><span>${label}<small>${stage} · ${status}</small></span><b>${r?signedMoney(r.net):"—"}<small>${r?.roi!=null?r.roi+"%":"未结算"}</small></b></summary>
    ${r?`<p>命中 ${r.hit} / ${r.done}（${r.done?(100*r.hit/r.done).toFixed(1)+"%":"—"}）${r.loss==null?"":" · 命中未盈利 "+r.loss+" 次"}<br>投入 ${money(r.cost)} · 返奖 ${money(r.gross)}<br>盈利 ${r.positive} / ${r.days} 日 · 最大日回撤 ${money(r.drawdown)}<br>观察期收益率 ${r.train_roi??"—"}% · 验证期收益率 ${r.check_roi==null?"—":r.check_roi+"%"}</p>`:"<p>赛前锁定已记录，等待正式赛果。</p>"}</details>`;
  };
  const extra=samples.filter(r=>new Set(r.names).size>1 && longMarketMatches(r.names,longMarket));
  const pending=group?.fixtures||0;
  document.getElementById("trialRows").innerHTML=
    `<p>已锁定 ${pending} 场赛前记录。正式赛果出来前只显示待结算，不补算历史。</p>`+
    (longMarket==="all"||longMarket==="mixed"?`<p>平警单场累计 · 转进球数 ${routes.ttg||0} · 转比分 ${routes.crs||0} · 无合格选项 ${routes.missing||0}</p>`:"")+
    keys.map(k=>render([k],rows.get(Array(n).fill(k).join("+")))).join("")+
    (extra.length?`<details><summary>其他混合方式 · ${extra.length} 项</summary>${extra.map(r=>render(r.names,r)).join("")}</details>`:"");
}
document.getElementById("longSize").onchange=longReport;
for(const [selector,prop] of [["[data-long-size]","longSize"],["[data-long-market]","longMarket"]]){
  document.querySelectorAll(selector).forEach(button=>button.addEventListener("click",()=>{
    if(prop==="longSize")document.getElementById("longSize").value=button.dataset.longSize;
    else longMarket=button.dataset.longMarket;
    document.querySelectorAll(selector).forEach(item=>{
      item.classList.toggle("active",item===button);
      item.setAttribute("aria-pressed",String(item===button));
    });
    longReport();
  }));
}

function simulationTable(entries) {
  if(!entries.length)return '<p>暂无符合条件的赛前记录</p>';
  const rows=entries.map(r=>{
    const name=r.strategy ? (r.strategy==="trio"?"方向＋进球＋比分":"模型混合") : r.markets.map(m=>mixedMarketNames[m]).join("＋");
    const width=r.width===3?"前三":r.strategy==="trio"?(r.width===1?"方向单选":"方向双选"):(r.width===1?"单选":"双选");
    const rate=r.done?(100*r.hit/r.done).toFixed(1)+"%":"—";
    return `<tr><th scope="row">${r.size===1?"单场":r.size+"串1"} · ${width}<small>${name}${r.skip?" · 跳过平警":""}</small></th>
      <td>${rate}<small>${r.hit}/${r.done} · 待 ${r.count-r.done}</small></td>
      <td>${r.done?signedMoney(r.net):"—"}<small>${r.roi==null?"—":r.roi.toFixed(2)+"%"}</small></td>
      <td>${money(r.cost)}<small>${money(r.gross)}</small></td>
      <td>${r.positive??0}/${r.days??0}<small>${money(r.drawdown||0)}</small></td></tr>`;
  }).join("");
  return `<div class="mixed-table"><table class="sim-record"><thead><tr><th>策略</th><th>命中率<small>命中 / 结算</small></th><th>净盈亏<small>收益率</small></th><th>投入<small>返奖</small></th><th>盈利日 / 结算日<small>最大日回撤</small></th></tr></thead><tbody>${rows}</tbody></table></div>`;
}
function renderAccountReview(){
  const box=document.getElementById("accountReview"),ledger=board.ledger;
  if(!isResearchEpoch(ledger)){box.innerHTML="<p>暂无新周期模拟账本。</p>";return}
  const audited=auditedResearchLedger(ledger);
  const orders=audited.orders;
  const fixtureIds=new Set(orders.flatMap(o=>(o.legs||[]).map(l=>l.api_fixture_id).filter(Boolean).map(String)));
  const pending=orders.filter(o=>o.status==="待结算").reduce((n,o)=>n+(Number(o.stake)||0),0);
  const settled=orders.filter(o=>o.status!=="待结算");
  const safeTotals=audited.totalsOk;
  box.innerHTML=`<h4>新周期独立模拟账本</h4><p>锁定模拟 ${orders.length} 笔 · 独立比赛 ${fixtureIds.size} 场 · 已结算 ${settled.length} 笔</p>`+
    (safeTotals?`<p>初始 ${money(ledger.initial)} · 余额 ${money(ledger.balance)} · 已投入 ${money(ledger.invested)} · 待结算 ${money(pending)} · 返奖 ${money(ledger.payout)}</p>`:"<p>账本合计待核验，原始记录保留。</p>")+
    (orders.length?`<details><summary>查看已锁定模拟记录</summary>${orders.map(o=>`<p>${safeName(o.label||o.id||"锁定组")} · ${safeName(o.status||"待结算")}</p>`).join("")}</details>`:"<p>暂无符合条件赛前观察。</p>");
}
function renderMixedResults() {
  longReport();
  renderAccountReview();
  const report=board.mixed_replay||{},group=report[mixedScope]||{};
  const entries=group.entries||[],selected=group.selected||[];
  document.getElementById("mixedCoverage").textContent =
    `记录 ${group.fixtures||0} 场 · 有可模拟玩法 ${group.priced||0} 场 · 每组 100 元`;
  const section=(title,rows)=>`<details><summary>${title} · ${rows.length} 项</summary>${simulationTable(rows)}</details>`;
  const single=entries.filter(r=>r.size===1);
  const absent=Object.keys(mixedMarketNames).filter(m=>!single.some(r=>r.markets.includes(m))).map(m=>mixedMarketNames[m]);
  document.getElementById("mixedResults").innerHTML=
    '<h4>单场策略</h4>'+simulationTable(single)+
    (absent.length?'<small>'+absent.join("、")+" · 等待赛前预测、单关资格或赔率</small>":"")+
    '<h4>模型选场 · 单独记账</h4>'+simulationTable(selected)+
    '<small>三种玩法混合时，方向选一或两项，进球数选相邻两档，比分选前三。按覆盖概率乘积选不同比赛，每日每种方案锁定一组。</small>'+
    [2,3,4,5].map(n=>section(n+" 串 1 · 全部组合",entries.filter(r=>r.size===n))).join("");
  const refs=report.reference||[];
  document.getElementById("directionReference").innerHTML=refs.length?
    '<h3>七维方向 · 历史参考试算</h3><p>近 15 日有时间戳和赔率的样本，未核实单关与过关资格。按同日采集、开赛前可同时观察的场次组合。跳过平警仅作对照，不改变推荐。</p>'+
    simulationTable(refs.filter(r=>r.size===1))+
    section("方向组合参考",refs.filter(r=>r.size>1))+
    '<small>同一场会进入多组，样本相互关联。盈利日和回撤按日末已结算盈亏计算，历史盈利不代表稳定收益。</small>':
    "<p>方向参考样本尚未形成，不补算历史。</p>";
}
function mixedPickName(market, index) {
  if (market === "ttg") return index===7?"7+ 球":index+" 球";
  return (market==="hhad"?["让胜","让平","让负"]:["主胜","平","客胜"])[index];
}

const mixedBuilderMarkets = {had:"方向",hhad:"让球",hafu:"半全场",ttg:"进球数",crs:"比分"};
const mixedScores = [];
for(let h=0;h<=5;h++) for(let a=0;a<=5;a++){
  if(h===a ? h<=3 : Math.min(h,a)<=2) mixedScores.push(h+":"+a);
}
mixedScores.push("胜其他","平其他","负其他");
const mixedLabels = {
  had:["主胜","平","客胜"], hhad:["让胜","让平","让负"],
  hafu:["胜/胜","胜/平","胜/负","平/胜","平/平","平/负","负/胜","负/平","负/负"],
  ttg:Array.from({length:8},(_,i)=>mixedPickName("ttg",i)), crs:mixedScores
};
const mixedBuilder=document.getElementById("mixedBuilder");
const mixedSlip=new Map();
let mixedEditing=false, mixedSlate=[], mixedFilter="", mixedMultiple=50;
function mixedOptions(r,m){
  const pool=r.lottery_pools?.[m];
  const line=pool?.line??r.handicap;
  return mixedLabels[m].map((label,i)=>{
    let price=pool?.prices?.[pool.labels ? pool.labels.indexOf(label) : i];
    if(!pool && (m==="had"||m==="hhad")){
      const key=(m==="had"?"":"handicap_")+["home","draw","away"][i];
      if(m==="had"||Number(line)===Number(r.handicap)) price=r.odds?.[key];
    }
    const blocked=pool?.combo!==true && r.combo_allowed!==true || pool?.combo===false || (m==="hhad" && (line==null||line==="")) ||
      (r.replay && m==="hafu" && !/^\d+:\d+$/.test(r.half||""));
    return {label,price:!blocked && Number.isFinite(price)&&price>1?price:null,blocked};
  });
}
function mixedActual(r,m){
  const [h,a]=r.score.split(":").map(Number);
  const result=d=>d>0?0:d===0?1:2;
  if(m==="ttg")return Math.min(7,h+a);
  if(m==="crs"){
    const exact=mixedScores.indexOf(r.score);
    return exact<0?mixedScores.length-3+result(h-a):exact;
  }
  if(m==="hafu"){
    if(!/^\d+:\d+$/.test(r.half||""))return null;
    const [x,y]=r.half.split(":").map(Number);
    return 3*result(x-y)+result(h-a);
  }
  const line=m==="hhad"?(r.lottery_pools?.hhad?.line??r.handicap):0;
  if(line==null||!Number.isFinite(Number(line)))return null;
  return result(h-a+Number(line));
}
function mixedGrid(r,m,leg){
  const line=r.lottery_pools?.hhad?.line??r.handicap;
  const dir=m==="had"||m==="hhad";
  const buttons=mixedOptions(r,m).map(({label,price,blocked},i)=>{
    const active=leg.m===m && leg.picks.includes(i);
    const limit=dir && leg.m===m && leg.picks.length===2 && !active;
    return `<button type="button" data-play="${m}" data-choice="${i}" aria-pressed="${active}" ${blocked||limit?"disabled":""}>${rankCorner(r,m,i)}${label}<small>${price?.toFixed(2)??"—"}</small></button>`;
  });
  const tag=m==="had"?"0":line==null?"—":Number(line)>0?"+"+Number(line):line;
  return `<div class="slip-grid ${m}">${dir?`<span>[${safeName(tag)}]</span>`:""}${buttons.join("")}</div>`;
}
function mixedRow(r,index){
  const leg=mixedSlip.get(issueKey(r));
  const meta=`<span class="slip-meta">${Object.values(r.lottery_pools||{}).some(p=>p.snapshot)?"赛前快照 · ":""}${safeName(r.match_no)}<small>${safeName(r.kickoff.slice(5))}</small></span>`;
  const teams=`<b>${safeName(r.home)} <em>${r.replay&&showResults()?r.score:"VS"}</em> ${safeName(r.away)}</b>`;
  if(!mixedEditing)return `<button class="slip-row" data-game="${index}" aria-pressed="${!!leg}" ${!leg&&mixedSlip.size>=5?"disabled":""}>
    <span>${leg?"☑":"☐"}</span>${meta}${teams}<small>${safeName(r.league||"")}</small></button>`;
  if(!leg)return "";
  const extra=["hafu","ttg","crs"].map(m=>`<h4>${mixedBuilderMarkets[m]}</h4>${mixedGrid(r,m,leg)}`).join("");
  return `<article class="slip-match" data-match-index="${index}">
    <div class="slip-table"><small>${safeName(r.league||"")}</small>${teams}${meta}
    <div>${mixedGrid(r,"had",leg)}${mixedGrid(r,"hhad",leg)}</div></div>
    <div class="slip-bar"><small>${leg.picks.length?mixedBuilderMarkets[leg.m]+" · "+leg.picks.map(i=>mixedLabels[leg.m][i]).join(" / "):"待选"}</small>
    <button data-more="${index}" aria-expanded="${leg.open}">${leg.open?"收起 ▴":"更多游戏 ▾"}</button></div>
    ${leg.open?extra:""}</article>`;
}
function mixedQuote(){
  const legs=[];
  for(const r of mixedSlate){
    const leg=mixedSlip.get(issueKey(r));
    if(!leg?.picks.length)continue;
    const options=mixedOptions(r,leg.m);
    if(leg.picks.some(i=>options[i].blocked))continue;
    const actual=r.replay?mixedActual(r,leg.m):null;
    legs.push({home:r.home,away:r.away,kickoff:r.kickoff,market:leg.m,line:r.lottery_pools?.hhad?.line??r.handicap,
      winningPrice:options[actual]?.price,names:leg.picks.map(i=>options[i].label),prices:leg.picks.map(i=>options[i].price),
      hit:r.replay&&actual!==null?leg.picks.includes(actual):null,score:r.score,match_no:r.match_no});
  }
  const out=document.getElementById("mixedQuote");
  if(mixedSlip.size>4 && [...mixedSlip.values()].some(l=>["crs","hafu"].includes(l.m))){
    out.textContent="比分和半全场最多 4 关，请更换玩法或减少场次。";return;
  }
  if(legs.length!==mixedSlip.size || legs.length<2){
    out.textContent="已选玩法 "+legs.length+" / "+mixedSlip.size+" 场";
    return;
  }
  const count=legs.reduce((n,leg)=>n*leg.names.length,1);
  const missing=legs.some(leg=>leg.prices.includes(null));
  let text=legs.length+" 串 1 · "+count+" 注 · 模拟投入 "+money(count*2*mixedMultiple);
  if(!missing && legs[0].hit!==null){
    const gross=legs.every(l=>l.hit)?oneBetPrize(legs.map(l=>l.winningPrice),mixedMultiple):0;
    text+=" · 模拟返奖 "+money(gross)+" · 盈亏 "+money(gross-count*2*mixedMultiple);
  }else if(!missing){
    out.innerHTML=`<div class="ticket-output">${quoteOutput(legs,mixedMultiple,false)}</div>`;

    return;
  }else text+=" · 缺赔率，暂不算返奖";
  out.textContent=text;
  if(legs[0].hit!==null && !missing){
    out.insertAdjacentHTML("beforeend",storeButton(legs,mixedMultiple,true));
  }
}
function renderMixedBuilder(){
  const day=mixedDay;
  if(day!==mixedFilter){mixedSlip.clear();mixedEditing=false;mixedFilter=day}
  const live=new Map(saleRows().filter(openListed).map(r=>[issueKey(r),r]));
  for(const r of board.goal_fixtures||[])if(openListed(r))live.set(issueKey(r),{...live.get(issueKey(r)),...r});
  const replay=false;
  mixedSlate=[...live.values()].filter(r=>!day||issueDate(r)===day)
    .sort((a,b)=>issueKey(a).localeCompare(issueKey(b)));
  for(const [key,leg] of mixedSlip){
    if(!mixedSlate.some(r=>issueKey(r)===key && r.home===leg.home && r.away===leg.away && r.kickoff===leg.kickoff)){
      mixedSlip.delete(key);mixedEditing=false;
    }
  }
  const n=mixedSlip.size;
  if(replay && !mixedSlate.length){mixedBuilder.innerHTML="本期暂无已结算的可选比赛";return}
  mixedBuilder.innerHTML=`<div class="slip-bar"><b>${replay?"历史复盘 · ":""}${mixedEditing?"② 选择玩法":"① 选择比赛"}</b>
    <button data-action="clear">清空</button></div>
    <div>${mixedSlate.map(mixedRow).join("")||"暂无可选比赛"}</div>
    <div class="slip-bar slip-controls">${mixedEditing?`<button data-action="back">‹ 重选比赛</button>
    <label>倍数 <input id="mixedTimes" type="number" min="1" max="999" value="${mixedMultiple}"></label>`:`<span>已选 ${n} 场 · 选 2–5 场</span>
    <button data-action="next" ${n<2?"disabled":""}>下一步 · 选择玩法</button>`}</div>
    ${mixedEditing?`<div id="mixedQuote" role="status"></div><small>每场限一种玩法，方向最多两项。按采集赔率模拟，— 表示缺赔率。</small>`:""}`;
  if(mixedEditing)mixedQuote();

}
mixedBuilder.addEventListener("input",e=>{
  if(e.target.id!=="mixedTimes")return;
  mixedMultiple=Math.max(1,Math.min(999,Math.floor(Number(e.target.value)||1)));
  mixedQuote();
});
mixedBuilder.addEventListener("change",e=>{if(e.target.id==="mixedTimes")e.target.value=mixedMultiple});
mixedBuilder.addEventListener("click",e=>{
  const button=e.target.closest("button");
  if(!button||button.disabled||button.hasAttribute("data-store"))return;
  const d=button.dataset;
  if(d.action==="next" && mixedSlip.size>=2)mixedEditing=true;
  if(d.action==="back")mixedEditing=false;
  if(d.action==="clear"){mixedSlip.clear();mixedEditing=false;mixedMultiple=50}
  if(d.game!=null){
    const r=mixedSlate[d.game], key=issueKey(r);
    if(mixedSlip.has(key))mixedSlip.delete(key);
    else if(mixedSlip.size<5)mixedSlip.set(key,{home:r.home,away:r.away,kickoff:r.kickoff,m:"",picks:[],open:false});
  }
  const index=button.closest("[data-match-index]")?.dataset.matchIndex;
  if(index!=null){
    const leg=mixedSlip.get(issueKey(mixedSlate[index]));
    if(d.more!=null)leg.open=!leg.open;
    if(d.play){
      if(leg.m!==d.play){leg.m=d.play;leg.picks=[]}
      const i=Number(d.choice);
      if(leg.picks.includes(i))leg.picks=leg.picks.filter(x=>x!==i);
      else if(!["had","hhad"].includes(leg.m)||leg.picks.length<2)leg.picks.push(i);
    }
  }
  renderMixedRecommendations();
  if(d.action)mixedBuilder.scrollIntoView({block:"start"});
  const target=d.play?`[data-match-index="${index}"] [data-play="${d.play}"][data-choice="${d.choice}"]`:d.more!=null?`[data-more="${index}"]`:d.game!=null?`[data-game="${d.game}"]`:null;
  if(target)mixedBuilder.querySelector(target)?.focus({preventScroll:true});
});

const ticketMultiples=new Map();
const storeSlip=document.getElementById("storeSlip");
const storeDetail=document.getElementById("storeDetail");
const copySlip=document.getElementById("copySlip");
const saveSlipImage=document.getElementById("saveSlipImage");
const shareSlipImage=document.getElementById("shareSlipImage");
function ticketLeg(leg){
  const {market,line,picks,match_no,kickoff,home,away}=leg;
  const names=picks.map(i=>leg.labels?.[i]??mixedLabels[market]?.[i]);
  const prices=picks.map(i=>leg.prices?.[i]);
  const result=savedRow("draws",leg);
  const finished=!result?.void && /^\d+:\d+$/.test(result?.score);
  const actual=finished?mixedActual({...result,lottery_pools:{},handicap:line},market):null;
  const settled=finished&&actual!==null;
  const hitIndex=!settled?-1:market==="crs"?names.indexOf(mixedLabels.crs[actual]):picks.indexOf(actual);
  return {market,line,match_no,kickoff,home,away,names,prices,score:result?.score,voided:result?.void,settled,hitIndex};
}
function ticketMarket(leg){
  return (mixedMarketNames[leg.market]||mixedBuilderMarkets[leg.market])+(leg.market==="hhad"?" ("+(Number(leg.line)>0?"+":"")+leg.line+")":"");
}
function ticketOptions(leg){
  return leg.names.map((name,i)=>name+" ("+(leg.prices[i]>1?Number(leg.prices[i]).toFixed(2):"—")+")").join(" / ");
}
function canPreview(legs){
  const current=new Map(saleRows().map(r=>[comboKey(r),r]));
  for(const r of board.goal_fixtures||[])current.set(comboKey(r),{...current.get(comboKey(r)),...r});
  return legs.every(l=>{
    const row=current.get(comboKey(l));
    const pool=row?.lottery_pools?.[l.market];
    return row && beijingParts(l.kickoff) && onHome(row) && !l.voided && !l.score && pool?.combo!==false && !(l.market==="hhad" && row.line_open===false) &&
      (l.market!=="hhad" || Number(pool?.line??row.handicap??row.line)===Number(l.line));
  });
}
function storePayload(legs,multiple,past=false){
  return encodeURIComponent(JSON.stringify({legs,multiple,past}));
}
function validSlipPreview(legs,multiple,past){
  if(!Array.isArray(legs)||legs.length<2||legs.length>5||
    !Number.isSafeInteger(multiple)||multiple<1||multiple>999||
    legs.some(l=>!Array.isArray(l.names)||!l.names.length||!Array.isArray(l.prices)||
      l.names.length!==l.prices.length||l.names.some(x=>!x)||
      l.prices.some(x=>!Number.isFinite(x)||x<=1)||
      (l.market==="hhad"&&!/^[+-]?\d+$/.test(l.line)))||
    (legs.length>4&&legs.some(l=>["crs","hafu"].includes(l.market))))return false;
  // Historical records can only produce a review slip, never a live ticket.
  return past?legs.every(l=>!l.voided && /^\d+:\d+$/.test(l.score||"")):canPreview(legs);
}
function storeButton(legs,multiple,past=false){
  if(!validSlipPreview(legs,multiple,past))return past?"历史核对单需完整赛果及赔率":"请核对场次和开售状态";
  return `<div class="ticket-preview-action"><button type="button" data-store="${storePayload(legs,multiple,past)}">一键出票</button><small>${past?"历史复盘核对 · 不可实际出票":"仅生成模拟核对单 · 不实际出票、不扣余额"}</small></div>`;
}
function quoteOutput(legs,multiple,past){
  if(!Number.isInteger(multiple)||multiple<1||multiple>999)return "请输入 1–999 的整数倍数";
  if(legs.some(l=>!l.names.length || l.names.some(x=>!x) || l.prices.some(x=>!Number.isFinite(x)||x<=1) ||
    (l.market==="hhad" && !/^[+-]?\d+$/.test(l.line))))return "选项或赔率不完整，暂无法试算";
  if(legs.length>4 && legs.some(l=>["crs","hafu"].includes(l.market)))return "比分和半全场最多 4 关";
  const q=quoteLegs(legs,multiple);
  const range=(a,b,fmt)=>fmt(a)+(fmt(a)===fmt(b)?"":" ～ "+fmt(b));
  const line=(key,value)=>`<div><span>${key}</span><b>${value}</b></div>`;
  let result="";
  if(past){
    const hits=legs.filter(l=>l.hitIndex>=0).length;
    if(legs.some(l=>l.voided))result="有作废场次，暂不结算";
    else if(legs.some(l=>!l.settled))result="等待完整赛果";
    else{
      const gross=hits===legs.length?oneBetPrize(legs.map(l=>l.prices[l.hitIndex]),multiple):0;
      result=`模拟返奖 ${money(gross)}　净盈亏 ${signedMoney(gross-q.cost)}`;
    }
  }
  return line("总赔率",range(q.minOdds,q.maxOdds,priceText))+
    line(q.count+" 注 × 2 元 × "+multiple+" 倍","投入 "+money(q.cost))+
    line("命中返奖",range(q.lowest,q.highest,money))+
    line("命中净盈亏",range(q.lowest-q.cost,q.highest-q.cost,signedMoney))+
    (past?`<p>${result}</p>`:line("整组未中",signedMoney(-q.cost))+
      storeButton(legs,multiple));
}
const expandedReplayPanels=new Set();
document.addEventListener("toggle",e=>{
  const el=e.target;
  if(!(el instanceof HTMLElement) || !el.matches(".replay-detail"))return;
  const key=el.dataset.replayKey;
  if(el.open)expandedReplayPanels.add(key);
  else expandedReplayPanels.delete(key);
},true);
function ticketPanel(legs,past,key,initial=50){
  const multiple=ticketMultiples.get(key)??initial;
  const encoded=encodeURIComponent(JSON.stringify({legs,past,key}));
  const detail=`<label>${past?"模拟倍数":"组合试算"}<span><input aria-label="组合倍数" type="number" inputmode="numeric" min="1" max="999" value="${multiple}"> 倍</span></label>
    <div class="ticket-output" aria-live="polite">${quoteOutput(legs,multiple,past)}</div>`;
  if(!past)return `<section class="ticket-panel" data-ticket="${encoded}">${detail}</section>`;
  const escapedKey=encodeURIComponent(key);
  const status="";
  return `<details class="ticket-panel replay-detail detail-fold" data-ticket="${encoded}" data-replay-key="${escapedKey}" ${expandedReplayPanels.has(escapedKey)?"open":""}>
    <summary>赛前赔率 · 模拟复盘${status?` <small>${status}</small>`:""}</summary>${detail}<div class="historic-ticket-receipt">${storeButton(legs,multiple,true)}</div></details>`;
}
document.addEventListener("input",e=>{
  const panel=e.target.closest(".ticket-panel");
  if(!panel)return;
  const {legs,past,key}=JSON.parse(decodeURIComponent(panel.dataset.ticket));
  const multiple=e.target.valueAsNumber;
  if(e.target.validity.valid && multiple>0)ticketMultiples.set(key,multiple);
  panel.querySelector(".ticket-output").innerHTML=quoteOutput(legs,multiple,past);
  const receipt=panel.querySelector(".historic-ticket-receipt");
  if(past&&receipt)receipt.innerHTML=storeButton(legs,multiple,true);
});
document.addEventListener("click",e=>{
  const button=e.target.closest("[data-store]");
  if(!button)return;
  const {legs,multiple,past=false}=JSON.parse(decodeURIComponent(button.dataset.store));
  if(!validSlipPreview(legs,multiple,past)){showToast("场次、选项或赔率需重新核对");return}
  const q=quoteLegs(legs,multiple);
  if(q.lowest==null)return;
  const selectionText=l=>l.names.map((name,i)=>{
    const label=l.market==="hhad"?"让球"+String(name).replace(/^让/,""):name;
    return label+" ("+Number(l.prices[i]).toFixed(2)+")";
  }).join("、");
  const lines=legs.map(l=>({
    teams:l.match_no+"　"+l.home+" VS "+l.away,
    market:ticketMarket(l),
    choices:selectionText(l),
  }));
  const pass="过关方式："+legs.length+"关";
  const sub=legs.length+"串1";
  storeDetail.innerHTML=`<header><span>${pass}</span><small>${sub}</small></header>`+
    lines.map(l=>`<section><b>${safeName(l.teams)}</b>
      <small>${safeName(l.market)}</small><div class="store-choice">${safeName(l.choices)}</div></section>`).join("");
  copySlip.textContent="复制清单";
  resetSlipImage();
  storeSlip.showModal();
  generateSlipImage(pass,sub,lines,issueDate(legs[0]));
});
copySlip.onclick=async()=>{
  try{await navigator.clipboard.writeText("出票参考单\n"+storeDetail.innerText);copySlip.textContent="已复制"}
  catch{copySlip.textContent="请长按清单复制或截图"}
};

// Generate a self-contained reference picture, not a real lottery ticket.
let slipImageURL="",slipImageFile=null,slipImageGeneration=0;
function resetSlipImage(){
  slipImageGeneration++;
  if(slipImageURL)URL.revokeObjectURL(slipImageURL);
  slipImageURL="";slipImageFile=null;
  saveSlipImage.removeAttribute("href");saveSlipImage.removeAttribute("download");
  saveSlipImage.setAttribute("aria-disabled","true");
  saveSlipImage.textContent="生成图片中…";
  shareSlipImage.disabled=true;shareSlipImage.textContent="分享图片";
}
storeSlip.addEventListener("close",resetSlipImage);
function slipWrap(ctx,text,maxWidth){
  const result=[];let row="";
  for(const c of Array.from(String(text))){
    if(row&&ctx.measureText(row+c).width>maxWidth){result.push(row);row=c;}
    else row+=c;
  }
  if(row)result.push(row);
  return result.length?result:[""];
}
async function generateSlipImage(pass,sub,lines,date){
  const generation=slipImageGeneration;
  try{
    const theme=getComputedStyle(document.documentElement);
    const color=(name,fallback)=>theme.getPropertyValue(name).trim()||fallback;
    const palette={bg:color("--bg","#161923"),panel:color("--panel","#232733"),tile:color("--tile","#2b303c"),white:color("--white","#fff"),muted:color("--muted","#b9bfcc"),gold:color("--gold","#ffcc69"),line:color("--line","#4d5362")};
    const family=getComputedStyle(storeSlip).fontFamily||"system-ui";
    const W=360,pad=16,inner=W-2*pad;
    const canvas=document.createElement("canvas");
    const ctx=canvas.getContext("2d");
    if(!ctx)throw Error("canvas unavailable");
    const font=(weight,size)=>weight+" "+size+"px "+family;
    const wrapped=lines.map(l=>{
      ctx.font=font(650,13);const teams=slipWrap(ctx,l.teams,inner-14);
      ctx.font=font(400,11);const market=slipWrap(ctx,l.market,inner-14);
      ctx.font=font(650,13);const choices=slipWrap(ctx,l.choices,inner-14);
      return {teams,market,choices,height:16+teams.length*18+market.length*15+choices.length*18};
    });
    const H=99+wrapped.reduce((sum,r)=>sum+r.height,0)+28;
    const scale=Math.min(2,7200/H);
    canvas.width=Math.ceil(W*scale);canvas.height=Math.ceil(H*scale);
    ctx.scale(scale,scale);
    ctx.fillStyle=palette.bg;ctx.fillRect(0,0,W,H);
    ctx.fillStyle=palette.panel;ctx.beginPath();ctx.roundRect(5,5,W-10,H-10,12);ctx.fill();
    ctx.strokeStyle=palette.line;ctx.lineWidth=1;ctx.stroke();
    const write=(value,x,y,size,weight,c,align="center")=>{
      ctx.textAlign=align;ctx.textBaseline="top";ctx.font=font(weight,size);ctx.fillStyle=c;ctx.fillText(value,x,y);
    };
    write("出票参考单",pad,16,16,650,palette.white,"left");
    ctx.fillStyle=palette.tile;ctx.beginPath();ctx.roundRect(pad,42,inner,47,8);ctx.fill();
    write(pass,W/2,49,15,650,palette.white);
    write(sub,W/2,69,11,500,palette.muted);
    let y=99;
    wrapped.forEach((r,i)=>{
      if(i>0){ctx.strokeStyle=palette.line;ctx.beginPath();ctx.moveTo(pad,y);ctx.lineTo(W-pad,y);ctx.stroke()}
      y+=8;
      for(const line of r.teams){write(line,W/2,y,13,650,palette.white);y+=18}
      for(const line of r.market){write(line,W/2,y,11,400,palette.muted);y+=15}
      for(const line of r.choices){write(line,W/2,y,13,650,palette.gold);y+=18}
      y+=8;
    });
    write(date?"编号日 "+date:"赔率参考",W/2,H-20,10,450,palette.muted);
    const png=await new Promise(resolve=>canvas.toBlob(resolve,"image/png"));
    canvas.width=canvas.height=1;
    if(generation!==slipImageGeneration)return;
    if(!png)throw Error("image unavailable");
    slipImageFile=new File([png],(date||"组合")+"-出票参考单.png",{type:"image/png"});
    slipImageURL=URL.createObjectURL(png);
    saveSlipImage.href=slipImageURL;saveSlipImage.download=slipImageFile.name;
    saveSlipImage.removeAttribute("aria-disabled");saveSlipImage.textContent="一键保存";
    shareSlipImage.disabled=false;
  }catch{
    if(generation!==slipImageGeneration)return;
    saveSlipImage.textContent="图片生成失败，可截图";
  }
}
let slipDownloadFallback=false;
saveSlipImage.addEventListener("click",async e=>{
  if(slipDownloadFallback)return;
  const mobile=matchMedia("(pointer: coarse)").matches;
  if(!slipImageFile||!mobile||!navigator.canShare?.({files:[slipImageFile]}))return;
  e.preventDefault();
  try{
    await navigator.share({files:[slipImageFile],title:"出票参考单"});
  }catch(error){
    if(error.name==="AbortError"){return}
    slipDownloadFallback=true;
    saveSlipImage.click();
    slipDownloadFallback=false;
  }
});
shareSlipImage.onclick=async()=>{
  if(!slipImageFile)return;
  if(navigator.canShare?.({files:[slipImageFile]})){
    try{await navigator.share({files:[slipImageFile],title:"出票参考单"});return}
    catch(error){if(error.name==="AbortError")return}
  }
  // Desktop clients without file-sharing support can save and then share the same PNG.
  slipDownloadFallback=true;saveSlipImage.click();slipDownloadFallback=false;shareSlipImage.textContent="图片已准备，可转发";
};

function recommendationCard(ticket,past=false){
  const legs=ticket.legs.map(ticketLeg);
  const rows=legs.map((leg,i)=>{
    const probability=ticket.legs[i].prob.reduce((total,p)=>total+p,0).toFixed(1);
    return `<div class="mixed-leg"><b>${safeName(leg.home)} vs ${safeName(leg.away)}</b>
      <small>${safeName(ticketMarket(leg))} · ${safeName(ticketOptions(leg))} · 模型 ${probability}%</small></div>`;
  }).join("");
  const key=[ticket.day,ticket.scope,ticket.strategy,ticket.size,ticket.width,...legs.map(l=>l.match_no+l.market+l.names)].join("|");
  return `<article class="mixed-ticket"><div class="linehead"><b>${ticket.day} · ${ticket.scope==="listed"?"上榜":"全场"} · ${ticket.strategy==="trio"?"三种玩法":"混合"} ${ticket.size} 串 1 · ${ticket.width===1?"单向":"双向"}</b><strong>组合分 ${ticket.score.toFixed(1)}</strong></div>
    ${rows}${ticketPanel(legs,past,key)}</article>`;
}
function showScoredCombos(){
  const body=document.getElementById("paperComboBody");
  if(!body || body.querySelector(".paper-combo-candidate"))return;
  const tickets=(board.mixed_recommendations||[]).filter(row=>researchTicket(row)&&(!activeDay||row.day===activeDay)&&row.legs.every(leg=>Date.parse(String(leg.kickoff||"").replace(" ","T")+"+08:00")>Date.now()))
    .sort((a,b)=>(b.score||0)-(a.score||0)).slice(0,4);
  if(!tickets.length)return;
  const cards=tickets.map(ticket=>{
      const legs=ticket.legs.map(ticketLeg);
      const key=["home",ticket.day,ticket.scope,ticket.strategy,ticket.size,ticket.width,...legs.map(l=>l.match_no+l.market+l.names)].join("|");
      return `<details class="paper-combo-candidate paper-combo-featured paper-combo-compact"><summary><div class="paper-compact-main"><div class="paper-combo-group-title"><strong>${ticket.size}串1 · ${ticket.scope==="listed"?"上榜":"全场"}</strong><small class="paper-feature-badge">组合分 ${Number(ticket.score).toFixed(1)}</small></div><div class="paper-compact-legs">${legs.map(leg=>`<div class="paper-compact-leg"><b class="paper-compact-teams">${safeName(leg.home)} vs ${safeName(leg.away)}</b></div>`).join("")}</div></div><i class="paper-compact-chevron">›</i></summary><div class="paper-compact-detail">${legs.map(leg=>`<div class="paper-combo-leg"><div><b>${safeName(leg.home)} vs ${safeName(leg.away)}</b><small>${safeName(leg.match_no)} · ${safeName(ticketMarket(leg))}</small></div><span>${safeName(ticketOptions(leg))}</span></div>`).join("")}${ticketPanel(legs,false,key)}</div></details>`;
    });
  body.insertAdjacentHTML("beforeend",`<div class="paper-combo-status"><small>稳定性筛选暂无合格组。下面是已锁定的模型组合，并保留组合分。</small></div>`+
    cards[0]+(cards.length>1?`<details class="paper-combo-others"><summary>其他观察组合 <small>${cards.length-1} 组</small></summary>${cards.slice(1).join("")}</details>`:""));
}
function renderMixedRecommendations() {
  renderMixedBuilder();
  const size=Math.max(2,mixedSlip.size);
  const root=document.getElementById("mixedSuggestions");
  const past=false;
  const day=mixedDay;
  const tickets=(board.mixed_recommendations||[]).filter(row=>
    (!mixedSlip.size || row.size===size) && (!day || row.day===day) && row.legs.every(leg=>Date.parse(String(leg.kickoff||"").replace(" ","T")+"+08:00")>Date.now()));
  if(root.dataset.day!==mixedDay)root.parentElement.open=true;
  root.dataset.day=mixedDay;
  root.previousElementSibling.textContent=past?"原模型 · 组合复盘":"原模型组合 · 参考";
  root.innerHTML=tickets.filter(researchTicket).map(ticket=>recommendationCard(ticket)).join("") || "<p>暂无符合条件赛前观察</p>";
}

document.querySelectorAll("[data-mixed-scope]").forEach(button=>button.addEventListener("click",()=>{
  mixedScope=button.dataset.mixedScope;
  document.querySelectorAll("[data-mixed-scope]").forEach(item=>{
    const active=item===button;
    item.classList.toggle("active",active);
    item.setAttribute("aria-pressed",String(active));
  });
  renderMixedResults();
}));
function openAccountLink(){
  if(location.hash==="#poster"){
    document.querySelector('.nav button[data-page="history"]').click();
    showDailyPoster(true);
  }
  if(["#scores","#totals"].includes(location.hash)){
    document.querySelector('.nav button[data-page="scores"]').click();
    if(location.hash==="#totals")document.querySelector('[data-unified-view="totals"]').click();
  }
  if(location.hash==="#paperComboPanel"){
    document.querySelector('.nav button[data-page="home"]').click();
    requestAnimationFrame(()=>document.getElementById("paperComboPanel")?.scrollIntoView({block:"start"}));
  }
  if(["#mixed","#combos"].includes(location.hash)){
    document.querySelector('.nav button[data-page="home"]').click();
    openAnalysis("mixed");
    document.getElementById("ordinaryCombo").open=location.hash==="#combos";
    document.getElementById("mixedRecommendations").open=location.hash==="#mixed";
  }
  if(location.hash==="#review")document.querySelector('.nav button[data-page="history"]').click();
  if(location.hash==="#stats"){
    document.querySelector('.nav button[data-page="history"]').click();
    document.getElementById("rateDashboard").scrollIntoView({block:"start"});
  }
  if(location.hash==="#simulation")document.querySelector('.nav button[data-page="sim"]').click();
}
window.addEventListener("hashchange",()=>{
  openAccountLink();
  if(board.mixed_replay)renderMixedResults();
});

const posterDialog=document.getElementById("reviewPoster");
const reviewImage=document.getElementById("reviewImage");
const savePoster=document.getElementById("savePoster");
const sharePoster=document.getElementById("sharePoster");
let reviewURL="",reviewFile=null;
function resetPoster(){
  if(reviewURL)URL.revokeObjectURL(reviewURL);
  reviewURL="";
  reviewFile=null;
  reviewImage.removeAttribute("src");
  savePoster.removeAttribute("href");
  sharePoster.hidden=true;
  sharePoster.textContent='分享海报';
}
posterDialog.addEventListener("close",resetPoster);
document.getElementById("showReviewPoster").onclick=()=>showDailyPoster(false);
async function showDailyPoster(latest){
  const history=storedHistory||{};
  const day=latest?latestReviewDay(history):resultDate;
  if(!withinReviewDays(day,5)){showToast("复盘海报仅保留近5天");return}
  const cached=history.daily_posters?.[day];
  if(!completedReview(day,history)&&!savedReviewPoster(day,history)){showToast("全部赛果确认后生成每日海报");return}
  const theme=document.documentElement.dataset.theme||"amber";
  const poster=cached?.day===day && cached.source ? cached : dailyPoster(day,history,theme);
  if(!poster){showToast("该日暂无完场赛果");return}
  resetPoster();
  const filename=day+"-赛事复盘";
  document.getElementById("posterHeading").textContent=day+" · 赛事复盘";
  reviewImage.alt=day+" 赛前推荐与完场赛果";
  const svgURL=URL.createObjectURL(new Blob([poster.source],{type:"image/svg+xml;charset=utf-8"}));
  reviewURL=svgURL;
  reviewImage.src=svgURL;
  savePoster.textContent="生成中…";
  posterDialog.showModal();
  reviewImage.parentElement.scrollTop=0;
  try{
    await reviewImage.decode();
    if(reviewURL!==svgURL)return;
    // Limit memory usage on iOS for unusually busy match days.
    const scale=Math.min(1,15000/poster.height,Math.sqrt(13500000/(1080*poster.height)));
    const canvas=document.createElement("canvas");
    canvas.width=Math.floor(1080*scale);
    canvas.height=Math.floor(poster.height*scale);
    canvas.getContext("2d").drawImage(reviewImage,0,0,canvas.width,canvas.height);
    const png=await new Promise(resolve=>canvas.toBlob(resolve,"image/png"));
    canvas.width=canvas.height=1;
    if(reviewURL!==svgURL)return;
    if(!png)throw new Error("PNG unavailable");
    const file=new File([png],filename+".png",{type:"image/png"});
    const shareable=navigator.canShare?.({files:[file]});
    reviewFile=file;
    reviewURL=URL.createObjectURL(png);
    reviewImage.src=reviewURL;
    URL.revokeObjectURL(svgURL);
    savePoster.download=file.name;
    savePoster.href=reviewURL;
    savePoster.textContent="保存长图";
    sharePoster.hidden=!shareable;
  }catch{
    if(reviewURL!==svgURL)return;
    savePoster.href=svgURL;
    savePoster.download=filename+".svg";
    savePoster.textContent="保存 SVG 原图";
  }
}
sharePoster.onclick=async()=>{
  if(!reviewFile)return;
  try{await navigator.share({files:[reviewFile],title:reviewFile.name})}
  catch(error){if(error.name!=="AbortError")sharePoster.textContent="请先保存长图"}
};
