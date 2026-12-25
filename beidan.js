/* Independent North-page viewer. No transactions, no writes to the JC ledger. */
(()=>{
"use strict";
function isUpcoming(row,now=Date.now()){
 return ["selling","scheduled"].includes(row.status)&&Date.parse(row.cutoff)>now;
}
function reviewRow(row,orders){
 const entries=orders.filter(o=>o.legs.length===1&&o.legs[0].id===row.id).map(o=>{
  const leg=o.legs[0],market=row.markets?.[leg.market],s=o.settlement;
  // Only the locked record and official outcome determine a grade.
  const state=s?.status==="settled"?(s.hit?"hit":"miss"):s?.status==="void"?"void":"pending";
  return {strategy:o.strategy,market:leg.market,picks:leg.picks,winning:market?.winning||null,state};
 });
 return {entries,hits:entries.filter(e=>e.state==="hit").length,misses:entries.filter(e=>e.state==="miss").length};
}
if(typeof module!=="undefined"&&module.exports){module.exports={isUpcoming,reviewRow};return}
const $=id=>document.getElementById(id);
const root=$("beidanPage"),simRoot=$("simulationPage");if(!root||!simRoot)return;
const esc=v=>String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const label={handicap:"让球胜平负",goals:"进球数",score:"比分",odd_even:"上下单双",half_full:"半全场"};
const stateText={selling:"在售",scheduled:"待开售",settled:"已开奖",pending:"待开奖",void:"作废"};
const dir={"3":"胜","1":"平","0":"负"};
const spShow=(m,key)=>m?.display_ref_sp?.[key]||Number(m?.ref_sp?.[key]).toFixed(2);
const fmt=(market,value)=>market==="handicap"?(dir[value]||value):market==="goals"?value+"球":market==="half_full"?String(value).split("-").map(x=>dir[x]||x).join("/"):value;
const money=n=>"¥"+Number(n||0).toFixed(2);
const signed=n=>Number(n)>0?"+"+money(n):Number(n)<0?"-"+money(-Number(n)):money(0);
const netClass=n=>Number(n)>0?"bd-positive":Number(n)<0?"bd-negative":"";
const empty=t=>`<div class="bd-empty">${esc(t)}</div>`;
let currentDate="",manualNorthDate=false,view="schedule",model="all",simMarket="jc",doc=null,northReadPromise=null,loadedAt=0;
function labelStrategy(s){return s.replace("handicap", "让球").replace("goals","进球数").replace("score","比分")}
function isLive(row){return row.status==="selling"&&Date.parse(row.cutoff)>Date.now()}
function rowsFor(day){return Object.values(doc.history.fixtures||{}).filter(r=>r.date===day).sort((a,b)=>a.cutoff.localeCompare(b.cutoff)||a.no-b.no)}
function validNorthPrediction(row,p){
 if(!row)return null;
 const base=Date.parse("2026-12-24T14:56:00+08:00"),capture=Date.parse(p?.captured_at),cut=Date.parse(row?.cutoff);
 if(!isResearchEpoch(p)||p.id!==row.id||p.issue!==row.issue||p.cutoff!==row.cutoff||!Number.isFinite(capture)||!Number.isFinite(cut)||capture<base||capture>=cut)return null;
 const markets=Object.fromEntries(Object.entries(p.markets||{}).filter(([k,m])=>{
   const at=Date.parse(m?.sp_observed_at);
   return Number.isFinite(at)&&at>=base&&at<=capture&&capture-at<=5*60*1000;
 }));
 return Object.keys(markets).length?{...p,markets}:null;
}
function predFor(row){return validNorthPrediction(row,doc.history.predictions?.[row.id])}
function validNorthOrder(h,o){
 const base=Date.parse("2026-12-24T14:56:00+08:00"),created=Date.parse(o?.created_at);
 return o?.research_epoch==="V150-2026-12-24"&&Number.isFinite(created)&&created>=base&&Array.isArray(o.legs)&&o.legs.length>0&&
  new Set(o.legs.map(l=>l.id)).size===o.legs.length&&o.legs.every(l=>{
    const f=h.fixtures?.[l.id],lock=Date.parse(l.locked_at),at=Date.parse(l.sp_observed_at),cut=Date.parse(l.cutoff);
    return f&&l.issue===f.issue&&l.cutoff===f.cutoff&&[lock,at,cut].every(Number.isFinite)&&at>=base&&at<=lock&&lock<cut&&lock-at<=5*60*1000;
  });
}
function pickLine(row,market,count){
 const data=predFor(row)?.markets?.[market];if(!data)return "";
 const picks=(market==="goals"&&count===2?(data.pair||data.ranked.slice(0,count)):data.ranked.slice(0,count)).map(x=>`<b>${esc(fmt(market,x))}</b> ${spShow(data,x)}`).join(" · ");
 return picks;
}
function fixture(row) {
 const pred=predFor(row);
 const live=isLive(row);
 const status=row.status==="selling"&&!live?"pending":row.status;
 const line=(row.line>0?"+":"")+row.line;
 let pick="";
 if(view==="schedule"||view==="handicap"){
   const single=pickLine(row,"handicap",1),dual=pickLine(row,"handicap",2);
   pick=single?`<span class="bd-pick">让球 ${esc(line)}　单向 ${single}</span><span class="bd-pick">双向 ${dual}</span>`:
    `<span class="bd-pick">让球 ${esc(line)}　${live?"等待赛前数据":"无赛前预测"}</span>`;
 }else{
   const txt=pickLine(row,view,view==="score"?3:2);
   pick=`<span class="bd-pick">${esc(label[view])}　${txt||"无赛前预测"}</span>`;
 }
 const odds=row.markets?.handicap?.ref_sp||{};
 const info=Object.keys(odds).length&&live?`<span class="bd-pick">${["3","1","0"].map(k=>`${dir[k]} ${odds[k]?spShow(row.markets.handicap,k):"—"}`).join("　")}</span>`:"";
 const cutoff=String(row.cutoff||"").slice(11,16);
 const details=pred?Object.keys(label).map(k=>{
   const m=pred?.markets?.[k],market=row.markets?.[k];
   const picks=k==="goals"?(m?.pair||m?.ranked?.slice(0,2)||[]):m?.ranked?.slice(0,k==="score"?3:1)||[];
   const vals=picks.map(s=>`<span>${esc(fmt(k,s))} · ${m.p[s]}% · SP ${spShow(m,s)}</span>`).join("");
   return `<div><b>${esc(label[k])}</b><div class="bd-odds">${vals||esc(market?.status==="selling"?"等待完整SP":"未保存赛前预测")}</div></div>`
 }).join(""):"<p>未保存本场赛前预测，不计入命中率或模拟投入。</p>";
 return `<details class="bd-fixture"><summary><span class="bd-code">${esc(row.league)}<b>${esc(cutoff)}</b><span>${String(row.no).padStart(3,"0")}</span></span><span class="bd-teams"><strong>${esc(row.home)} <em>VS</em> ${esc(row.away)}</strong>${pick}${info}</span><span class="bd-state" data-state="${esc(status)}">${esc(stateText[status]||"待同步")} ›</span></summary><div class="bd-detail"><div>${esc(row.issue)} · 截止 ${esc(row.cutoff?.slice(0,16).replace("T"," "))} · ${esc(pred?(pred.rates?"DC＋SP模型":"市场基线"):"无赛前留档")}</div>${details}</div></details>`;
}
function measureScroll(el){
 if(!el.classList.contains("bd-scroll-list")||!el.children[9])return;
 const box=el.getBoundingClientRect(),tenth=el.children[9].getBoundingClientRect();
 const cap=Math.ceil(tenth.bottom-box.top+el.scrollTop);
 if(box.width>0&&cap>0)el.style.setProperty("--bd-row-cap",cap+"px");
}
function refreshScrollCaps(){for(const id of ["bdMatches","bdResults","bdDailyReview"])measureScroll($(id))}
function scrollList(el,count){
 el.classList.toggle("bd-scroll-list",count>10);
 el.style.removeProperty("--bd-row-cap");
 if(count>10)requestAnimationFrame(()=>measureScroll(el));
 if(count>10){el.setAttribute("tabindex","0");el.setAttribute("aria-label","超过10场，可上下滑动查看更多")}
 else{el.removeAttribute("tabindex");el.removeAttribute("aria-label")}
}
function resultRows(rows){
 // Once the official selling deadline has passed, a pending match is retained in
 // the result area but never labelled as a completed, graded result without evidence.
 return rows.filter(r=>!isUpcoming(r));
}
function reviewMatch(row,orders){
 const review=reviewRow(row,orders);
 const actual=["handicap","goals","score"].map(k=>{
 const w=row.markets?.[k]?.winning;
 return w?`${esc(label[k])} ${esc(fmt(k,w))}`:"";
 }).filter(Boolean).join(" · ");
 const cards=review.entries.map(e=>{
   const status={hit:"✓ 中",miss:"× 未中",void:"作废",pending:"待开奖"}[e.state];
   return `<span class="bd-review-pick bd-${e.state}"><b>${esc(labelStrategy(e.strategy))}</b><small>${esc(e.picks.map(p=>fmt(e.market,p)).join(" / "))} · ${esc(status)}</small></span>`;
 }).join("");
 return `<div class="bd-review-match"><div class="bd-review-head"><small>${esc(row.issue)}-${String(row.no).padStart(3,"0")}</small><b>${esc(row.home)} VS ${esc(row.away)}</b><strong>${esc(row.score||(row.status==="void"?"作废":"待开奖"))}</strong></div><div class="bd-muted">${actual||"暂无完整开奖彩果"}</div>${cards?`<div class="bd-review-picks">${cards}</div>`:'<div class="bd-muted">无赛前预测 · 不计命中或未中</div>'}</div>`;
}
function results(rows){
 const list=resultRows(rows);
 const done=list.filter(r=>r.score||r.status==="void");
 const pending=list.length-done.length;
 $("bdResultCount").textContent=done.length+" 场赛果"+(pending?" · "+pending+" 待开奖":"")+(list.length>10?" · 滑动查看更多":"");
 $("bdResults").innerHTML=list.length?list.map(r=>{
 const sp=Object.keys(label).map(k=>{const m=r.markets?.[k];return m?.status==="settled"?`<span>${esc(label[k])} · ${esc(fmt(k,m.winning))} · SP ${esc(m.display_draw_sp||Number(m.draw_sp).toFixed(2))}</span>`:""}).join("");
 return `<details class="bd-result-detail"><summary class="bd-result"><small>${esc(r.issue)}-${String(r.no).padStart(3,"0")}</small><strong>${esc(r.home)}</strong><b>${r.status==="void"?"作废":esc(r.score||"待开奖")}</b><strong>${esc(r.away)}</strong></summary><div class="bd-odds bd-result-sp">${sp||esc(r.status==="void"?"官方作废 · 不计入模拟收益":"等待开奖SP")}</div></details>`
 }).join(""):empty("当天暂无赛果或待开奖场次");
 scrollList($("bdResults"),list.length);
 const records=doc.ledger.records.filter(o=>o.date===currentDate);
 const ids=new Set(list.map(r=>r.id));
 const matchOrders=records.filter(o=>o.legs.length===1&&ids.has(o.legs[0].id));
 const finished=matchOrders.filter(o=>o.settlement?.status==="settled");const hits=finished.filter(o=>o.settlement.hit).length;
 $("bdDailyLabel").textContent=finished.length?`中 ${hits} · 未中 ${finished.length-hits}`:"暂无预测复盘";
 const combos=records.filter(o=>o.legs.length>1);
 $("bdDailyReview").innerHTML=list.length?list.map(r=>reviewMatch(r,matchOrders)).join("")+(combos.length?`<h4>组合复盘</h4>${combos.map(orderLine).join("")}`:""):empty("暂无当日复盘。");
 scrollList($("bdDailyReview"),list.length+combos.length);
}
function orderLine(o){
 const names=o.legs.map(l=>{const r=doc.history.fixtures[l.id];return r?`${r.home} vs ${r.away}`:l.id}).join(" / ");
 const s=o.settlement;return `<div class="bd-paper-row"><div><b>${esc(labelStrategy(o.strategy))}</b><small>${esc(names)}</small></div><div><b class="${s&&netClass(s.net)}">${!s?"待开奖":s.status==="void"?"作废":s.hit?"✓ 中":"× 未中"}</b><small>${s&&s.status==="settled"?signed(s.net):""}</small></div></div>`
}
function combos(){
 const records=doc.ledger.records.filter(o=>o.date===currentDate&&o.legs.length>1);
 $("bdCombos").innerHTML=records.length?records.map(o=>`<div class="bd-paper-row"><div><b>${esc(labelStrategy(o.strategy))}</b><small>${o.legs.map(l=>{const r=doc.history.fixtures[l.id];return `${esc(r?.home||"")} vs ${esc(r?.away||"")} · ${esc(l.picks.map(x=>fmt(l.market,x)).join("/"))}`}).join("<br>")}</small></div><div class="bd-muted">模拟组</div></div>`).join(""):empty("暂无赛前锁定组合；等新场次开放后自动统计。");
}
const strategies=["方向单向","方向双向","进球数首选","进球数双选","比分首选","比分前三","上下单双","半全场","handicap 2串1","handicap 3串1","goals 2串1","goals 3串1","score 2串1","score 3串1"];
function stats(){
 const h=doc.history;const b=doc.board;
 $("bdStatPeriod").textContent=`预测观察从 ${h.start} 开始 · 历史赛果 ${b.all_settled} 场 · 作废 ${b.all_void||0} 场`;
 const sum=doc.ledger.summary;
 const grouped=s=>sum.filter(x=>x.strategy===s);
 const statCard=s=>{
 const a=grouped(s),count=a.reduce((t,x)=>t+x.count,0),hits=a.reduce((t,x)=>t+x.hits,0);
 return `<div>${esc(labelStrategy(s))}<b>${count?((100*hits/count).toFixed(1)+"%"):"—"}</b><span>${hits}/${count}　${count?"已结算":"暂无样本"}</span></div>`
 };
 $("bdStats").innerHTML='<div class="bd-statgrid">'+strategies.slice(0,6).map(statCard).join("")+'</div>';
 $("bdExtraStats").innerHTML=strategies.slice(6).map(statCard).join("");
}
function compare(){
 const c=doc.comparison;
 if(!c?.rows){$("bdComparePeriod").textContent="同期对照数据待同步";$("bdCompare").innerHTML=empty("两套模拟账本保持独立。");return}
 $("bdComparePeriod").textContent=`共同观察起点 ${c.start||"—"} · 每场 ¥100`;
 const side=(name,r)=>`<div><small>${esc(name)} · ${r.count} 场</small><b class="${netClass(r.net)}">${r.roi==null?"暂无ROI":r.roi.toFixed(2)+"%"}</b><small>${r.count?"净盈亏 "+signed(r.net):"暂无样本"}</small></div>`;
 $("bdCompare").innerHTML=c.rows.map(r=>`<div class="bd-compare-row"><b>${esc(r.name)}</b><div class="bd-statgrid">${side("竞彩",r.jc)}${side("北单模型",r.beidan)}</div><p class="bd-muted">${r.enough?"进入后续样本验证":"样本不足，不判断盈利稳定性"}${r.beidan_baseline.count?" · 北单市场基线另有 "+r.beidan_baseline.count+" 场":""}</p></div>`).join("");
}
function paper(){
 const base=doc.ledger.summary.filter(s=>model==="all"||s.kind===model);
 const items=strategies.map(s=>({s,rows:base.filter(x=>x.strategy===s)}));
 // Separate each strategy; no aggregate balance across overlapping assessments.
 $("bdPaperTotals").innerHTML=`<div class="bd-summary"><div>每场模拟本金<b>¥100</b></div><div>累计赛前预测<b>${Object.keys(doc.history.predictions||{}).length} 场</b></div></div>`;
 $("bdPaperRows").innerHTML=items.map(({s,rows})=>{
  if(!rows.length)return `<div class="bd-paper-row"><div><b>${esc(labelStrategy(s))}</b><small>0/100 · 等待赛前样本</small></div><div><b>—</b><small>暂无投入</small></div></div>`;
  return rows.map(r=>`<div class="bd-paper-row"><div><b>${esc(labelStrategy(s))}</b><small>${r.kind==="market_baseline"?"市场基线":"模型＋SP"} · ${r.count}/100 · 命中 ${r.hits}/${r.count} · 待开奖 ${r.pending}</small><small>投入 ${money(r.cost)} · 返还 ${money(r.return)}</small></div><div><b class="${netClass(r.net)}">${signed(r.net)}</b><small>ROI ${r.roi==null?"—":r.roi.toFixed(2)+"%"}</small></div></div>`).join("");
 }).join("");
 compare();
 const rec=doc.ledger.records.filter(o=>model==="all"||o.kind===model);
 $("bdPaperDetails").innerHTML=rec.length?rec.slice(-100).reverse().map(orderLine).join(""):empty("当前没有赛前模拟投入。");
}
function searchedRows(selected){
 const q=$("bdSearch").value.trim().toLowerCase();
 return q?selected.filter(r=>[r.home,r.away,r.league,r.no,String(r.no).padStart(3,"0"),r.issue].some(v=>String(v).toLowerCase().includes(q))):selected;
}
function renderMatches(selected){
 const visible=searchedRows(selected).filter(r=>isUpcoming(r));
 $("bdListTitle").textContent=view==="schedule"?"未开赛场次与预测":label[view];
 $("bdListCount").textContent=visible.length+" 场"+(visible.length>10?" · 滑动查看更多":"");
 $("bdMatches").innerHTML=visible.length?visible.map(fixture).join(""):empty("未来5天暂无已核实公布赛程或符合条件赛前观察。");
 scrollList($("bdMatches"),visible.length);
}
function render(){
 const b=doc.board;const rows=Object.values(doc.history.fixtures||{});
 const today=HomeVisual.beijingDay();
 const upcoming=rows.filter(r=>isUpcoming(r)&&HomeVisual.withinScheduleHorizon(r.date,today)&&
   r.markets?.handicap?.source===("https://www.bjlot.com.cn/data/200ParlayGetGame_"+r.issue+".xml")&&
   Number.isFinite(Date.parse(r.markets.handicap.observed_at))&&Date.parse(r.markets.handicap.observed_at)>=Date.parse("2026-12-24T14:56:00+08:00")&&Date.parse(r.markets.handicap.observed_at)<=Date.now());
 const latest=HomeVisual.defaultScheduleDate(upcoming.map(r=>r.date),today);
 const days=[...new Set([...rows.map(r=>r.date).filter(d=>d<=today||HomeVisual.withinScheduleHorizon(d,today)),latest])].sort();
 if(!manualNorthDate||!days.includes(currentDate)){if(!days.includes(currentDate))manualNorthDate=false;currentDate=latest;}
 $("bdDays").innerHTML=HomeVisual.datePicker(days,currentDate);
 $("bdIssue").textContent="第 "+(b.current_issue||"—")+" 期";
 $("bdHealth").textContent=b.has_errors?"部分源待同步":"官方数据";
 const selected=rowsFor(currentDate);
 const sell=rows.filter(isLive).length;
 $("bdOverview").innerHTML=`<div><b>${sell}</b><small>在售</small></div><div><b>${b.settled??0}</b><small>本期已开奖</small></div><div><b>${b.pending??0}</b><small>本期待开奖</small></div>`;
 $("bdCounts").textContent=`历史库 ${rows.length} 场 · 当日 ${selected.length} 场 · 更新 ${String(b.updated_at||"").slice(5,16).replace("T"," ")}`;
 renderMatches(selected);
 window.NorthPaperCombo?.render(b,currentDate);
 window.ComboAudit?.north(b);
 results(searchedRows(selected));combos();stats();paper();
}
async function activate(force=false){
 if(doc&&Date.now()-loadedAt<60000&&!force){if(!root.hidden)requestAnimationFrame(refreshScrollCaps);return true}
 if(northReadPromise){
  if(!force)return northReadPromise;
  try{await northReadPromise}catch{}
  if(northReadPromise){try{await northReadPromise}catch{}}
 }
 const pending=readNorth(force);northReadPromise=pending;
 try{return await pending}finally{if(northReadPromise===pending)northReadPromise=null}
}
async function readNorth(force){
 try{
 const results=await Promise.all(["board","history","ledger"].map(async k=>{const r=await fetch("data/beidan/"+k+".json?v=152&t="+Date.now(),{cache:"no-store"});if(!r.ok)throw new Error("load failed");return r.json()}));
 if(!results.every(isResearchEpoch)||results[0].type!=="beidan"||results[2].type!=="beidan-paper-only")throw Error("new epoch source mismatch");
 const ids=results.map(x=>x.snapshot_id);
 if(ids.every(Boolean)&&new Set(ids).size!==1)throw Error("north snapshot mismatch");
 if(doc?.board.updated_at&&results[0].updated_at&&Date.parse(results[0].updated_at)<Date.parse(doc.board.updated_at))throw Error("north stale snapshot");
 const changed=!doc||doc.board.updated_at!==results[0].updated_at||doc.board.has_errors!==results[0].has_errors;
 let comparison=doc?.comparison??null,comparisonOk=false;
 try{const cr=await fetch("data/beidan_comparison.json?t="+Date.now(),{cache:"no-store"});if(cr.ok){const c=await cr.json();if(isResearchEpoch(c)&&c.type==="comparison-only"){comparison=c;comparisonOk=true}}}catch{}
 const h=results[1],raw=results[2];
 const predictions=Object.fromEntries(Object.entries(h.predictions||{}).map(([id,p])=>[id,validNorthPrediction(h.fixtures?.[id],p)]).filter(([,p])=>p));
 const records=(Array.isArray(raw.records)?raw.records:[]).filter(o=>validNorthOrder(h,o));
 doc={board:results[0],history:{...h,predictions},ledger:{...raw,records,summary:records.length===(raw.records||[]).length?(raw.summary||[]):[]},comparison};
 loadedAt=Date.now();if(changed||force)render();else window.NorthPaperCombo?.render(doc.board,currentDate);return !force||comparisonOk;
 }catch(e){$("bdHealth").textContent="数据待同步";if(!doc)$("bdMatches").innerHTML=empty("北单独立数据库暂未读取成功，竞彩数据不受影响。");return false}
}
$("bdSearch").addEventListener("input",()=>{if(doc){const rows=rowsFor(currentDate);renderMatches(rows);results(searchedRows(rows))}});
for(const page of [root,simRoot])page.addEventListener("click",e=>{
 const date=e.target.closest("#bdDays button[data-issue]");if(date){manualNorthDate=true;currentDate=date.dataset.issue;render();return}
 const tab=e.target.closest("[data-bd-view]");if(tab&&doc){view=tab.dataset.bdView;for(const b of root.querySelectorAll("[data-bd-view]")){b.classList.toggle("active",b===tab);b.setAttribute("aria-pressed",String(b===tab))}render();return}
 const mt=e.target.closest("[data-bd-model]");if(mt&&doc){model=mt.dataset.bdModel;for(const b of simRoot.querySelectorAll("[data-bd-model]")){b.classList.toggle("active",b===mt);b.setAttribute("aria-pressed",String(b===mt))}paper();return}

});
function selectSimulation(m){
 simMarket=m==="beidan"?"beidan":"jc";
 $("jcSimulationPanel").hidden=simMarket==="beidan";
 $("bdPaper").hidden=simMarket!=="beidan";
 for(const b of simRoot.querySelectorAll("[data-sim-market]")){
 const active=b.dataset.simMarket===simMarket;
 b.classList.toggle("active",active);b.setAttribute("aria-pressed",String(active));
 }
 if(document.querySelector(".nav .active")?.dataset.page==="sim"){
 document.documentElement.classList.toggle("beidan-page-active",simMarket==="beidan");
 }
 if(simMarket==="beidan")activate();
}
simRoot.querySelectorAll("[data-sim-market]").forEach(b=>b.addEventListener("click",()=>selectSimulation(b.dataset.simMarket)));
document.querySelector('.nav button[data-page="sim"]')?.addEventListener("click",()=>selectSimulation(simMarket));
window.addEventListener("resize",refreshScrollCaps);
root.addEventListener("toggle",()=>requestAnimationFrame(refreshScrollCaps),true);
setInterval(()=>{if(!root.hidden||(simMarket==="beidan"&&simRoot.style.display==="block"))activate()},60000);
window.BeidanUI={activate};
if(location.hash==="#beidan")document.querySelector('.nav button[data-page="beidan"]')?.click();
if(location.hash==="#beidan-stats"){document.querySelector('.nav button[data-page="beidan"]')?.click();requestAnimationFrame(()=>document.querySelector(".bd-statistics")?.scrollIntoView({block:"start"}))}
if(location.hash==="#beidan-sim"){document.querySelector('.nav button[data-page="sim"]')?.click();selectSimulation("beidan")}
})();
