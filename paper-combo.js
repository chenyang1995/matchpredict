/* Research-only renderer. No orders, no automatic selection, no stake escalation. */
(function(root){
  "use strict";
  const esc=(v)=>String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  const valid=(n)=>typeof n==="number" && Number.isFinite(n);
  const percent=(n)=>valid(n)?n.toFixed(1)+"%":"—";
  const yen=(n)=>valid(n)?(n>=0?"+":"−")+"¥"+Math.abs(n).toFixed(2):"—";
  const parse=(s)=>Date.parse(s);
  const parseKick=(s)=>Date.parse(String(s??"").replace(" ","T")+"+08:00");
  const epoch="V150-2026-12-24",epochAt=Date.parse("2026-12-24T14:56:00+08:00");
  function displayData(doc,day,now=Date.now()){
    if(doc?.research_epoch!==epoch||parse(doc.epoch_started_at)!==epochAt)return {reason:"暂无符合条件赛前观察",groups:[],n:0,min:1000};
    const d=doc?.paper_combo;
    if(!d || d.version!=="paper-combo-v2")return {reason:"暂无符合条件赛前观察",groups:[],n:0,min:1000};
    const elapsed=now-parse(d.at);
    if(parse(d.at)<epochAt||!Number.isFinite(elapsed)||elapsed<0||elapsed>75*60*1000||d.state==="stale")return {reason:"数据快照已过期或未同步 · 暂不提供候选",groups:[],n:0,min:1000};
    const groups=(Array.isArray(d.groups)?d.groups:[]).filter(g=>g?.research_only===true&&
      Number.isInteger(g.size)&&g.size>=2&&g.size<=5&&g.stake===100&&
      (g.kind==="mixed"||g.kind==="uniform")&&(!day||g.day===day)&&
      Array.isArray(g.legs)&&g.legs.length===g.size&&new Set(g.legs.map(l=>l.fixture_id)).size===g.size&&
      g.legs.every(l=>l.fixture_id&&Array.isArray(l.selections)&&l.selections.length&&
       Number.isFinite(parseKick(l.kickoff))&&Number.isFinite(parse(l.cutoff))&&parse(l.cutoff)<=parseKick(l.kickoff)&&parse(l.cutoff)>now+20*60*1000&&
       Number.isFinite(parse(l.at))&&parse(l.at)>=epochAt&&parse(l.at)<parse(l.cutoff)&&parse(l.at)<=now&&now-parse(l.at)<=15*60*1000&&
       typeof l.input_revision==="string"&&l.input_revision.length>0&&Number.isFinite(parse(l.forecast_at))&&parse(l.forecast_at)>=epochAt&&parse(l.forecast_at)<=now&&parse(l.forecast_at)<parse(l.cutoff)&&now-parse(l.forecast_at)<=15*60*1000));
    return {reason:groups.length?"模拟观察 · 未完成长期验证":(d.reason||"暂无通过筛选的跨场组合"),
      groups,n:d.validated_matches||0,min:d.minimum_matches||1000};
  }
  function markup(doc,day,now){
    const x=displayData(doc,day,now);

    const card=(g,highlight)=>`<details class="paper-combo-candidate paper-combo-compact ${highlight?"paper-combo-featured":""}"><summary><div class="paper-compact-main"><div class="paper-combo-group-title"><strong>${g.size}串1 · ${g.kind==="mixed"?"混合":"同玩法"}</strong><small class="${highlight?"paper-feature-badge":""}">${highlight?"优选":"其他候选"} · 组合分 ${Number(g.score??g.illustrative_cover??0).toFixed(1)}</small></div><div class="paper-compact-legs">${g.legs.map(l=>`<div class="paper-compact-leg"><b class="paper-compact-teams">${esc(l.home)} vs ${esc(l.away)}</b><b class="paper-compact-no">${esc(l.match_no)}</b><span>${esc(l.market_name)} ${l.selections.map(esc).join(" / ")}</span></div>`).join("")}</div></div><i class="paper-compact-chevron">›</i></summary><div class="paper-compact-detail">${g.legs.map(l=>`<div class="paper-combo-leg"><div><b>${esc(l.home)} vs ${esc(l.away)}</b><small>${esc(l.match_no)} · ${esc(l.market_name)}${l.line==null?"":" ("+esc(l.line)+")"}</small></div><span>${l.selections.map(esc).join(" / ")}</span></div><p class="game-note">${esc(l.route)} · ${esc(l.route_reason)}</p>`).join("")}<div class="paper-combo-metrics"><div>模型假设净收益<b>${yen(g.model_net)}</b></div><div>收缩情景净收益<b>${yen(g.stress_net)}</b></div><div>假设全部命中<b>${percent(g.illustrative_cover)}</b></div></div><p class="game-note">纸面假设，未通过长期收益验证；不代表实际收益。</p></div></details>`;
    const featured=x.groups.filter(g=>g.featured===true&&g.size<=4).sort((a,b)=>a.size-b.size||b.illustrative_cover-a.illustrative_cover).slice(0,4);
    if(!x.groups.length)return `<p class="game-note">${esc(x.reason)}</p><details class="paper-combo-why"><summary>模拟规则</summary><p class="game-note">${esc(x.n)}/${esc(x.min)} 场真实验证。仅用于虚拟观察，无真实交易。</p></details>`;
    const first=featured[0];
    const others=x.groups.filter(g=>g!==first);
    const primary=first?card(first,true):'<p class="game-note">暂无符合条件赛前观察</p>';
    const cards=[2,3,4,5].map(size=>{
      const sorted=others.filter(g=>g.size===size).sort((a,b)=>b.illustrative_cover-a.illustrative_cover);
      const c=sorted.map(g=>card(g,g.featured===true)).join("");
      return `<details class="paper-combo-size"><summary><strong>${size}串1 · 其他组合</strong><small>${sorted.length?sorted.length+"组":"暂无"}</small></summary>${c||'<p class="game-note">没有其他符合筛选条件的方案。</p>'}</details>`;
    }).join("");
    return `<div class="paper-combo-status"><small>${featured.length?"模拟观察 · 未通过长期收益验证":esc(x.reason)}</small></div>
      ${primary}<details class="paper-combo-others"><summary>其他观察组合 <small>${others.length} 组</small></summary>${cards}</details><details class="paper-combo-why"><summary>模拟规则</summary><p class="game-note">${esc(x.n)}/${esc(x.min)} 场真实验证。固定模拟 ¥100，不单打、不叠加、不翻倍追亏。资料不足时跳过。无真实交易。</p></details>`;
  }
  if(typeof module!=="undefined"&&module.exports){module.exports={displayData,markup};return;}
  let heightObserver;
  function matchRankHeight(){
    heightObserver?.disconnect();
    const panel=document.getElementById("paperComboPanel"),list=document.getElementById("saleList");
    if(!panel||!list)return;
    const match=()=>{const ranked=[...list.querySelectorAll(".compact.ranked")],closed=ranked.find(r=>!r.open&&r.getBoundingClientRect().height>0),summary=ranked[0]?.querySelector("summary"),h=closed?.getBoundingClientRect().height||summary?.getBoundingClientRect().height;if(h>0)panel.style.setProperty("--paper-ranked-height",h+"px");else panel.style.removeProperty("--paper-ranked-height");};
    match();requestAnimationFrame(match);
    if(typeof ResizeObserver!=="undefined"){heightObserver=new ResizeObserver(match);heightObserver.observe(list);const summary=list.querySelector(".compact.ranked>summary");if(summary)heightObserver.observe(summary);}
  }
  root.PaperCombo={render:function(doc,day,now){
    const el=document.getElementById("paperComboBody");
    if(el){el.innerHTML=markup(doc,day,now);matchRankHeight();}
    for(const id of ["jcHistoryComboStatBody","jcHistoryComboAuditBody"]){const el=document.getElementById(id);if(el)el.textContent="仅统计新周期真实赛前锁定组合。";}
  }};
})(typeof globalThis!=="undefined"?globalThis:this);
