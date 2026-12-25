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
// Read-only fixtures and legacy scores. They never enter the official prediction,
 // settlement, or simulation objects.
function validPublicNorth(data,now=Date.now()){
 if(data?.schema!=="north-public-schedule-v1"||!Array.isArray(data.rows)||!Number.isFinite(Date.parse(data.checked_at))||Date.parse(data.checked_at)>now)return null;
 const hosts=new Set((Array.isArray(data.sources)?data.sources:[]).filter(x=>typeof x==="string"&&/^https:\/\/(?:m\.dongqiudi\.com|app-live-m\.500\.com|trade\.500\.com|live\.500\.com|www\.bjlot\.com\.cn)\//.test(x)).map(x=>new URL(x).hostname));
 if(hosts.size<1)return null;
 const keys=new Set(),out=[];
 for(const r of data.rows){
  const k=r.issue+"/"+r.no,at=Date.parse(r.kickoff);
  if(!/^\d{5}$/.test(r.issue)||!Number.isInteger(r.no)||r.no<1||r.no>999||!Number.isFinite(at)||!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+08:00$/.test(r.kickoff)||new Date(at+2*3600000).toISOString().slice(0,10)!==r.date||keys.has(k)||![r.home,r.away,r.league].every(x=>typeof x==="string"&&x.trim()&&x.length<=60))continue;
  keys.add(k);
  const row={issue:r.issue,no:r.no,date:r.date,kickoff:r.kickoff,home:r.home,away:r.away,league:r.league,publicPreview:true};
  if(/^\d{1,2}:\d{1,2}$/.test(r.score||""))row.score=r.score;
  if(Number.isInteger(r.line)||/^-?\d+$/.test(String(r.line??"")))row.line=Number(r.line);
  if(Array.isArray(r.sp)&&r.sp.length===3&&r.sp.every(x=>Number(x)>1))row.sp=r.sp.map(Number);
  out.push(row);
 }
 return out.length?out:null;
}
function validNorthArchive(data){
 if(data?.schema!=="north-archive-results-v1"||!Array.isArray(data.rows)||data.source!=="previous user archive V149")return null;
 const keys=new Set(),rows=[];
 for(const r of data.rows){
  if(typeof r.id!=="string"||keys.has(r.id)||!/^\d{5}$/.test(r.issue)||!Number.isInteger(r.no)||!/^\d{4}-\d{2}-\d{2}$/.test(r.date)||!["settled","pending","void"].includes(r.status)||![r.home,r.away,r.league].every(x=>typeof x==="string"&&x.trim()&&x.length<=60))return null;
  keys.add(r.id);rows.push({id:r.id,issue:r.issue,no:r.no,date:r.date,home:r.home,away:r.away,league:r.league,status:r.status,score:r.status==="settled"&&/^\d+:\d+$/.test(r.score)?r.score:null,legacyArchive:true});
 }return rows;
}
function northPreviewRows(preview,official,now=Date.now()){
 const ids=new Set(official.map(r=>r.issue+"/"+r.no));
 return preview.filter(r=>!ids.has(r.issue+"/"+r.no));
}
if(typeof module!=="undefined"&&module.exports){module.exports={isUpcoming,reviewRow,validPublicNorth,validNorthArchive,northPreviewRows};return}
const $=id=>document.getElementById(id);
const root=$("beidanPage"),simRoot=$("simulationPage");if(!root||!simRoot)return;
const esc=v=>String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const label={handicap:"让球胜平负",goals:"进球数",score:"比分",odd_even:"上下单双",half_full:"半全场"};
const stateText={selling:"在售",scheduled:"待开售",settled:"已开奖",pending:"待开奖",void:"作废"};
const dir={"3":"胜","1":"平","0":"负"};
const fmt=(market,value)=>market==="handicap"?(dir[value]||value):market==="goals"?value+"球":market==="half_full"?String(value).split("-").map(x=>dir[x]||x).join(""):value;
const money=n=>"¥"+Number(n||0).toFixed(2);
const signed=n=>Number(n)>0?"+"+money(n):Number(n)<0?"-"+money(-Number(n)):money(0);
const netClass=n=>Number(n)>0?"bd-positive":Number(n)<0?"bd-negative":"";
const empty=t=>`<div class="bd-empty">${esc(t)}</div>`;
let currentDate="",manualNorthDate=false,view="schedule",model="all",simMarket="jc",doc=null,northReadPromise=null,loadedAt=0,matchSearch="",bdSize=2,marketView="mixed";
const openMatches=new Set();
const marketOrder=["handicap","goals","score","half_full","odd_even"];
const marketKeys={handicap:["3","1","0"],goals:["0","1","2","3","4","5","6","7+"],score:["1:0","2:0","2:1","3:0","3:1","3:2","4:0","4:1","4:2","胜其它","0:0","1:1","2:2","3:3","平其它","0:1","0:2","1:2","0:3","1:3","2:3","0:4","1:4","2:4","负其它"],half_full:["3-3","3-1","3-0","1-3","1-1","1-0","0-3","0-1","0-0"],odd_even:["上单","上双","下单","下双"]};
const bdSlip=new Map();
function labelStrategy(s){return s.replace("handicap", "让球").replace("goals","进球数").replace("score","比分")}
function isLive(row){return row.status==="selling"&&Date.parse(row.cutoff)>Date.now()}
function rowsFor(day){return Object.values(doc.history.fixtures||{}).filter(r=>r.date===day).sort((a,b)=>a.cutoff.localeCompare(b.cutoff)||a.no-b.no)}
function validNorthPrediction(row,p){
 if(!row)return null;
 const base=Date.parse("2026-12-24T14:56:00+08:00"),capture=Date.parse(p?.captured_at),cut=Date.parse(row?.cutoff);
 if(!isResearchEpoch(p)||p.id!==row.id||p.issue!==row.issue||p.cutoff!==row.cutoff||!Number.isFinite(capture)||!Number.isFinite(cut)||capture<base||capture>=cut)return null;
 const markets=Object.fromEntries(Object.entries(p.markets||{}).filter(([k,m])=>{
   const at=Date.parse(m?.sp_observed_at);
   return Number.isFinite(at)&&at>=base&&at<=capture;
 }));
 return Object.keys(markets).length?{...p,markets}:null;
}
function predFor(row){
 const revised=validNorthPrediction(row,doc.history.prediction_revisions?.[row.id]);
 if(revised?.rescored_after_lineup||revised?.rescored_after_model)return revised;
 return validNorthPrediction(row,doc.history.predictions?.[row.id]);
}
function validNorthOrder(h,o){
 const base=Date.parse("2026-12-24T14:56:00+08:00"),created=Date.parse(o?.created_at);
 const revision=o?.kind==="dc20_market80";
 return o?.research_epoch==="V150-2026-12-24"&&Number.isFinite(created)&&created>=base&&Array.isArray(o.legs)&&o.legs.length>0&&
  new Set(o.legs.map(l=>l.id)).size===o.legs.length&&o.legs.every(l=>{
    const f=h.fixtures?.[l.id],lock=Date.parse(l.locked_at),at=Date.parse(l.sp_observed_at),cut=Date.parse(l.cutoff);
    return f&&l.issue===f.issue&&l.cutoff===f.cutoff&&[lock,at,cut].every(Number.isFinite)&&at>=base&&at<=lock&&lock<cut&&(revision||lock-at<=5*60*1000);
  });
}
function recommendMark(row){
 const pred=predFor(row);
 const market=pred?.markets?.handicap;
 if(!market?.ranked?.length)return "";
 return market.kind==="dc20_market80"?"推荐":"市场";
}
function rowTip(row){
 const picked=bdSlip.get(row.id);
 if(picked)return `${label[picked.market]||picked.market} ${picked.picks.map(p=>p.label).join("")}`;
 const pred=predFor(row);
 const bits=[];
 const direction=pred?.markets?.handicap?.ranked?.[0];
 if(direction!=null)bits.push("方向 "+fmt("handicap",direction));
 if(Number.isFinite(Number(row.line)))bits.push("让球 "+(Number(row.line)>0?"+":"")+Number(row.line));
 const goals=(pred?.markets?.goals?.ranked||[]).slice(0,2).map(key=>fmt("goals",key));
 if(goals.length)bits.push("进球 "+goals.join("/"));
 const score=pred?.markets?.score?.ranked?.[0];
 if(score)bits.push("比分 "+score);
 if(!bits.length)return "展开玩法";
 return bits.join(" · ");
}
function quoteSp(row,market,key){
 const current=predFor(row)?.markets?.[market];
 const saved=validNorthPrediction(row,doc.history.predictions?.[row.id])?.markets?.[market];
 const live=row.markets?.[market];
 const n=Number(live?.ref_sp?.[key]??current?.preclose_sp?.[key]??current?.ref_sp?.[key]??saved?.preclose_sp?.[key]??saved?.ref_sp?.[key]);
 return Number.isFinite(n)&&n>1?n:null;
}
function oddCell(row,market,key,live){
 const sp=quoteSp(row,market,key);
 const selected=bdSlip.get(row.id);
 const on=!!(selected&&selected.market===market&&selected.picks.some(p=>p.key===key));
 const rec=predFor(row)?.markets?.[market]?.ranked?.[0]===key;
 const text=`<span>${esc(fmt(market,key))}</span><b>${sp.toFixed(2)}</b>`;
 if(!live)return `<span class="bd-odd${rec?" bd-rec":""}">${text}</span>`;
 return `<button type="button" class="bd-odd${rec?" bd-rec":""}" data-bd-bet="${esc(row.id)}" data-bd-market="${market}" data-bd-key="${esc(key)}" aria-pressed="${on}">${text}</button>`;
}
function scoreSide(key){
 if(key==="胜其它")return "胜";
 if(key==="平其它")return "平";
 if(key==="负其它")return "负";
 const [home,away]=String(key).split(":").map(Number);
 return home>away?"胜":home<away?"负":"平";
}
function marketBlock(row,market,live){
 const keys=(marketKeys[market]||[]).filter(key=>quoteSp(row,market,key));
 if(!keys.length)return "";
 const title=market==="handicap"?`[${row.line>0?"+":""}${row.line}]`:label[market];
 if(market==="score"){
  const groups=["胜","平","负"].map(side=>{
   const list=keys.filter(key=>scoreSide(key)===side);
   return list.length?`<div class="bd-score-group"><span class="bd-score-side">${side}</span><div class="bd-odds-grid bd-odds-score">${list.map(key=>oddCell(row,market,key,live)).join("")}</div></div>`:"";
  }).join("");
  return `<div class="bd-market"><div class="bd-market-name">${esc(title)}</div>${groups}</div>`;
 }
 const buttons=keys.map(key=>oddCell(row,market,key,live)).join("");
 return `<div class="bd-market"><div class="bd-market-name">${esc(title)}</div><div class="bd-odds-grid bd-odds-${market}">${buttons}</div></div>`;
}
function choiceList(row,market,count){
 const data=predFor(row)?.markets?.[market];
 if(!data?.ranked?.length)return [];
 const keys=market==="goals"&&count===2?(data.pair||data.ranked.slice(0,count)):data.ranked.slice(0,count);
 return keys.map(key=>({key,label:fmt(market,key),sp:quoteSp(row,market,key)}));
}
function betButton(row,market,pick,role,live){
 const selected=bdSlip.get(row.id);
 const on=!!(selected&&selected.market===market&&selected.picks.some(p=>p.key===pick.key));
 const text=`<small>${role}</small> ${esc(pick.label)}${pick.sp?` <b>${pick.sp.toFixed(2)}</b>`:""}`;
 if(!live)return `<span class="bd-bet">${text}</span>`;
 return `<button type="button" data-bd-bet="${esc(row.id)}" data-bd-market="${market}" data-bd-key="${esc(pick.key)}" aria-pressed="${on}">${text}</button>`;
}
function fixture(row) {
 const live=isLive(row);
 const kickoff=String(row.kickoff||"").slice(11,16);
 const cutoff=String(row.cutoff||"").slice(11,16);
 const mark=recommendMark(row);
 const markets=marketView==="mixed"?marketOrder:[marketView];
 const showHandicap=live&&(marketView==="mixed"||marketView==="handicap");
 const rowOdds=showHandicap?(marketKeys.handicap||[]).map(key=>{
   const sp=quoteSp(row,"handicap",key);
   if(!sp)return "";
   const selected=bdSlip.get(row.id);
   const picked=selected?.market==="handicap"&&selected.picks.some(p=>p.key===key);
   const rec=predFor(row)?.markets?.handicap?.ranked?.[0]===key;
   return `<span class="bd-inline-quote${picked?" bd-inline-selected":""}${rec?" bd-inline-recommended":""}">${esc(fmt("handicap",key))} <b>${sp.toFixed(2)}</b></span>`;
 }).filter(Boolean).join(""):"";
 const blocks=live?markets.map(market=>marketBlock(row,market,live)).join(""):"";
 const pickedText=rowTip(row);
 return `<details class="bd-fixture${mark==="推荐"?" bd-recommended":""}" data-match="${esc(row.id)}"${openMatches.has(row.id)?" open":""}><summary class="bd-matchhead bd-compact-head"><span class="bd-code"><b>${String(row.no).padStart(3,"0")}</b><span>${esc(row.league)}</span></span><span class="bd-board"><strong>${esc(row.home)}</strong><em>VS</em><strong>${esc(row.away)}</strong></span><span class="bd-current-status"><span class="bd-state" data-state="selling">在售 ${esc(cutoff||kickoff)}</span>${mark?`<span class="bd-mark">${esc(mark)}</span>`:""}</span><span class="bd-picked-compact">${esc(pickedText)}</span>${rowOdds?`<span class="bd-inline-odds">${rowOdds}</span>`:""}<span class="bd-compact-chevron" aria-hidden="true">›</span></summary><div class="bd-expanded-market"><p class="bd-time">开赛 ${esc(kickoff||"—")} · 本场停售 ${esc(cutoff||"—")}</p><p class="bd-expanded-tip">${esc(pickedText)}</p>${blocks}</div></details>`;
}
function closedFixture(row){
 const shownScore=fixtureScore(row);
 const phase=shownScore?shownScore:startedAt(row)?"已开赛":"已停售";
 return `<div class="bd-fixture bd-closed" data-match="${esc(row.id)}"><div class="bd-matchhead"><span class="bd-code"><b>${String(row.no).padStart(3,"0")}</b><span>${esc(row.league)}</span></span><span class="bd-board"><strong>${esc(row.home)}</strong><em class="${shownScore?"bd-score":""}">${esc(shownScore||"VS")}</em><strong>${esc(row.away)}</strong></span><span class="bd-state">${esc(shownScore?"完场":phase)}</span></div></div>`;
}
function fixtureScore(row){
 const own=/^\d{1,2}:\d{1,2}$/.test(row.score||"")?row.score:"";
 if(own)return own;
 const hit=(doc?.publicRows||[]).find(r=>String(r.issue)===String(row.issue)&&Number(r.no)===Number(row.no));
 return /^\d{1,2}:\d{1,2}$/.test(hit?.score||"")?hit.score:"";
}
function startedAt(row){
 const at=Date.parse(row.kickoff||row.cutoff||"");
 return Number.isFinite(at)&&at<=Date.now();
}
function measureScroll(el){
 if(!el.classList.contains("bd-scroll-list")||!el.children[7])return;
 const box=el.getBoundingClientRect(),edge=el.children[7].getBoundingClientRect();
 const cap=Math.ceil(edge.bottom-box.top+el.scrollTop);
 if(box.width>0&&cap>0)el.style.setProperty("--bd-row-cap",cap+"px");
}
function refreshScrollCaps(){for(const id of ["bdMatches","bdResults","bdDailyReview"]){const el=$(id);if(el)measureScroll(el)}}
function scrollList(el,count){
 el.classList.toggle("bd-scroll-list",count>10);
 el.style.removeProperty("--bd-row-cap");
 if(count>10)requestAnimationFrame(()=>measureScroll(el));
 if(count>10){el.setAttribute("tabindex","0");el.setAttribute("aria-label","场次较多，可上下滑动")}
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
 if(!$("bdResults")||!$("bdResultCount")||!$("bdDailyReview")||!$("bdDailyLabel"))return;
 const list=resultRows(rows);
 const legacy=searchedRows(archiveFor(currentDate));
 const done=list.filter(r=>r.score||r.status==="void");
 const pending=list.length-done.length;
 $("bdResultCount").textContent=done.length+" 场赛果"+(pending?" · "+pending+" 待开奖":"");
 $("bdResults").innerHTML=list.length?list.map(r=>{
 const sp=Object.keys(label).map(k=>{const m=r.markets?.[k];return m?.status==="settled"?`<span>${esc(label[k])} · ${esc(fmt(k,m.winning))} · SP ${esc(m.display_draw_sp||Number(m.draw_sp).toFixed(2))}</span>`:""}).join("");
 return `<details class="bd-result-detail"><summary class="bd-result"><small>${esc(r.issue)}-${String(r.no).padStart(3,"0")}</small><strong>${esc(r.home)}</strong><b>${r.status==="void"?"作废":esc(r.score||"待开奖")}</b><strong>${esc(r.away)}</strong></summary><div class="bd-odds bd-result-sp">${sp||esc(r.status==="void"?"官方作废 · 不计入模拟收益":"等待开奖SP")}</div></details>`
 }).join(""):empty("当天暂无赛果或待开奖场次");
 if(legacy.length){
  $("bdResultCount").textContent+=" · 旧档 "+legacy.length+" 场";
  const html=legacy.map(r=>`<details class="bd-result-detail"><summary class="bd-result"><small>${esc(r.issue)}-${String(r.no).padStart(3,"0")}</small><strong>${esc(r.home)}</strong><b>${esc(r.status==="void"?"作废":r.score||"旧档待核对")}</b><strong>${esc(r.away)}</strong></summary><div class="bd-odds bd-result-sp">旧周期历史记录 · 不计入新周期结果、收益或命中</div></details>`).join("");
  if(list.length)$("bdResults").insertAdjacentHTML("beforeend",html);else $("bdResults").innerHTML=html;
 }
 scrollList($("bdResults"),list.length+legacy.length);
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
 if(!$("bdCombos"))return;
 const records=doc.ledger.records.filter(o=>o.date===currentDate&&o.legs.length>1);
 $("bdCombos").innerHTML=records.length?records.map(o=>`<div class="bd-paper-row"><div><b>${esc(labelStrategy(o.strategy))}</b><small>${o.legs.map(l=>{const r=doc.history.fixtures[l.id];return `${esc(r?.home||"")} vs ${esc(r?.away||"")} · ${esc(l.picks.map(x=>fmt(l.market,x)).join("/"))}`}).join("<br>")}</small></div><div class="bd-muted">模拟组</div></div>`).join(""):empty("暂无赛前锁定组合；等新场次开放后自动统计。");
}
const strategies=["方向单向","方向双向","进球数首选","进球数双选","比分首选","比分前三","上下单双","半全场","handicap 2串1","handicap 3串1","goals 2串1","goals 3串1","score 2串1","score 3串1"];
function stats(){
 if(!$("bdStats")||!$("bdStatPeriod")||!$("bdExtraStats"))return;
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
 const q=matchSearch.trim().toLowerCase();
 return q?selected.filter(r=>[r.home,r.away,r.league,r.no,String(r.no).padStart(3,"0"),r.issue].some(v=>String(v).toLowerCase().includes(q))):selected;
}
function publicFixture(row){
 const score=/^\d{1,2}:\d{1,2}$/.test(row.score||"")?row.score:"";
 const started=Date.parse(row.kickoff)<=Date.now();
 const phase=score?score:started?"已开赛":"待开售 "+String(row.kickoff||"").slice(11,16);
 return `<div class="bd-fixture bd-closed"><div class="bd-matchhead"><span class="bd-code"><b>${String(row.no).padStart(3,"0")}</b><span>${esc(row.league)}</span></span><span class="bd-board"><strong>${esc(row.home)}</strong><em class="${score?"bd-score":""}">${esc(score||"VS")}</em><strong>${esc(row.away)}</strong></span><span class="bd-state">${esc(phase)}</span></div></div>`;
}
function previewFor(day){return northPreviewRows(doc.publicRows||[],Object.values(doc.history.fixtures||{})).filter(r=>r.date===day)}
function archiveFor(day){const ids=new Set(Object.keys(doc.history.fixtures||{}));return (doc.archiveRows||[]).filter(r=>r.date===day&&!ids.has(r.id))}
function renderMatches(selected){
 const visible=searchedRows(selected).slice().sort((a,b)=>a.no-b.no);
 const previews=searchedRows(previewFor(currentDate)).slice().sort((a,b)=>a.no-b.no);
 const open=visible.filter(isLive);
 const closed=visible.filter(row=>!isLive(row)).concat(previews.filter(row=>Date.parse(row.kickoff)<=Date.now()||/^\d{1,2}:\d{1,2}$/.test(row.score||"")));
 const waiting=previews.filter(row=>Date.parse(row.kickoff)>Date.now()&&!/^\d{1,2}:\d{1,2}$/.test(row.score||""));
 $("bdListTitle").textContent="可下注";
 $("bdListCount").textContent=open.length+" 场";
 $("bdMatches").innerHTML=open.length?open.map(fixture).join(""):empty(waiting.length?"当前没有可下注场次。":"当天暂无可下注场次。");
 const held=closed.concat(waiting);
 if($("bdClosed"))$("bdClosed").innerHTML=held.length?held.map(row=>row.publicPreview?publicFixture(row):closedFixture(row)).join(""):empty("暂无已开赛或已结束场次。");
 if($("bdClosedCount"))$("bdClosedCount").textContent=held.length+" 场";
 if($("bdClosedBox"))$("bdClosedBox").hidden=!held.length;
}
function render(){
 const b=doc.board;const rows=Object.values(doc.history.fixtures||{});
 const today=HomeVisual.beijingDay();
 const upcoming=rows.filter(r=>isUpcoming(r)&&HomeVisual.withinScheduleHorizon(r.date,today)&&
   (r.markets?.handicap?.source===("https://www.bjlot.com.cn/data/200ParlayGetGame_"+r.issue+".xml")||r.markets?.handicap?.source==="https://trade.500.com/bjdc/"||r.markets?.handicap?.source==="https://www.okooo.com/danchang/")&&
   Number.isFinite(Date.parse(r.markets.handicap.observed_at))&&Date.parse(r.markets.handicap.observed_at)>=Date.parse("2026-12-24T14:56:00+08:00")&&Date.parse(r.markets.handicap.observed_at)<=Date.now());
 const preview=northPreviewRows(doc.publicRows||[],rows);
 const latest=HomeVisual.defaultScheduleDate(upcoming.concat(preview).map(r=>r.date),today);
 const days=[...new Set([...rows.concat(preview,doc.archiveRows||[]).map(r=>r.date).filter(d=>d<=today||HomeVisual.withinScheduleHorizon(d,today)),latest])].sort();
 if(!manualNorthDate||!days.includes(currentDate)){if(!days.includes(currentDate))manualNorthDate=false;currentDate=latest;}
 $("bdDays").innerHTML=HomeVisual.datePicker(days,currentDate);
 $("bdIssue").textContent="第 "+(b.current_issue||preview[0]?.issue||"—")+" 期";
 $("bdHealth").textContent=preview.length||rows.length?(String(b.source||"").includes("bjlot.com.cn")?"官方赛程已更新":"赛程已更新 · 彩果以北京体彩网为准"):"待更新";
 const selected=rowsFor(currentDate);
 const sell=rows.filter(isLive).length;
 const settled=b.settled??0, pending=b.pending??0;
 if($("bdOverview")){
  $("bdOverview").hidden=!(sell||settled||pending);
  $("bdOverview").innerHTML=`<div><b>${sell}</b><small>在售</small></div><div><b>${settled}</b><small>本期已开奖</small></div><div><b>${pending}</b><small>本期待开奖</small></div>`;
 }
 if($("bdCounts"))$("bdCounts").textContent="";
 renderMatches(selected);
 renderSlip();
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
 const readNorthJson=async path=>{
  const stamp=Date.now();
  const urls=["data/"+path+"?t="+stamp,"https://api.github.com/repos/chenyang1995/matchpredict/contents/data/"+path+"?ref=main&t="+stamp,"https://chenyang1995.github.io/matchpredict/data/"+path+"?t="+stamp];
  let last=null;
  for(const url of urls){
   try{const r=await fetch(url,{cache:"no-store",headers:url.includes("api.github.com")?{Accept:"application/vnd.github.raw"}:{}});if(!r.ok)throw new Error(String(r.status));return await r.json()}catch(err){last=err}
  }
  throw last||new Error("load failed");
 };
 const results=await Promise.all(["beidan/board.json","beidan/history.json","beidan/ledger.json"].map(readNorthJson));
 if(!results.every(isResearchEpoch)||results[0].type!=="beidan"||results[2].type!=="beidan-paper-only")throw Error("new epoch source mismatch");
 const ids=results.map(x=>x.snapshot_id);
 if(ids.every(Boolean)&&new Set(ids).size!==1)throw Error("north snapshot mismatch");
 if(doc?.board.updated_at&&results[0].updated_at&&Date.parse(results[0].updated_at)<Date.parse(doc.board.updated_at))throw Error("north stale snapshot");
 const changed=!doc||doc.board.updated_at!==results[0].updated_at||doc.board.has_errors!==results[0].has_errors;
 let comparison=doc?.comparison??null,comparisonOk=false;
 try{const c=await readNorthJson("beidan_comparison.json");if(isResearchEpoch(c)&&c.type==="comparison-only"){comparison=c;comparisonOk=true}}catch{}
 let publicRows=doc?.publicRows||[],archiveRows=doc?.archiveRows||[],publicCheckedAt=doc?.publicCheckedAt||null,auxChanged=false;
 const aux=await Promise.allSettled(["beidan/public_schedule.json","beidan/archive_results.json"].map(readNorthJson));
 if(aux[0].status==="fulfilled"){const p=validPublicNorth(aux[0].value);if(p&&(!publicCheckedAt||Date.parse(aux[0].value.checked_at)>=Date.parse(publicCheckedAt))){auxChanged=JSON.stringify(p)!==JSON.stringify(publicRows)||publicCheckedAt!==aux[0].value.checked_at;publicRows=p;publicCheckedAt=aux[0].value.checked_at}}
 if(aux[1].status==="fulfilled"){const a=validNorthArchive(aux[1].value);if(a){auxChanged=auxChanged||JSON.stringify(a)!==JSON.stringify(archiveRows);archiveRows=a}}
 const h=results[1],raw=results[2];
 const predictions=Object.fromEntries(Object.entries(h.predictions||{}).map(([id,p])=>[id,validNorthPrediction(h.fixtures?.[id],p)]).filter(([,p])=>p));
 const records=(Array.isArray(raw.records)?raw.records:[]).filter(o=>validNorthOrder(h,o));
 doc={board:results[0],history:{...h,predictions},ledger:{...raw,records,summary:records.length===(raw.records||[]).length?(raw.summary||[]):[]},comparison,publicRows,archiveRows,publicCheckedAt};
 loadedAt=Date.now();if(changed||force||auxChanged)render();else window.NorthPaperCombo?.render(doc.board,currentDate);return !force||comparisonOk;
 }catch(e){$("bdHealth").textContent="数据待同步";if(!doc)$("bdMatches").innerHTML=empty("北单独立数据库暂未读取成功，竞彩数据不受影响。");return false}
}
function slipCap(legs){
 let cap=14;
 if(legs.some(l=>l.market==="goals"||l.market==="odd_even"||l.market==="half_full"))cap=Math.min(cap,6);
 if(legs.some(l=>l.market==="score"))cap=Math.min(cap,3);
 return cap;
}
function toggleBet(id,market,key){
 const row=doc.history.fixtures?.[id];
 if(!row||!isLive(row))return;
 const sp=quoteSp(row,market,key);
 if(!(marketKeys[market]||[]).includes(key)||!sp)return;
 const pick={key,label:fmt(market,key),sp};
 const current=bdSlip.get(id);
 if(current&&current.market===market){
  const picks=current.picks.some(p=>p.key===key)?current.picks.filter(p=>p.key!==key):current.picks.concat(pick);
  if(picks.length)bdSlip.set(id,{market,picks,home:row.home,away:row.away,no:row.no});
  else bdSlip.delete(id);
 }else bdSlip.set(id,{market,picks:[pick],home:row.home,away:row.away,no:row.no});
 renderMatches(rowsFor(currentDate));renderSlip();
}
function renderSlip(){
 const box=$("bdSlip");
 if(!box)return;
 const legs=[...bdSlip.entries()].map(([id,leg])=>({id,...leg}));
 const cap=slipCap(legs);
 bdSize=legs.length;
 const ready=legs.length>=1&&legs.length<=cap;
 const product=legs.reduce((n,leg)=>n*(leg.picks[0]?.sp||0),1);
 box.innerHTML=`<div class="bd-slip-legs">${legs.length?legs.map(leg=>`<p>${String(leg.no).padStart(3,"0")} ${esc(leg.home)} vs ${esc(leg.away)} · ${esc(label[leg.market]||leg.market)} · ${esc(leg.picks.map(p=>p.label+(p.sp?" "+p.sp.toFixed(2):"")).join(" / "))}</p>`).join(""):"<p>纸面模拟：选几场就是几关。比分暂按已知规则最多3关，进球数等最多6关。</p>"}</div>${legs.length?`<p class="bd-muted">已选 ${legs.length} · ${legs.length}关${legs.length>cap?" · 超过本单上限 "+cap+" 关":""}${ready&&product>1?" · 参考SP乘积 "+product.toFixed(2):""}</p>`:""}<button type="button" id="bdSlipSave" ${ready?"":"disabled"}>确定组合</button> <button type="button" id="bdSlipPaper" ${ready?"":"disabled"}>记入模拟</button> <button type="button" id="bdSlipClear">清空</button><div id="bdSlipSaved"></div>`;
 try{
  const saved=JSON.parse(sessionStorage.getItem("bd-paper-slips-v1")||"[]");
  if(Array.isArray(saved)&&saved.length)$("bdSlipSaved").innerHTML=saved.slice(-5).reverse().map(item=>`<p>${esc(item.text)}</p>`).join("");
 }catch{}
 renderMixedPaper();
}
function slipText(legs){
 return bdSize+"关 · "+legs.map(leg=>String(leg.no).padStart(3,"0")+" "+(label[leg.market]||leg.market)+" "+leg.picks.map(p=>p.label).join("/")).join(" + ");
}
function northFixture(leg){
 const fixtures=doc?.history?.fixtures||{};
 if(leg?.id&&fixtures[leg.id])return fixtures[leg.id];
 return Object.values(fixtures).find(row=>row.no===leg?.no&&(!leg.issue||row.issue===leg.issue))||null;
}
function settleMixedPaper(item){
 const legs=Array.isArray(item?.legs)?item.legs:[];
 const stake=Number(item?.stake)||100;
 if(!legs.length)return {status:"pending"};
 let units=1,restored=1,product=1,voids=0,miss=false;
 for(const leg of legs){
  const row=northFixture(leg),market=row?.markets?.[leg.market];
  // Public scores stay pending. Only an official draw can settle this paper row.
  if(!market||market.official_confirmation!==true)return {status:"pending"};
  const picks=Array.isArray(leg.picks)?leg.picks:[];
  units*=Math.max(1,picks.length);
  if(market.status==="void"){voids+=1;restored*=Math.max(1,picks.length);continue}
  const sp=Number(market.draw_sp);
  if(market.status!=="settled"||!Number.isFinite(sp)||sp<=0)return {status:"pending"};
  if(!picks.includes(market.winning))miss=true;
  else product*=sp;
 }
 if(voids===legs.length)return {status:"void",hit:null,ret:stake,net:0};
 if(miss)return {status:"settled",hit:false,ret:0,net:-stake};
 const ret=Math.round((stake/units)*restored*product*0.65*100)/100;
 return {status:"settled",hit:true,ret,net:Math.round((ret-stake)*100)/100};
}
function renderMixedPaper(){
 const box=$("bdMixedPaper");
 if(!box)return;
 let rows=[];
 try{rows=JSON.parse(localStorage.getItem("bd-mixed-paper-v1")||"[]")}catch{}
 if(!Array.isArray(rows)||!rows.length){box.innerHTML=empty("还没有混买模拟。在北单页选好不同场次后，点记入模拟。");return}
 box.innerHTML=rows.slice().reverse().map(item=>{
  const settled=settleMixedPaper(item);
  const state=settled.status==="void"?"作废":settled.status!=="settled"?"待开奖":settled.hit?"✓ 中":"× 未中";
  const note=settled.status==="settled"?` · 返还 ${money(settled.ret)} · ${signed(settled.net)}`:settled.status==="void"?" · 退回":"";
  const at=Date.parse(item.at);
  const when=Number.isFinite(at)?new Date(at+8*3600000).toISOString().replace("T"," ").slice(0,16):"";
  return `<div class="bd-paper-row"><div><b>${esc(item.text)}</b><small>模拟 ${money(item.stake||100)} · ${esc(when)} · 开奖SP×65%${note}</small></div><div><b class="${settled.status==="settled"?netClass(settled.net):""}">${state}</b></div></div>`;
 }).join("");
}
function saveSlip(){
 const legs=[...bdSlip.values()];
 if(legs.length<1||legs.length>slipCap(legs))return;
 const text=slipText(legs);
 let saved=[];
 try{saved=JSON.parse(sessionStorage.getItem("bd-paper-slips-v1")||"[]")}catch{}
 if(!Array.isArray(saved))saved=[];
 saved.push({text,at:new Date().toISOString()});
 sessionStorage.setItem("bd-paper-slips-v1",JSON.stringify(saved.slice(-20)));
 bdSlip.clear();
 renderMatches(rowsFor(currentDate));renderSlip();
 if(typeof showToast==="function")showToast("组合已保存");
}
function paperSlip(){
 const legs=[...bdSlip.values()];
 if(legs.length<1||legs.length>slipCap(legs))return;
 let rows=[];
 try{rows=JSON.parse(localStorage.getItem("bd-mixed-paper-v1")||"[]")}catch{}
 if(!Array.isArray(rows))rows=[];
 rows.push({text:slipText(legs),stake:100,at:new Date().toISOString(),status:"pending",legs:[...bdSlip.entries()].map(([id,leg])=>({id,issue:doc.history.fixtures?.[id]?.issue,no:leg.no,market:leg.market,picks:leg.picks.map(p=>p.key)}))});
 localStorage.setItem("bd-mixed-paper-v1",JSON.stringify(rows.slice(-40)));
 bdSlip.clear();
 renderMatches(rowsFor(currentDate));renderSlip();
 if(typeof showToast==="function")showToast("已记入北单模拟");
}
$("bdSearch").addEventListener("input",()=>{if(!doc)return;matchSearch=$("bdSearch").value;const rows=rowsFor(currentDate);renderMatches(rows);results(searchedRows(rows));renderSlip()});
$("bdMarketSelect")?.addEventListener("change",()=>{if(!doc)return;marketView=$("bdMarketSelect").value;renderMatches(rowsFor(currentDate))});
root.addEventListener("toggle",e=>{
 const item=e.target.closest?.("details.bd-fixture[data-match]");
 if(!item||e.target!==item)return;
 if(item.open)openMatches.add(item.dataset.match);else openMatches.delete(item.dataset.match);
},true);
let northSwipe=null;
$("bdMatches").addEventListener("touchstart",e=>{const t=e.changedTouches[0];northSwipe={x:t.clientX,y:t.clientY}},{passive:true});
$("bdMatches").addEventListener("touchend",e=>{
 if(!northSwipe)return;
 const t=e.changedTouches[0],dx=t.clientX-northSwipe.x,dy=t.clientY-northSwipe.y;northSwipe=null;
 if(Math.abs(dx)<56||Math.abs(dx)<Math.abs(dy)*1.3)return;
 const step=root.querySelector(dx<0?'#bdDays button[aria-label="下一比赛日"]':'#bdDays button[aria-label="上一比赛日"]');
 if(step&&!step.disabled)step.click();
},{passive:true});
for(const page of [root,simRoot])page.addEventListener("click",e=>{
 const date=e.target.closest("#bdDays button[data-issue]");if(date){manualNorthDate=true;currentDate=date.dataset.issue;render();return}
 const bet=e.target.closest("[data-bd-bet]");if(bet&&doc){e.preventDefault();toggleBet(bet.dataset.bdBet,bet.dataset.bdMarket,bet.dataset.bdKey);return}
 if(e.target.id==="bdSlipSave"){saveSlip();return}
 if(e.target.id==="bdSlipPaper"){paperSlip();return}
 if(e.target.id==="bdSlipClear"){bdSlip.clear();renderMatches(rowsFor(currentDate));renderSlip();return}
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
