/* North-only paper observations. Not an official ticket builder. */
(function(root){
  "use strict";
  const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  const parse=s=>Date.parse(s);
  const money=v=>typeof v==="number"&&Number.isFinite(v)?(v>=0?"+":"−")+"¥"+Math.abs(v).toFixed(2):"—";
  const pct=v=>typeof v==="number"&&Number.isFinite(v)?v.toFixed(1)+"%":"—";
  function view(board,day,now=Date.now()){
    const p=board?.paper_filter;
    const empty={evaluated:false,groups:[],observations:[],reason:"北单暂未保存有效的两次赛前SP快照，暂无可靠组合",n:0,min:1000};
    if(!p||!["north-paper-combo-v2","north-paper-combo-v3-V150"].includes(p.version))return empty;
    const age=now-parse(p.at);
    if(board.has_errors!==false||p.state==="stale"||!Number.isFinite(age)||age<0||age>75*60*1000)return {...empty,reason:"北单数据或即时SP未确认实时同步，暂停筛选"};
    const leg=l=>l?.fixture_id&&(!day||day===l.day)&&Number.isFinite(parse(l.cutoff))&&parse(l.cutoff)>now+20*60*1000&&
      Number.isFinite(parse(l.snapshot_at))&&parse(l.snapshot_at)<=now&&now-parse(l.snapshot_at)<=75*60*1000&&
      Array.isArray(l.selection_labels)&&l.selection_labels.length&&Array.isArray(l.current_sp)&&l.current_sp.length===l.selection_labels.length;
    const cap=legs=>{let n=14;if(legs.some(l=>l.market==="goals"))n=Math.min(n,6);if(legs.some(l=>l.market==="score"))n=Math.min(n,3);return n};
    const groups=(Array.isArray(p.groups)?p.groups:[]).filter(g=>g?.research_only===true&&g.floating_sp===true&&g.stake===100&&g.size>=2&&g.size<=6&&
     Array.isArray(g.legs)&&g.legs.length===g.size&&new Set(g.legs.map(l=>l.fixture_id)).size===g.size&&
     g.legs.every(l=>["handicap","goals","score"].includes(l.market)&&leg(l))&&g.size<=cap(g.legs)&&
     (g.market==="mixed"?new Set(g.legs.map(l=>l.market)).size>1:["handicap","goals","score"].includes(g.market)&&g.legs.every(l=>l.market===g.market)));
    const observations=(Array.isArray(p.independent_observations)?p.independent_observations:[]).filter(leg);
    return {evaluated:true,groups,observations,reason:groups.length?"同玩法观察候选 · SP浮动，未通过长期收益验证":p.reason||empty.reason,n:p.validated_matches||0,min:p.minimum_matches||1000};
  }
  // Presentation only: mark a single existing, current, matching observation. Never rank or infer a pick.
  function highlightFor(board,row,day,now=Date.now(),result=view(board,day,now),market='handicap'){
    if(!result.evaluated||!row?.id||row.publicPreview||row.legacyArchive||row.status!=="selling"||
       !row.date||row.date!==day||!Number.isFinite(parse(row.kickoff))||parse(row.kickoff)<=now||
       !Number.isFinite(parse(row.cutoff))||parse(row.cutoff)<=now+20*60*1000||
       !["handicap","goals","score"].includes(market)||
       (market==="handicap"&&(row.line==null||String(row.line).trim()===""||!Number.isInteger(Number(row.line)))))return null;
    const legs=[...result.groups.flatMap(g=>g.legs),...result.observations].filter(l=>l.fixture_id===row.id&&l.market===market);
    if(!legs.length)return null;
    const code={"胜":"3","主胜":"3","让胜":"3","让球胜":"3","平":"1","让平":"1","让球平":"1","负":"0","客胜":"0","让负":"0","让球负":"0"};
    const keys=new Set();
    for(const l of legs){
      if(l.day!==row.date||parse(l.cutoff)!==parse(row.cutoff)||
         (market==="handicap"&&(l.line==null||String(l.line).trim()===""||Number(l.line)!==Number(row.line)))||l.selection_labels.length!==1||l.current_sp.length!==1)return null;
      const raw=String(l.selection_labels[0]).trim();
      const k=market==="handicap"?code[raw]:market==="goals"?raw.replace(/球$/,""):raw;
      if(market==="goals"&&!/^(?:[0-6]|7\+)$/.test(k))return null;
      if(market==="score"&&!/^(?:\d:\d|胜其它|平其它|负其它)$/.test(k))return null;
      const fresh=Number(row.markets?.[market]?.ref_sp?.[k]),observed=Number(l.current_sp[0]);
      if(!k||!Number.isFinite(fresh)||fresh<=1||!Number.isFinite(observed)||observed<=1||Math.abs(fresh-observed)>0.005)return null;
      keys.add(k);
    }
    return keys.size===1?[...keys][0]:null;
  }
  function markup(board,day,now,result=view(board,day,now)){
    const d=result,sorted=d.groups.slice().sort((a,b)=>b.score-a.score||a.size-b.size);
    const row=l=>`<div class="paper-combo-leg"><div><b>${esc(l.home)} vs ${esc(l.away)}</b><small>${esc(l.market_name)}${l.line==null?"":" ("+esc(l.line)+")"}</small></div><div><span>${l.selection_labels.map(esc).join(" / ")}</span></div></div>`;
    const card=(g,highlight)=>`<div class="paper-combo-candidate"><div class="paper-combo-group-title"><strong>${g.size}串1 · ${esc(g.market_name)}</strong><small>${highlight?"优先观察":"其他候选"} · 组合分 ${Number(g.score??g.illustrative_cover??0).toFixed(1)}</small></div>
        ${g.legs.map(row).join("")}<details class="paper-combo-why"><summary>筛选依据</summary>${g.legs.map(l=>`<p class="game-note">${esc(l.route||"")} · ${esc(l.route_reason||"")} ${esc(l.lineup_status||"")}</p>`).join("")}<div class="paper-combo-metrics"><div>即时SP假设情景<b>${money(g.hypothetical_sp_net)}</b></div><div>SP下浮压力情景<b>${money(g.adverse_sp_net)}</b></div><div>独立假设覆盖<b>${pct(g.illustrative_cover)}</b></div></div><p class="game-note">即时SP为浮动奖池参考，不是固定赔率。赛后须以官方开奖SP核对。</p></details></div>`;
    const featured=sorted.filter(g=>g.featured===true).sort((a,b)=>b.illustrative_cover-a.illustrative_cover||a.size-b.size).slice(0,3);
    const primary=featured.length?featured.map(g=>card(g,true)).join(""):'<p class="game-note">暂无合格观察组合</p>';
    const sizes=[2,3,4,5,6].filter(size=>sorted.some(g=>g.size===size)||size<=3).map(size=>{
      const rows=sorted.filter(g=>g.size===size&&g.featured!==true).sort((a,b)=>b.illustrative_cover-a.illustrative_cover);
      const cards=rows.map(g=>card(g,false)).join("");
      return `<details class="paper-combo-size"><summary><strong>${size}串1 · 其他组合</strong><small>${rows.length?rows.length+"组":"暂无"}</small></summary>${cards||'<p class="game-note">没有其他合格组合。</p>'}</details>`;
    }).join("");
    return `<div class="paper-combo-status"><small>${esc(d.reason)}</small></div>
      ${primary}${sizes}${d.observations.length?`<details class="paper-combo-size"><summary><strong>不同维度独立观察</strong><small>可再组成混买</small></summary>${d.observations.map(row).join("")}<p class="game-note">同一场只取一个玩法。不同场可以混让球、进球数、比分。</p></details>`:""}
      <details class="paper-combo-why"><summary>模拟规则</summary><p class="game-note">${esc(d.n)}/${esc(d.min)} 场真实验证。固定每组虚拟 ¥100，独立记账，不追亏、不翻倍、不实际出票。</p></details>`;
  }
  if(typeof module!=="undefined"&&module.exports){module.exports={view,markup,highlightFor};return;}
  root.NorthPaperCombo={view,highlightFor,render(board,day,now){
    const el=document.getElementById("bdPaperFilterBody");
    if(!el)return;
    const result=view(board,day,now);
    const count=document.getElementById("bdPaperFilterCount");
    if(count)count.textContent=result.groups.length ? result.groups.length+" 组观察候选" : result.evaluated ? "暂无合格组合" : "筛选数据待更新";
    el.innerHTML=markup(board,day,now,result);
  }};
})(typeof globalThis!=="undefined"?globalThis:this);
