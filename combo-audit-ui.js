/* Aggregate-only statistics renderer, no raw private ledger access. */
(function(root){
 "use strict";
 const esc=v=>String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
 const fmt=v=>typeof v==="number"&&Number.isFinite(v)?(v>=0?"+":"−")+"¥"+Math.abs(v).toFixed(2):"—";
 const pct=v=>typeof v==="number"&&Number.isFinite(v)?v.toFixed(1)+"%":"—";
 const markets={handicap:"让球",goals:"进球数",score:"比分"};
 const routes={A:"方向",B:"总球",C:"让球",D:"比分"};
 function markup(audit,system,includeMoney){
   const data=Object.values(audit||{}).filter(r=>r&&Number.isInteger(r.size)&&r.size>=2&&r.size<=(system==="beidan"?3:5)&&
      Number.isInteger(r.independent_groups)&&r.independent_groups>0&&Number.isInteger(r.independent_fixtures));
   if(!data.length)return '<p class="game-note">尚无真实赛前组合结算样本 · 0/1000</p>';
   return data.sort((a,b)=>a.size-b.size||(a.cohort==="featured"?-1:1)).map(r=>{
     const label=system==="beidan"?markets[r.market]||"观察":r.kind==="mixed"?"混合":"同玩法";
     const routeRows=Object.entries(r.route_hits||{}).filter(([k,v])=>routes[k]&&v&&Number.isInteger(v.count)&&v.count>0).map(([k,v])=>`<small>${routes[k]} ${esc(v.hit)}/${esc(v.count)}</small>`).join(" ");
     return `<div class="paper-combo-leg"><div><b>${r.size}串1 · ${label} · ${r.cohort==="featured"?"首选":"其他"}</b><small>${r.group_hits??0}/${r.independent_groups} 命中 · ${r.independent_fixtures}/1000 独立场次</small>${routeRows}</div>${includeMoney?`<div><span>${fmt(r.net)}</span><small>ROI ${pct(r.roi_pct)} · 回撤 ${fmt(r.drawdown)}</small></div>`:""}</div>`;
   }).join("")+'<p class="game-note">各候选独立记账，不将重叠组合或维度相加。不作实盘盈利保证。</p>';
 }
 function scoreMarkup(data){
   const rows=[];
   for(const [ver,m]of Object.entries(data?.models||{})){
     for(const [kind,v]of Object.entries(m||{})){
       const name=ver==="legacy-dc"?"旧DC":ver.startsWith("pacecal")?"PaceCal-DC":ver;
       const settled=Number.isInteger(v?.settled)&&v.settled>=0?v.settled:0;
       const pending=Number.isInteger(v?.pending)&&v.pending>=0?v.pending:0;
       const status=settled>0?`命中观察 ${esc(v.hits)}/${settled}`:'尚无已结算样本';
       rows.push(`<div class="paper-combo-leg"><b>${esc(name)} · ${esc(kind)}</b><span>${status}${pending?` · 待赛果 ${pending} 场`:''}${Number.isInteger(v.unique_fixtures)?' · 独立场次 '+esc(v.unique_fixtures):''}</span></div>`);
     }
   }
   const paired=Object.entries(data?.paired||{}).map(([kind,v])=>`<p class="game-note">${esc(kind)} 同场 ${esc(v.n)}：旧 ${esc(v.old_hits)} · 新 ${esc(v.new_hits)}</p>`).join("");
   return (rows.length?rows.join(""):'<p class="game-note">新模型暂无真实已结算数据</p>')+paired+'<p class="game-note">各模型观察记录和独立场次分开统计，同场不能相加；不补造历史预测。</p>';
 }
 if(typeof module!=="undefined"&&module.exports){module.exports={markup,scoreMarkup};return;}
 root.ComboAudit={
   jc:(board)=>{if(board?.research_epoch!=="V150-2026-12-24"||Date.parse(board.epoch_started_at)!==Date.parse("2026-12-24T14:56:00+08:00"))board={};const s=document.getElementById("scoreModelStatBody");if(s)s.innerHTML=scoreMarkup(board?.score_model_stats);const a=board?.paper_combo?.audit;for(const [id,finance]of [["jcComboStatBody",false],["jcComboAuditBody",true]]){const el=document.getElementById(id);if(el)el.innerHTML=markup(a,"jc",finance)}},
   north:(board)=>{if(board?.research_epoch!=="V150-2026-12-24"||Date.parse(board.epoch_started_at)!==Date.parse("2026-12-24T14:56:00+08:00"))board={};const a=board?.paper_filter?.audit;for(const [id,finance]of [["bdComboStatBody",false],["bdComboAuditBody",true]]){const el=document.getElementById(id);if(el)el.innerHTML=markup(a,"beidan",finance)}}
 };
})(typeof globalThis!=="undefined"?globalThis:this);
