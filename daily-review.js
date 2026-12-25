// Only the new prospective observation epoch is visible. Missing timestamps
// or official cutoffs are not reconstructed from match results.
const RESEARCH_EPOCH="V150-2026-12-24";
const RESEARCH_EPOCH_AT="2026-12-24T14:56:00+08:00";
function epochTime(value){
  if(typeof value!=="string"||!value.trim())return NaN;
  const s=value.trim();
  return Date.parse(/^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?$/.test(s)?s.replace(" ","T")+"+08:00":s);
}
function isResearchEpoch(doc){
  return doc?.research_epoch===RESEARCH_EPOCH && epochTime(doc.epoch_started_at)===epochTime(RESEARCH_EPOCH_AT);
}
function researchCutoff(row){
  return epochTime(row?.official_cutoff??row?.cutoff_at??row?.cutoff??row?.sale_cutoff);
}
function researchLock(row,at=row?.locked_at??row?.prediction_at??row?.at){
  if(!isResearchEpoch(row)||row.sale_verified!==true||!row.official_match_id||row.forecast_version!==150||!row.forecast_revision)return false;
  const lock=epochTime(at),cutoff=researchCutoff(row),kick=epochTime(row?.kickoff);
  const times=[row.quote_at,row.sale_source_at,row.forecast_at].map(epochTime);
  return [lock,cutoff,kick,...times].every(Number.isFinite)&&
    Math.min(...times)>=epochTime(RESEARCH_EPOCH_AT)&&Math.max(...times)<=lock&&lock<cutoff&&cutoff<=kick&&lock-Math.min(...times)<=15*60*1000;
}
function explicitTime(value){
  return typeof value==="string"&&/(?:Z|[+-]\d{2}:\d{2})$/.test(value)?epochTime(value):NaN;
}
function externalQuoteReady(a,now=Date.now()){
  if(!a||a.schema!=="v150-external-quote-audit-v1"||a.eligible!==true||a.status!=="comparable"||
     !Number.isInteger(a.source_count)||a.source_count<2||!Number.isFinite(a.max_age_seconds)||a.max_age_seconds<0)return false;
  const at=explicitTime(a.checked_at);
  return Number.isFinite(at)&&at<=now&&now-at+1000*a.max_age_seconds<=48*3600000;
}
function freshResearchOffer(row,now=Date.now()){
  if(!isResearchEpoch(row)||row.sale_verified!==true||!row.official_match_id||row.forecast_version!==150||!row.forecast_revision)return false;
  if(row.started||row.result||row.void)return false;
  if(Object.prototype.hasOwnProperty.call(row,"external_quote_audit")&&!externalQuoteReady(row.external_quote_audit,now))return false;
  const times=[row.quote_at,row.sale_source_at,row.forecast_at].map(epochTime),cutoff=researchCutoff(row),kick=epochTime(row.kickoff);
  const prices=row.odds?[row.odds.home,row.odds.draw,row.odds.away]:row.lottery_pools?.had?.prices;
  return [cutoff,kick,...times].every(Number.isFinite)&&Math.min(...times)>=epochTime(RESEARCH_EPOCH_AT)&&Math.max(...times)<=now&&
    now<cutoff&&cutoff<=kick&&now-Math.min(...times)<=40*60*1000&&Array.isArray(prices)&&prices.length===3&&prices.every(p=>typeof p==="number"&&Number.isFinite(p)&&p>1);
}
function exactResearchMatch(a,b){
  return Boolean(a&&b&&a.match_no&&a.kickoff&&a.home&&a.away&&
    a.match_no===b.match_no&&a.kickoff===b.kickoff&&a.home===b.home&&a.away===b.away&&
    (!a.official_match_id||!b.official_match_id||String(a.official_match_id)===String(b.official_match_id))&&
    (!a.api_fixture_id||!b.api_fixture_id||String(a.api_fixture_id)===String(b.api_fixture_id)));
}
function lockedMarketRecord(r){
  return researchLock(r,r?.goal?.at??null)||researchLock(r,r?.line?.at??null)||researchLock(r,r?.rank_goal?.at??null)||researchLock(r,r?.rank_line?.at??null);
}
function researchTicket(t){
  return Array.isArray(t?.legs)&&t.legs.length>=2&&t.legs.every(l=>researchLock(l,l.locked_at??l.at??t.locked_at??t.at))&&
    new Set(t.legs.map(l=>String(l.official_match_id))).size===t.legs.length;
}
function confirmationMetadata(r,anchor=r,now=Date.now()){
  if(r?.official_confirmation!==true||typeof r.official_issue!=="string"||!r.official_issue.trim())return false;
  let src;try{src=new URL(r.result_source)}catch{return false;}
  if(src.protocol!=="https:"||!["sporttery.cn","www.sporttery.cn"].includes(src.hostname)||src.username||src.password||src.port&&src.port!=="443")return false;
  const at=explicitTime(r.confirmed_at),cut=researchCutoff(anchor),kick=epochTime(anchor?.kickoff);
  if(anchor?.official_issue&&anchor.official_issue!==r.official_issue)return false;
  return [at,cut,kick].every(Number.isFinite)&&cut<=kick&&cut<=at&&at<=now;
}
function officialResultEvidence(r,now=Date.now()){
  if(!confirmationMetadata(r,r,now))return false;
  if(r.void===true||r.result==="void")return (r.result==null||r.result==="void")&&!r.score;
  if(explicitTime(r.confirmed_at)<epochTime(r.kickoff)||!/^\d{1,2}:\d{1,2}$/.test(r.score||""))return false;
  const [h,a]=r.score.split(":").map(Number);
  return r.result===(h>a?"主胜":h===a?"平":"客胜");
}
function safeResearchResult(r){
  if(!r||officialResultEvidence(r)||!["score","result","void","settled","hit","hit_dual"].some(k=>r[k]!=null&&r[k]!==false))return r;
  const clean={...r};
  for(const key of ["score","result","half","void","hit","hit_dual","official_confirmation","result_source","confirmed_at","settled_at"])delete clean[key];
  if("settled" in clean)clean.settled=false;
  return clean;
}
function officialTicketEvidence(t,now=Date.now()){
  if(!researchTicket(t)||t.official_confirmation!==true||!Array.isArray(t.official_results)||t.official_results.length!==t.legs.length)return false;
  const ids=new Set(t.official_results.map(r=>String(r.api_fixture_id)));
  return ids.size===t.legs.length&&t.legs.every(l=>l.api_fixture_id&&t.official_results.some(r=>String(r.api_fixture_id)===String(l.api_fixture_id)&&confirmationMetadata(r,l,now)&&(t.void===true||explicitTime(r.confirmed_at)>=epochTime(l.kickoff))));
}
function safeResearchTicket(t){
  if((t.settled||t.hit!=null||t.void)&&!officialTicketEvidence(t)){
    const clean={...t,settled:false};
    for(const key of ["hit","hit_dual","void","official_confirmation","official_results","settled_at"])delete clean[key];
    return clean;
  }
  return t;
}
// Only display ledger totals that reconcile to valid locks and confirmed results.
// Preserve original ledger data; do not silently reconstruct balances.
function auditedResearchLedger(ledger,now=Date.now()){
  if(!isResearchEpoch(ledger)||!Array.isArray(ledger.orders))return {orders:[],totalsOk:false};
  const good=ledger.orders.filter(o=>{
    if(!isResearchEpoch(o)||!Array.isArray(o.legs)||!o.legs.length||!o.legs.every(l=>researchLock(l))||
       new Set(o.legs.map(l=>String(l.official_match_id))).size!==o.legs.length||
       ![o.stake,o.payout].every(Number.isFinite)||o.stake<=0||o.payout<0)return false;
    const at=epochTime(o.time??o.locked_at),lock=Math.max(...o.legs.map(l=>epochTime(l.locked_at))),cut=Math.min(...o.legs.map(researchCutoff));
    if(![at,lock,cut].every(Number.isFinite)||lock>at||at>=cut||at>now)return false;
    if(o.status==="待结算")return o.payout===0;
    if(!o.legs.every(l=>officialResultEvidence(l,now)))return false;
    if(o.status==="未中")return o.payout===0;
    if(o.status==="退回")return o.legs.every(l=>l.void===true||l.result==="void")&&Math.round(o.payout*100)===Math.round(o.stake*100);
    return o.status==="中奖"&&o.payout>0;
  });
  const cents=x=>Math.round(x*100);
  const amounts=["initial","balance","invested","payout"].every(k=>Number.isFinite(ledger[k])&&ledger[k]>=0);
  const totalsOk=amounts&&good.length===ledger.orders.length&&
      cents(ledger.balance)===cents(ledger.initial)-cents(ledger.invested)+cents(ledger.payout)&&
      good.reduce((n,o)=>n+cents(o.stake),0)===cents(ledger.invested)&&
      good.reduce((n,o)=>n+cents(o.payout),0)===cents(ledger.payout);
  return {orders:good,totalsOk};
}
function cleanResearchHistory(h){
  if(!isResearchEpoch(h))return null;
  const c={...h};
  for(const k of ["sale","listed","primary","secondary","score_locks","api_predictions"]){
    c[k]=(Array.isArray(h[k])?h[k]:[]).filter(r=>researchLock(r)).map(safeResearchResult);
  }
  c.market_locks=(Array.isArray(h.market_locks)?h.market_locks:[]).filter(lockedMarketRecord).map(r=>({
    ...r,goal:researchLock(r,r.goal?.at??null)?r.goal:undefined,line:researchLock(r,r.line?.at??null)?r.line:undefined,
    rank_goal:researchLock(r,r.rank_goal?.at??null)?r.rank_goal:undefined,rank_line:researchLock(r,r.rank_line?.at??null)?r.rank_line:undefined,
    fallback:undefined
  })).map(safeResearchResult);
  c.parlays=(Array.isArray(h.parlays)?h.parlays:[]).filter(researchTicket).map(safeResearchTicket);
  c.mixed_recommendations=(Array.isArray(h.mixed_recommendations)?h.mixed_recommendations:[]).filter(researchTicket).map(safeResearchTicket);
  const locked=[...c.sale,...c.listed,...c.primary,...c.secondary,...c.market_locks,...c.score_locks,...c.mixed_recommendations.flatMap(t=>t.legs),...c.parlays.flatMap(t=>t.legs)];
  const matched=r=>locked.some(x=>exactResearchMatch(x,r));
  c.draws=(Array.isArray(h.draws)?h.draws:[]).filter(matched).map(safeResearchResult);
  c.search=(Array.isArray(h.search)?h.search:[]).filter(matched).map(safeResearchResult);
  // Keep a previously saved SVG poster. Reconstructed comparison rows are not inputs.
  c.daily_posters={};
  for(const [day,poster] of Object.entries(h.daily_posters||{})){
    if(poster&&poster.day===day&&typeof poster.source==="string"&&poster.source.includes("<svg"))c.daily_posters[day]=poster;
  }
  c.mixed_replay=[];
  return c;
}
function issueDate(row){
  const day=row.kickoff?.slice(0,10)||row.date;
  const weekday="日一二三四五六".indexOf(row.match_no?.[1]);
  if(!day||weekday<0)return day||"";
  const delta=(new Date(day+"T00:00:00Z").getUTCDay()-weekday+7)%7;
  if(!Number.isFinite(delta))return "";
  return delta===0?day:delta===1?shiftDay(day,-1):"";
}

function shiftDay(key, delta) {
  const parts = String(key).split("-").map(Number);
  const day = new Date(Date.UTC(parts[0], parts[1] - 1, parts[2]));
  day.setUTCDate(day.getUTCDate() + delta);
  return day.toISOString().slice(0, 10);
}

function savedRow(group,r,history=storedHistory) {
  if(!isResearchEpoch(history)||group==="mixed_replay")return undefined;
  return (history?.[group]||[]).find(x=>exactResearchMatch(x,r)&&
    (group==="draws"||group==="market_locks"&&lockedMarketRecord(x)||researchLock(x)));
}

function reviewData(r,history=storedHistory) {
  const find=group=>savedRow(group,r,history);
  const sale = find("sale");
  const listed = find("listed");
  const markets = find("market_locks");
  const scores = find("score_locks")?.picks || [];
  const single = typeof sale?.single==="string" ? sale.single : listed?.pick?.[0];
  const dual = sale?.dual || listed?.dual || [];
  const warn = sale?.draw_warning ?? listed?.draw_warning;
  const line = markets?.line && researchLock(markets,markets.line.at??null)?markets.line:undefined;
  const span = markets?.goal && researchLock(markets,markets.goal.at??null)?markets.goal.span:undefined;
  const [h,a] = String(r.score||"").split(":").map(Number);
  const done = !r.void && officialResultEvidence(r);
  const diff = h-a+Number(line?.value);
  const result = h>a?"主胜":h===a?"平":"客胜";
  const fields = [
    ["单向", single, single===result],
    ["双向", dual.length===2 ? dual.join(" / ") : "", dual.includes(result)],
    [line?"让球 "+(line.value>0?"+":"")+line.value:"让球", line && ["让胜","让平","让负"][line.pick], line?.pick===(diff>0?0:diff===0?1:2)],
    ["进球数", Number.isInteger(span)?span+"–"+(span===6?"7+":span+1)+" 球":"", Math.min(7,h+a)===span || Math.min(7,h+a)===span+1],
    ["比分", scores.map(([x,y])=>x+":"+y).join(" / "), scores.some(([x,y])=>x===h && y===a)]
  ];
  const settled = fields.filter(f=>done && f[1]);
  const hits = settled.filter(f=>f[2]).length;
  return {fields,done,hits,total:settled.length,warn,line,listed:Boolean(listed),scores};
}

function reviewCounts(reviews){
  return ["单向","双向","让球","进球数","比分前三"].map((label,i)=>{
    const picks=reviews.filter(x=>x.done && x.fields[i][1]);
    return {label,hits:picks.filter(x=>x.fields[i][2]).length,count:picks.length};
  });
}

// Use the actual site palette in the browser and the same CSS declarations in the scheduled scan.
function posterPalette(theme){
  const keys=["bg","panel","tile","line","gold","soft","muted","white","glow","far-glow"];
  if(typeof document!=="undefined"){
    const style=getComputedStyle(document.documentElement);
    return Object.fromEntries(keys.map(key=>[key,style.getPropertyValue("--"+key).trim()]));
  }
  const css=require("node:fs").readFileSync(require("node:path").join(__dirname,"compact.css"),"utf8");
  const block=css.split(`:root[data-theme="${theme}"]`)[1].split("}")[0];
  return Object.fromEntries([...block.matchAll(/--([a-z-]+)\s*:\s*(#[a-f0-9]+)/gi)].map(m=>[m[1],m[2]]));
}

// Both the scheduled scan and the in-app image use the same dated, pre-match records.
function reviewGames(day,history){
  const games=new Map();
  history=cleanResearchHistory(history);
  if(!history)return games;
  for(const group of ["sale","draws","listed","market_locks","score_locks"]){
    for(const r of history[group]||[]){
      if(!r.match_no || !r.kickoff || issueDate(r)!==day)continue;
      const old=games.get(r.match_no);
      if(!old || r.void || r.score || !old.score)games.set(r.match_no,r);
    }
  }
  return games;
}
function dailyPoster(day,history,theme="amber"){
  if(!isResearchEpoch(history))return null;
  if(!/^\d{4}-\d{2}-\d{2}$/.test(day))return null;
  const games=reviewGames(day,history);
  const cards=[...games.values()].sort((a,b)=>a.match_no.localeCompare(b.match_no)).map(r=>({r,...reviewData(r,history)}));
  const results=cards.filter(c=>c.done);
  if(!results.length)return null;
  const stats=reviewCounts(results);
  const gamesWithPicks=results.filter(c=>c.total);
  const pending=cards.filter(c=>!c.done && !c.r.void).length;
  const voided=cards.length-results.length-pending;
  const [year,month,date]=day.split("-");
  const week="日一二三四五六"[new Date(day+"T00:00:00Z").getUTCDay()];
  const colors=posterPalette(theme);
  const {bg,panel,tile,line:border,gold,soft,muted,white,glow}=colors;
  const mint="#65e6ae";
  const svg=[];
  function box(x,y,w,h,fill,rad=18,stroke="none"){
    svg.push(`<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${rad}" fill="${fill}" stroke="${stroke}" stroke-width="2"/>`);
  }
  function text(x,y,value,size,color=white,weight=600,anchor="start",maxWidth=990){
    const width=[...String(value)].reduce((a,c)=>a+(c.charCodeAt(0)>255?1:.62),0);
    const px=Math.min(size,Math.floor(maxWidth/Math.max(width,1)));
    const escaped=String(value).replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;");
    svg.push(`<text x="${x}" y="${y}" font-size="${px}" fill="${color}" font-weight="${weight}" text-anchor="${anchor}">${escaped}</text>`);
  }
  function panelBox(y,height){
    box(36,y,1008,height,panel,46,border);
    box(36,y,1008,height,"url(#sheet)",46);
  }
  svg.push(`<rect width="1080" height="1290" fill="url(#sky)"/><rect width="1080" height="1640" fill="url(#warm)"/>`);
  text(52,95,"AI",50,white,850);
  text(115,95,"预测",50,gold,800);
  text(1027,92,year+"."+month+"."+date+"   周"+week,34,soft,550,"end");
  box(40,137,1000,2,border,0);
  text(48,233,"赛事复盘",64,white,780);
  const status=["完赛 "+results.length+" 场",pending?"待赛果 "+pending+" 场":"",voided?"作废 "+voided+" 场":""].filter(Boolean);
  text(1028,228,status.join("  ·  "),32,soft,550,"end",650);
  panelBox(287,166);
  stats.forEach(({hits,count,label},i)=>{
    const x=137+i*201;
    if(i)box(x-101,322,2,95,border,0);
    text(x,352,label,31,soft,500,"middle");
    text(x,415,count?hits+"/"+count:"—",51,gold,750,"middle");
  });
  let y=482;
  for(const {r,fields,scores,listed,warn,hits,total,line} of results){
    const [h,a]=r.score.split(":").map(Number);
    const outcome=h>a?"主胜":h===a?"平局":"客胜";
    const hasScores=scores.length>0;
    const height=total?(hasScores?695:599):259;
    panelBox(y,height);
    text(78,y+63,[r.match_no,r.league].filter(Boolean).join(" · "),30,soft,500,"start",310);
    if(listed)text(397,y+63,"上榜",29,gold);
    if(warn)text(508,y+63,"赛前防平",29,gold);
    text(1001,y+63,r.kickoff.slice(5,16),29,soft,500,"end");
    text(78,y+150,r.home,47,white,700,"start",350);
    text(540,y+157,r.score,68,gold,800,"middle",199);
    text(1001,y+150,r.away,47,white,700,"end",350);
    const actual=[outcome,(h+a)+" 球",r.half?"半场 "+r.half:""];
    text(78,y+216,actual.filter(Boolean).join("  ·  "),30,soft,500);
    text(1001,y+216,total?"命中 "+hits+"/"+total+" 项":"无赛前推荐",30,soft,500,"end");
    if(total){
      box(70,y+250,940,hasScores?360:264,tile,32);
      box(70,y+250,940,hasScores?360:264,"url(#body)",32);
      fields.slice(0,4).forEach(([label,value,hit],i)=>{
        const baseline=y+306+60*i;
        text(101,baseline,label,32,soft,500);
        text(333,baseline,value||"未推荐",34,value?white:muted,600);
        if(value)text(973,baseline,hit?"✓ 命中":"× 未中",31,hit?mint:soft,600,"end");
      });
      if(hasScores){
        box(102,y+518,870,2,border,0);
        text(101,y+578,"比分",32,soft,500);
        scores.slice(0,3).forEach(([x,z],i)=>{
          const exact=x+":"+z;
          text(333+155*i,y+555,["首选","次选","第三"][i],25,soft,500);
          text(333+155*i,y+593,exact,34,exact===r.score?mint:white,700);
        });
        text(973,y+578,fields[4][2]?"✓ 命中":"× 未中",31,fields[4][2]?mint:soft,600,"end");
      }
      const hitNames=fields.flatMap(([,value,hit],i)=>value&&hit?[stats[i].label]:[]);
      let note=hitNames.length?"命中项目　"+hitNames.join("、"):"有记录的赛前推荐均未命中";
      if(fields[0][1] && !fields[0][2] && fields[1][2])note="单向未中，双向覆盖了"+outcome+"。";
      else if(fields[2][1] && !fields[2][2]){
        const adjusted=h-a+Number(line.value);
        note="主队"+(h>a?"净胜 "+(h-a)+" 球":h<a?"净负 "+(a-h)+" 球":"战平")+"，让球后为"+(adjusted===0?"让平":adjusted>0?"让胜":"让负")+"，赛前选的是"+fields[2][1]+"。";
      }
      text(79,y+height-34,note,29,soft,500,"start",924);
    }
    y+=height+27;
  }
  const tickets=(history.mixed_recommendations||[]).filter(t=>t.day===day&&researchTicket(t));
  const settled=tickets.map(t=>t.legs.map(l=>{
    const r=games.get(l.match_no);
    if(!r || l.home!==r.home || l.away!==r.away || r.kickoff!==l.kickoff || r.void || !/^\d+:\d+$/.test(r.score))return null;
    const [h,a]=r.score.split(":").map(Number);
    const delta=h-a+(l.market==="hhad"?Number(l.line):0);
    const actual=l.market==="crs"?l.labels?.indexOf(r.score):l.market==="ttg"?Math.min(7,h+a):delta>0?0:delta===0?1:2;
    return l.picks.includes(actual);
  })).filter(legs=>legs.length && !legs.includes(null));
  const extra=results.filter(c=>c.fields[0][1]&&!c.fields[0][2]&&c.fields[1][2]).length;
  const draws=results.filter(c=>c.warn);
  const lines=[`赛前有推荐 ${gamesWithPicks.length} 场，双向比单向多覆盖 ${extra} 场。`];
  if(draws.length)lines.push(`赛前提醒防平 ${draws.length} 场，其中 ${draws.filter(({r})=>r.score.split(":")[0]===r.score.split(":")[1]).length} 场打平。`);
  if(settled.length)lines.push(`组合复盘　已结算 ${settled.length} 组，全部场次命中 ${settled.filter(legs=>legs.every(Boolean)).length} 组。`);
  const summaryHeight=120+lines.length*50;
  panelBox(y,summaryHeight);
  text(80,y+65,"本期小结",37,white,750);
  lines.forEach((v,i)=>text(80,y+122+50*i,v,29,soft,500,"start",916));
  y+=summaryHeight;
  text(540,y+62,"按体彩编号日汇总 · 仅统计有赛前记录的已完赛项目",26,muted,500,"middle");
  text(540,y+109,"AI 预测    /    "+day+"    /    仅供赛事复盘",24,gold,600,"middle");
  const height=y+159;
  const source=`<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="${height}" viewBox="0 0 1080 ${height}" font-family="-apple-system, BlinkMacSystemFont, PingFang SC, Microsoft YaHei, sans-serif">
    <defs>
      <radialGradient id="sky" cx="82%" cy="0%" r="74%"><stop stop-color="${glow}"/><stop offset="1" stop-color="${glow}" stop-opacity="0"/></radialGradient>
      <radialGradient id="warm" cx="12%" cy="49%" r="49%"><stop stop-color="${colors["far-glow"]}"/><stop offset="1" stop-color="${colors["far-glow"]}" stop-opacity="0"/></radialGradient>
      <linearGradient id="sheet" x2=".7" y2=".7"><stop stop-color="white" stop-opacity=".044"/><stop offset="1" stop-color="white" stop-opacity="0"/></linearGradient>
      <linearGradient id="body" x2="1" y2=".3"><stop stop-color="${gold}" stop-opacity=".05"/><stop offset="1" stop-color="white" stop-opacity=".012"/></linearGradient>
    </defs>
    <rect width="1080" height="${height}" fill="${bg}"/>${svg.join("\n")}</svg>`;
  return {source,height,theme};
}

// One finished issue, one poster. Keep only five Beijing calendar dates.
function reviewToday(){
  return new Intl.DateTimeFormat("sv-SE",{timeZone:"Asia/Shanghai",year:"numeric",month:"2-digit",day:"2-digit"}).format(new Date());
}
function withinReviewDays(day,days,today=reviewToday()){
  return Boolean(day && day>=shiftDay(today,1-days) && day<=today);
}
function showRankHistory(day,today=reviewToday()){
  return Boolean(day && day>=shiftDay(today,-14));
}
function completedReview(day,history,today=reviewToday()){
  if(!withinReviewDays(day,5,today))return false;
  const games=[...reviewGames(day,history).values()];
  return games.some(r=>!r.void && /^\d+:\d+$/.test(r.score)) &&
    games.every(r=>r.void || /^\d+:\d+$/.test(r.score));
}
function savedReviewPoster(day,history,today=reviewToday()){
  const poster=history?.daily_posters?.[day];
  return Boolean(withinReviewDays(day,5,today) && poster?.day===day && typeof poster.source==="string" && poster.source.includes("<svg"));
}
function latestReviewDay(history,today=reviewToday()){
  const days=[...new Set([...(history.draws||[]),...(history.sale||[]),...Object.keys(history.daily_posters||{})].map(day=>typeof day==="string"?day:issueDate(day)))];
  return days.filter(day=>completedReview(day,history,today)||savedReviewPoster(day,history,today)).sort().at(-1);
}
function retainDailyPosters(history,today=reviewToday(),theme="amber"){
  const posters={};
  const previous=history?.daily_posters||{};
  for(let offset=4;offset>=0;offset--){
    const day=shiftDay(today,-offset);
    if(completedReview(day,history,today)){
      const poster=dailyPoster(day,history,theme);
      if(poster){posters[day]={day,...poster};continue;}
    }
    if(savedReviewPoster(day,{daily_posters:previous},today))posters[day]=previous[day];
  }
  return posters;
}

if(typeof module!=="undefined")module.exports={RESEARCH_EPOCH,RESEARCH_EPOCH_AT,isResearchEpoch,researchLock,researchTicket,freshResearchOffer,externalQuoteReady,officialResultEvidence,officialTicketEvidence,auditedResearchLedger,cleanResearchHistory,dailyPoster,reviewData,reviewCounts,issueDate,latestReviewDay,withinReviewDays,showRankHistory,completedReview,retainDailyPosters};
if(typeof module!=="undefined" && require.main===module){
  const history=JSON.parse(require("node:fs").readFileSync(0,"utf8"));
  process.stdout.write(JSON.stringify(retainDailyPosters(history,process.argv[2]||reviewToday(),process.argv[3]||"amber")));
}
