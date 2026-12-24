/* Research-only renderer. No orders, no automatic selection, no stake escalation. */
(function(root){
  "use strict";
  const esc=(v)=>String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  const valid=(n)=>typeof n==="number" && Number.isFinite(n);
  const percent=(n)=>valid(n)?n.toFixed(1)+"%":"—";
  const yen=(n)=>valid(n)?(n>=0?"+":"−")+"¥"+Math.abs(n).toFixed(2):"—";
  const parse=(s)=>Date.parse(s);
  const parseKick=(s)=>Date.parse(String(s??"").replace(" ","T")+"+08:00");
  function displayData(doc,day,now=Date.now()){
    const d=doc?.paper_combo;
    if(!d || d.version!=="paper-combo-v2")return {reason:"暂无已验证的当日组合 · 等待实时赛前留档",groups:[],n:0,min:1000};
    const elapsed=now-parse(d.at);
    if(!Number.isFinite(elapsed)||elapsed<0||elapsed>75*60*1000||d.state==="stale")return {reason:"数据快照已过期或未同步 · 暂不提供候选",groups:[],n:0,min:1000};
    const groups=(Array.isArray(d.groups)?d.groups:[]).filter(g=>g?.research_only===true&&
      Number.isInteger(g.size)&&g.size>=2&&g.size<=5&&g.stake===100&&
      (g.kind==="mixed"||g.kind==="uniform")&&(!day||g.day===day)&&
      Array.isArray(g.legs)&&g.legs.length===g.size&&new Set(g.legs.map(l=>l.fixture_id)).size===g.size&&
      g.legs.every(l=>l.fixture_id&&Array.isArray(l.selections)&&l.selections.length&&
       Number.isFinite(parseKick(l.kickoff))&&Number.isFinite(parse(l.cutoff))&&parse(l.cutoff)<=parseKick(l.kickoff)&&parse(l.cutoff)>now+20*60*1000&&
       Number.isFinite(parse(l.at))&&parse(l.at)<=now&&now-parse(l.at)<=75*60*1000));
    return {reason:groups.length?"模拟观察 · 未完成长期验证":(d.reason||"暂无通过筛选的跨场组合"),
      groups,n:d.validated_matches||0,min:d.minimum_matches||1000};
  }
  // Historical display is a reconstruction from archived pre-match selections, not a new lock.
  function historicalGroups(history,day,now=Date.now()){
    const today=new Intl.DateTimeFormat("sv-SE",{timeZone:"Asia/Shanghai",year:"numeric",month:"2-digit",day:"2-digit"}).format(new Date(now));
    const raw=Array.isArray(history?.listed)?history.listed:[];
    const picks=new Set(["主胜","平","客胜"]);
    const days=[...new Set(raw.map(r=>r.date).filter(d=>typeof d==="string"&&d>="2026-12-18"&&d<today))].sort();
    const requested=days.includes(day)?day:(typeof day==="string"&&day>="2026-12-18"?days.filter(d=>d<=day).at(-1):null);
    if(!requested)return {day:null,groups:[]};
    const distinct=new Map();
    raw.filter(r=>r.date===requested&&r.match_no&&r.home&&r.away&&Array.isArray(r.pick)&&picks.has(r.pick[0])).forEach(r=>{
      const old=distinct.get(r.match_no),rank=valid(r.confidence)?r.confidence:0;
      if(!old||rank>old.rank)distinct.set(r.match_no,{match_no:r.match_no,home:r.home,away:r.away,kickoff:r.kickoff,selection:r.pick[0],picks:[r.pick[0]],market:"胜平负",marketCode:"had",rank});
    });
    const rows=[...distinct.values()].sort((a,b)=>b.rank-a.rank||a.match_no.localeCompare(b.match_no,"zh-CN",{numeric:true}));
    const groups=[2,3,4].filter(n=>rows.length>=n).map(size=>({size,legs:rows.slice(0,size),label:"方向"}));
    // Retain actual historical mixed recommendation selections where the snapshot predates all kickoffs.
    const locked=Array.isArray(history?.mixed_recommendations)?history.mixed_recommendations:[];
    const labels={had:["主胜","平","客胜"],hhad:["让胜","让平","让负"]};
    const markets={had:"胜平负",hhad:"让球",ttg:"进球数",crs:"比分"};
    for(const size of [2,3,4]){
      const candidate=locked.filter(g=>g.day===requested&&g.size===size&&g.width===1&&Number.isFinite(parse(g.at))&&Array.isArray(g.legs)&&g.legs.length===size&&new Set(g.legs.map(l=>l.match_no)).size===size&&g.legs.every(l=>l.home&&l.away&&l.match_no&&markets[l.market]&&parse(g.at)<parseKick(l.kickoff)&&Array.isArray(l.picks)&&l.picks.length&&l.picks.every(i=>Number.isInteger(i)&&i>=0&&(labels[l.market]?.[i]!=null||(l.market==="ttg"&&i<=7)||(l.market==="crs"&&Array.isArray(l.labels)&&l.labels[i]!=null))))).sort((a,b)=>(b.score||0)-(a.score||0))[0];
      if(!candidate)continue;
      const group={size,label:new Set(candidate.legs.map(l=>l.market)).size>1?"混合":"同玩法",legs:candidate.legs.map(l=>({home:l.home,away:l.away,match_no:l.match_no,kickoff:l.kickoff,market:markets[l.market],marketCode:l.market,line:l.line,scoreLabels:l.labels,picks:l.picks.map(i=>labels[l.market]?.[i]??(l.market==="ttg"?(i===7?"7+球":i+"球"):l.labels[i])),selection:l.picks.map(i=>labels[l.market]?.[i]??(l.market==="ttg"?(i===7?"7+球":i+"球"):l.labels[i])).join(" / ")}))};
      const i=groups.findIndex(g=>g.size===size);if(i>=0)groups[i]=group;else groups.push(group);
    }
    return {day:requested,groups:groups.sort((a,b)=>a.size-b.size)};
  }
  const outcomeLabels={hit:"命中",miss:"未中",pending:"待结算",void:"作废"};
  function historicalLegOutcome(history,day,l){
    const rows=["draws","sale","listed","search"].flatMap(k=>Array.isArray(history?.[k])?history[k]:[])
      .filter(r=>r.match_no===l.match_no&&r.home===l.home&&r.away===l.away&&((r.date===day)||(r.kickoff&&l.kickoff&&r.kickoff===l.kickoff)));
    if(rows.some(r=>r.void===true||r.result==="作废"))return {state:"void",score:"作废"};
    const scores=[...new Set(rows.filter(r=>r.settled!==false&&/^[0-9]+[:：][0-9]+$/.test(String(r.score||""))).map(r=>String(r.score).replace("：",":")))];
    if(scores.length!==1)return {state:"pending",score:"—"};
    const score=scores[0],[h,a]=score.split(":").map(Number),diff=h-a;
    let actual;
    if(l.marketCode==="had")actual=diff>0?"主胜":diff<0?"客胜":"平";
    if(l.marketCode==="hhad"&&l.line!=null&&l.line!==""&&Number.isFinite(Number(l.line))){const gap=diff+Number(l.line);actual=gap>0?"让胜":gap<0?"让负":"让平";}
    if(l.marketCode==="ttg")actual=h+a>=7?"7+球":(h+a)+"球";
    if(l.marketCode==="crs"&&Array.isArray(l.scoreLabels))actual=l.scoreLabels.includes(score)?score:diff>0?"胜其他":diff<0?"负其他":"平其他";
    if(actual==null||!Array.isArray(l.picks))return {state:"pending",score};
    return {state:l.picks.includes(actual)?"hit":"miss",score,actual};
  }
  function historicalOutcome(history,day,g){
    const legs=g.legs.map(l=>historicalLegOutcome(history,day,l));
    const state=legs.some(l=>l.state==="void")?"void":legs.some(l=>l.state==="pending")?"pending":legs.every(l=>l.state==="hit")?"hit":"miss";
    return {state,legs};
  }
  function historicalStats(history,now=Date.now()){
    const today=new Intl.DateTimeFormat("sv-SE",{timeZone:"Asia/Shanghai",year:"numeric",month:"2-digit",day:"2-digit"}).format(new Date(now));
    const days=[...new Set((Array.isArray(history?.listed)?history.listed:[]).map(r=>r.date).filter(d=>typeof d==="string"&&d>="2026-12-18"&&d<today))].sort();
    const sizes={};
    for(const day of days)for(const g of historicalGroups(history,day,now).groups){
      const r=sizes[g.size]??={size:g.size,total:0,hit:0,miss:0,pending:0,void:0};
      r.total++;r[historicalOutcome(history,day,g).state]++;
    }
    return Object.values(sizes).sort((a,b)=>a.size-b.size);
  }
  function historicalStatsMarkup(history,now){
    const rows=historicalStats(history,now);
    return '<h3>历史推演统计 · 12月18日起</h3>'+ (rows.length?rows.map(r=>`<div class="paper-combo-leg"><div><b>${r.size}串1</b><small>共 ${r.total} 组 · 命中 ${r.hit} · 未中 ${r.miss}${r.pending?" · 待 "+r.pending:""}${r.void?" · 作废 "+r.void:""}</small></div><span>${r.hit+r.miss?(r.hit/(r.hit+r.miss)*100).toFixed(1)+"%":"—"}</span></div>`).join(""):'<p class="game-note">暂无可核对的历史推演样本。</p>')+'<p class="game-note">历史重组单独统计，未结算与作废不计入命中率；不同组可能重复场次。不计入真实比赛或模拟投入收益。</p>';
  }
  function historicalMarkup(history,day,now){
    const x=historicalGroups(history,day,now);
    if(!x.groups.length)return "";
    const card=g=>{const o=historicalOutcome(history,x.day,g);return `<details class="paper-combo-candidate paper-combo-featured paper-combo-compact"><summary><div class="paper-compact-main"><div class="paper-combo-group-title"><strong>${g.size}串1 · ${esc(g.label)}</strong><small class="paper-feature-badge paper-history-${o.state}">${outcomeLabels[o.state]}</small></div><div class="paper-compact-legs">${g.legs.map(l=>`<div class="paper-compact-leg"><b class="paper-compact-teams">${esc(l.home)} vs ${esc(l.away)}</b><b class="paper-compact-no">${esc(l.match_no)}</b><span>${esc(l.market)} ${esc(l.selection)}</span></div>`).join("")}</div></div><i class="paper-compact-chevron">›</i></summary><div class="paper-compact-detail">${g.legs.map((l,i)=>`<div class="paper-combo-leg"><div><b>${esc(l.home)} vs ${esc(l.away)}</b><small>${esc(l.match_no)} · ${esc(l.market)} · 赛果 ${esc(o.legs[i].score)}</small></div><div><span>${esc(l.selection)}</span><small class="paper-history-text-${o.legs[i].state}">${outcomeLabels[o.legs[i].state]}</small></div></div>`).join("")}<p class="game-note">按既有预测留档重组，不按赛果选取，不计入新模型的真实战绩。</p></div></details>`;};
    const first=x.groups[0],others=x.groups.slice(1);
    return `<div class="paper-combo-status"><small>${x.day===day?"":"所选日暂无合格组合 · 最近 "} ${esc(x.day)} 历史推演 · 非当天推荐</small></div>${card(first)}<details class="paper-combo-others"><summary>其他观察组合 <small>${others.length} 组</small></summary>${[2,3,4,5].map(n=>`<details class="paper-combo-size"><summary><strong>${n}串1 · 其他组合</strong><small>${others.filter(g=>g.size===n).length||"暂无"}</small></summary>${others.filter(g=>g.size===n).map(card).join("")||'<p class="game-note">该尺寸资料不足，不补造场次。</p>'}</details>`).join("")}</details><details class="paper-combo-why"><summary>模拟规则</summary><p class="game-note">历史推演仅展示旧数据，不是真实赛前优选、未结算的实时推荐，也不进入新模拟账本。</p></details>`;
  }
  function markup(doc,day,now,history){
    const x=displayData(doc,day,now);
    if(!x.groups.length){const prior=historicalMarkup(history,day,now??Date.now());if(prior)return prior;}
    const card=(g,highlight)=>`<details class="paper-combo-candidate paper-combo-compact ${highlight?"paper-combo-featured":""}"><summary><div class="paper-compact-main"><div class="paper-combo-group-title"><strong>${g.size}串1 · ${g.kind==="mixed"?"混合":"同玩法"}</strong><small class="${highlight?"paper-feature-badge":""}">${highlight?"优选":"其他候选"}</small></div><div class="paper-compact-legs">${g.legs.map(l=>`<div class="paper-compact-leg"><b class="paper-compact-teams">${esc(l.home)} vs ${esc(l.away)}</b><b class="paper-compact-no">${esc(l.match_no)}</b><span>${esc(l.market_name)} ${l.selections.map(esc).join(" / ")}</span></div>`).join("")}</div></div><i class="paper-compact-chevron">›</i></summary><div class="paper-compact-detail">${g.legs.map(l=>`<div class="paper-combo-leg"><div><b>${esc(l.home)} vs ${esc(l.away)}</b><small>${esc(l.match_no)} · ${esc(l.market_name)}${l.line==null?"":" ("+esc(l.line)+")"}</small></div><span>${l.selections.map(esc).join(" / ")}</span></div><p class="game-note">${esc(l.route)} · ${esc(l.route_reason)}</p>`).join("")}<div class="paper-combo-metrics"><div>模型假设净收益<b>${yen(g.model_net)}</b></div><div>收缩情景净收益<b>${yen(g.stress_net)}</b></div><div>假设全部命中<b>${percent(g.illustrative_cover)}</b></div></div><p class="game-note">纸面假设，未通过长期收益验证；不代表实际收益。</p></div></details>`;
    const featured=x.groups.filter(g=>g.featured===true&&g.size<=4).sort((a,b)=>a.size-b.size||b.illustrative_cover-a.illustrative_cover).slice(0,4);
    const first=featured[0];
    const others=x.groups.filter(g=>g!==first);
    const primary=first?card(first,true):'<p class="game-note">暂无合格观察组合</p>';
    const cards=[2,3,4,5].map(size=>{
      const sorted=others.filter(g=>g.size===size).sort((a,b)=>b.illustrative_cover-a.illustrative_cover);
      const c=sorted.map(g=>card(g,g.featured===true)).join("");
      return `<details class="paper-combo-size"><summary><strong>${size}串1 · 其他组合</strong><small>${sorted.length?sorted.length+"组":"暂无"}</small></summary>${c||'<p class="game-note">没有其他符合筛选条件的方案。</p>'}</details>`;
    }).join("");
    return `<div class="paper-combo-status"><small>${featured.length?"模拟观察 · 未通过长期收益验证":esc(x.reason)}</small></div>
      ${primary}<details class="paper-combo-others"><summary>其他观察组合 <small>${others.length} 组</small></summary>${cards}</details><details class="paper-combo-why"><summary>模拟规则</summary><p class="game-note">${esc(x.n)}/${esc(x.min)} 场真实验证。固定模拟 ¥100，不单打、不叠加、不翻倍追亏。资料不足时跳过。无真实交易。</p></details>`;
  }
  if(typeof module!=="undefined"&&module.exports){module.exports={displayData,markup,historicalGroups,historicalOutcome,historicalStats,historicalStatsMarkup};return;}
  let heightObserver;
  function matchRankHeight(){
    heightObserver?.disconnect();
    const panel=document.getElementById("paperComboPanel"),list=document.getElementById("saleList");
    if(!panel||!list)return;
    const match=()=>{const ranked=[...list.querySelectorAll(".compact.ranked")],closed=ranked.find(r=>!r.open&&r.getBoundingClientRect().height>0),summary=ranked[0]?.querySelector("summary"),h=closed?.getBoundingClientRect().height||summary?.getBoundingClientRect().height;if(h>0)panel.style.setProperty("--paper-ranked-height",h+"px");else panel.style.removeProperty("--paper-ranked-height");};
    match();requestAnimationFrame(match);
    if(typeof ResizeObserver!=="undefined"){heightObserver=new ResizeObserver(match);heightObserver.observe(list);const summary=list.querySelector(".compact.ranked>summary");if(summary)heightObserver.observe(summary);}
  }
  root.PaperCombo={renderStats:function(history,now){for(const id of ["jcHistoryComboStatBody","jcHistoryComboAuditBody"]){const el=document.getElementById(id);if(el)el.innerHTML=historicalStatsMarkup(history,now);}},render:function(doc,day,now,history){
    const el=document.getElementById("paperComboBody");
    if(el){el.innerHTML=markup(doc,day,now,history);matchRankHeight();}
    root.PaperCombo.renderStats(history,now);
  }};
})(typeof globalThis!=="undefined"?globalThis:this);
