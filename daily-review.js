function issueDate(row){
  const day=row.kickoff?.slice(0,10)||row.date;
  const weekday="日一二三四五六".indexOf(row.match_no?.[1]);
  if(!day||weekday<0)return day||"";
  const delta=(new Date(day+"T00:00:00Z").getUTCDay()-weekday+7)%7;
  return delta===1?shiftDay(day,-1):day;
}

function shiftDay(key, delta) {
  const parts = String(key).split("-").map(Number);
  const day = new Date(Date.UTC(parts[0], parts[1] - 1, parts[2]));
  day.setUTCDate(day.getUTCDate() + delta);
  return day.toISOString().slice(0, 10);
}

function savedRow(group,r,history=storedHistory) {
  return (history?.[group]||[]).find(x=>x.kickoff===r.kickoff && x.match_no===r.match_no &&
    x.home===r.home && x.away===r.away && (group!=="mixed_replay" || x.scope==="open"));
}

function reviewData(r,history=storedHistory) {
  const find=group=>savedRow(group,r,history);
  const sale = find("sale");
  const listed = find("listed");
  const markets = find("market_locks");
  const scores = find("score_locks")?.picks || [];
  const single = typeof sale?.single==="string" ? sale.single : listed?.pick?.[0];
  const dual = sale?.dual || listed?.dual || [];
  const warn = r.draw_warning ?? find("mixed_replay")?.warn;
  const line = markets?.line || r.listed_line || markets?.fallback;
  const span = markets?.goal?.span;
  const [h,a] = String(r.score||"").split(":").map(Number);
  const done = !r.void && /^\d+:\d+$/.test(r.score);
  const diff = h-a+Number(line?.value);
  const result = h>a?"主胜":h===a?"平":"客胜";
  const fields = [
    ["单向", single, single===result],
    ["双向", dual.length===2 ? dual.join(" / ") : "", dual.includes(result)],
    [line?"让球 "+(line.value>0?"+":"")+line.value:"让球", line && ["让胜","让平","让负"][line.pick], line?.pick===(diff>0?0:diff===0?1:2)],
    ["进球数", Number.isInteger(span)?span+"–"+(span+1)+" 球":"", h+a===span || h+a===span+1],
    ["比分", scores.map(([x,y])=>x+":"+y).join(" / "), scores.some(([x,y])=>x===h && y===a)]
  ];
  const settled = fields.filter(f=>done && f[1]);
  const hits = settled.filter(f=>f[2]).length;
  return {fields,done,hits,total:settled.length,warn,line,listed:Boolean(listed||r.listed_line),scores};
}

function reviewCounts(reviews){
  return ["单向","双向","让球","进球数","比分前三"].map((label,i)=>{
    const picks=reviews.filter(x=>x.done && x.fields[i][1]);
    return {label,hits:picks.filter(x=>x.fields[i][2]).length,count:picks.length};
  });
}

// Both the scheduled scan and the in-app image use the same dated, pre-match records.
function dailyPoster(day,history){
  if(!/^\d{4}-\d{2}-\d{2}$/.test(day))return null;
  const games=new Map();
  for(const group of ["sale","draws"]){
    for(const r of history[group]||[]){
      if(!r.match_no || !r.kickoff || issueDate(r)!==day)continue;
      const old=games.get(r.match_no);
      if(!old || r.void || r.score || !old.score)games.set(r.match_no,r);
    }
  }
  const cards=[...games.values()].sort((a,b)=>a.match_no.localeCompare(b.match_no))
    .map(r=>({r,...reviewData(r,history)}));
  const results=cards.filter(c=>c.done);
  if(!results.length)return null;
  const stats=reviewCounts(results);
  const gamesWithPicks=results.filter(c=>c.total);
  const pending=cards.filter(c=>!c.done && !c.r.void).length;
  const voided=cards.length-results.length-pending;
  const [year,month,date]=day.split("-");
  const week="日一二三四五六"[new Date(day+"T00:00:00Z").getUTCDay()];
  const gold="#ffdc91",white="#fff8ea",muted="#adc0d8",mint="#57edb2";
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
  function field(x,y,w,label,value,hit){
    const fill=hit?"#103e3e":"#192d46";
    box(x,y,w,104,fill,16,hit?"#26be91":"#344961");
    text(x+17,y+35,label,24,hit?mint:muted,500);
    if(value)text(x+w-15,y+37,hit?"✓":"×",31,hit?mint:"#91a6c1",700,"end");
    text(x+w/2,y+82,value||"未推荐",value?33:27,hit?mint:value?"#e3e9f5":"#90a5bf",650,"middle",w-24);
  }
  svg.push(`<path fill="url(#sky)" d="M0 0H1080V760H0Z"/>
    <path d="M320 0L0 350V210L195 0ZM550 0L0 610V510L465 0Z" fill="#fff" opacity=".045"/>
    <g transform="translate(905 117) rotate(19)" fill="none" stroke="#ffdbac" opacity=".31">
      <circle r="214" stroke-width="2"/><circle r="195" stroke-dasharray="4 12" stroke-width="5"/>
      <circle r="147" stroke-width="7"/>
      <path d="M0 -65L62 -20L38 53H-38L-62 -20Z" fill="#ffdbac"/>
      ${Array.from({length:5},(_,i)=>`<g transform="rotate(${72*i})"><path d="M0 -65V-116L-45 -140M0 -116L45 -140" stroke-width="6"/><path d="M-46 -139Q0 -155 46 -139L0 -114Z" fill="#ffdbac"/></g>`).join("")}
    </g>`);
  box(52,50,158,49,"#17283b",24);
  text(131,85,"AI 预测",29,gold,750,"middle");
  text(235,84,"M A T C H    R E V I E W",24,"#ffe3c3",700);
  text(48,202,month+"."+date+"  赛事复盘",89,white,850);
  const status=[year+" 年 · 周"+week,"完赛 "+results.length+" 场",pending?"待赛果 "+pending+" 场":"",voided?"作废 "+voided+" 场":""].filter(Boolean);
  text(55,261,status.join("    /    "),30,white,550);
  box(42,306,996,162,"#0d1f35",30,"#d69261");
  stats.forEach(({hits,count,label},i)=>{
    const x=142+i*199;
    if(i)box(x-100,345,2,83,"#34475e",0);
    text(x,384,count?hits+"/"+count:"—",57,count&&hits?mint:white,750,"middle");
    text(x,434,label,28,muted,550,"middle");
  });
  let y=500;
  for(const {r,fields,scores,listed,warn,hits,total,line} of results){
    const [h,a]=r.score.split(":").map(Number);
    const outcome=h>a?"主胜":h===a?"平局":"客胜";
    const hasScores=scores.length>0;
    const height=total?(hasScores?567:437):270;
    box(42,y,996,height,"url(#card)",29,"#465771");
    box(72,y+30,108,50,"url(#orange)",12);
    text(126,y+66,r.match_no.slice(-3),33,white,800,"middle");
    text(198,y+65,r.league||r.match_no.slice(0,2),28,muted,600,"start",155);
    if(listed)text(371,y+65,"★ 上榜",26,gold);
    if(warn)text(501,y+65,"赛前防平",26,gold);
    text(1005,y+64,r.kickoff.slice(5,16),26,muted,500,"end");
    text(422,y+165,r.home,48,white,750,"end",340);
    text(540,y+170,r.score,70,gold,800,"middle",199);
    text(658,y+165,r.away,48,white,750,"start",340);
    const actual=[outcome,(h+a)+" 球",r.half?"半场 "+r.half:"",total?"命中 "+hits+"/"+total+" 项":"无赛前推荐"];
    text(540,y+227,actual.filter(Boolean).join("   ·   "),29,muted,500,"middle");
    if(total){
      fields.slice(0,4).forEach(([label,value,hit],i)=>field(72+237*i,y+259,225,label,value,hit));
      if(hasScores)scores.slice(0,3).forEach(([x,z],i)=>{
        field(72+316*i,y+383,304,["比分首选","比分次选","比分第三"][i],x+":"+z,r.score===x+":"+z);
      });
      const hitNames=fields.flatMap(([,value,hit],i)=>value&&hit?[stats[i].label]:[]);
      let note=hitNames.length?"命中项目　"+hitNames.join("、"):"有记录的赛前推荐均未命中";
      if(fields[0][1] && !fields[0][2] && fields[1][2])note="单向未中，双向覆盖了"+outcome+"。";
      else if(fields[2][1] && !fields[2][2]){
        const adjusted=h-a+Number(line.value);
        note="主队"+(h>a?"净胜 "+(h-a)+" 球":h<a?"净负 "+(a-h)+" 球":"战平")+"，让球后为"+(adjusted===0?"让平":adjusted>0?"让胜":"让负")+"，赛前选的是"+fields[2][1]+"。";
      }
      text(76,y+height-30,note,27,hits?mint:muted,550);
    }
    y+=height+26;
  }
  const tickets=(history.mixed_recommendations||[]).filter(t=>t.day===day);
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
  box(42,y,996,summaryHeight,"#11253c",28,"#c2a068");
  text(80,y+65,"本期小结",36,gold,750);
  lines.forEach((v,i)=>text(80,y+122+50*i,v,29,white,500,"start",916));
  y+=summaryHeight;
  text(540,y+62,"按体彩编号日汇总 · 仅统计有赛前记录的已完赛项目",26,muted,500,"middle");
  text(540,y+109,"AI 预测    /    "+day+"    /    仅供赛事复盘",24,gold,600,"middle");
  const height=y+159;
  const source=`<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="${height}" viewBox="0 0 1080 ${height}" font-family="Arial, PingFang SC, Microsoft YaHei, Noto Sans CJK SC, sans-serif">
    <defs>
      <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#fb5d2a"/><stop offset=".32" stop-color="#d83e22"/><stop offset="1" stop-color="#08182a"/></linearGradient>
      <linearGradient id="card" x1="0" y1="0" x2="1" y2=".8"><stop stop-color="#223651"/><stop offset="1" stop-color="#0f2036"/></linearGradient>
      <linearGradient id="orange"><stop stop-color="#fe8440"/><stop offset="1" stop-color="#f45127"/></linearGradient>
    </defs>
    <rect width="1080" height="${height}" fill="#08182a"/>${svg.join("\n")}</svg>`;
  return {source,height};
}

function latestReviewDay(history){
  const finished=[...(history.draws||[]),...(history.sale||[])].filter(r=>!r.void && /^\d+:\d+$/.test(r.score));
  return finished.map(issueDate).sort().at(-1);
}

if(typeof module!=="undefined")module.exports={dailyPoster,reviewData,reviewCounts,issueDate,latestReviewDay};
if(typeof module!=="undefined" && require.main===module){
  const history=JSON.parse(require("node:fs").readFileSync(0,"utf8"));
  const day=latestReviewDay(history);
  const poster=day && dailyPoster(day,history);
  process.stdout.write(JSON.stringify(poster?{day,...poster}:null));
}
