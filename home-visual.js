/* Visual-only controls; no prediction or settlement logic. */
(function(root){
  "use strict";
  const datePattern=/^\d{4}-\d{2}-\d{2}$/;
  const week="日一二三四五六";
  function dayMode(now=Date.now()){
    // Beijing calendar day, not the latest data snapshot or selected fixture date.
    return Math.floor((now+8*3600000)/86400000)%2===0?"tactical":"overview";
  }
  function dailyTheme(now=Date.now()){
    // Color rotation is independent of animation and scans: fixed Beijing 6-hour intervals.
    const first=Date.UTC(2026,11,24)-8*3600000;
    const slot=Math.floor((now-first)/(6*3600000));
    return ["crimson","amber","lime"][((slot%3)+3)%3];
  }
  function dayLabel(day){
    const [year,month,date]=day.split("-").map(Number);
    return {year,month,date,weekday:week[new Date(day+"T00:00:00Z").getUTCDay()]};
  }
  function datePicker(days,active){
    const available=[...new Set(days.filter(d=>datePattern.test(d)))].sort();
    if(!datePattern.test(active))return "";
    const prev=available.filter(d=>d<active).at(-1),next=available.find(d=>d>active);
    const {year,month,date,weekday}=dayLabel(active);
    return `<button type="button" class="date-step" aria-label="上一比赛日" ${prev?'data-issue="'+prev+'"':"disabled"}>‹</button><div class="date-center"><span class="date-caption">${year}年${month}月</span><strong>周${weekday} ${date}日</strong></div><button type="button" class="date-step" aria-label="下一比赛日" ${next?'data-issue="'+next+'"':"disabled"}>›</button>`;
  }
  const overviewArt='<svg viewBox="0 0 290 284" fill="none" class="hero-arc" aria-hidden="true"><circle cx="147" cy="144" r="122" stroke="currentColor" opacity=".11"/><circle cx="147" cy="144" r="108" stroke="currentColor" opacity=".23" stroke-dasharray="1 6"/><circle cx="147" cy="144" r="93" stroke="currentColor" opacity=".13" stroke-width="17"/><circle cx="147" cy="144" r="93" stroke="currentColor" opacity=".55" stroke-width="17" stroke-linecap="round" stroke-dasharray="200 385" transform="rotate(-130 147 144)"/><circle cx="147" cy="144" r="75" stroke="currentColor" opacity=".14"/><g transform="translate(116 113)" stroke="currentColor" stroke-width="1.5" opacity=".65"><circle cx="31" cy="31" r="30"/><path d="m31 18 13 10-5 14H23l-5-14Zm0 0V1m13 27 16-6M39 42l10 13M23 42 13 55M18 28 2 21"/></g></svg>';
  const pitch='<svg viewBox="0 0 430 260" fill="none" class="hero-pitch" aria-hidden="true"><defs><linearGradient id="hero-pitch-fill" x1="0" y1="0" x2="0" y2="1"><stop stop-color="currentColor" stop-opacity=".13"/><stop offset="1" stop-color="currentColor" stop-opacity=".02"/></linearGradient><filter id="hero-glow"><feGaussianBlur stdDeviation="3" result="blur"/><feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs><path d="M43 222 216 252 389 221 283 28 145 28Z" fill="#000" opacity=".25"/><path d="M45 205 385 205 288 35 142 35Z" fill="url(#hero-pitch-fill)" stroke="currentColor" stroke-opacity=".45" stroke-width="1.4"/><path d="M60 195 370 195 281 45 149 45Z" stroke="currentColor" stroke-opacity=".48"/><path d="M109 114h211m-179 33-23 48m172-48 23 48M141 147h149M165 173h100M165 173l-3 22m103-22 3 22M170 45l-8 26h106l-8-26m-62 0-3 10h40l-3-10" stroke="currentColor" stroke-opacity=".48"/><ellipse cx="215" cy="114" rx="34" ry="13" stroke="currentColor" stroke-opacity=".55"/><circle cx="215" cy="114" r="2" fill="currentColor"/><g stroke="currentColor" stroke-dasharray="4 5" stroke-width="1" opacity=".65"><path d="M215 181 145 148 188 102 251 77 296 123 215 181M145 148 251 77M188 102 296 123"/></g><g fill="currentColor" filter="url(#hero-glow)"><circle cx="215" cy="181" r="5"/><circle cx="145" cy="148" r="4"/><circle cx="188" cy="102" r="4"/><circle cx="251" cy="77" r="4"/><circle cx="296" cy="123" r="4"/></g><path d="M296 123h35l10-10h43M145 148H99l-10 10H45" stroke="currentColor" stroke-opacity=".63"/><g fill="currentColor" opacity=".8" font-size="9" font-family="sans-serif"><text x="339" y="106">DATA</text><text x="46" y="151">MATCH</text></g></svg>';
  function heroContent(mode,day,total,listed,pending,isToday){
    const label=datePattern.test(day)?day.slice(5).replace("-","."):"—";
    const format=n=>Number.isFinite(n)?String(n).padStart(2,"0"):"—";
    const stats=mode==="overview"?`<div class="hero-num">${format(total)}<small>场</small></div><div class="hero-stats"><div><b>${format(listed)}</b><span>${isToday?"上榜场次":"曾上榜"}</span></div><div><b>${format(pending)}</b><span>待开赛</span></div></div>`:'<p class="hero-sub">数据与比赛的连接</p>';
    return `<div class="hero-copy"><div class="hero-kicker">${mode==="overview"?"MATCH DAY / "+label:"MATCH INTELLIGENCE"}</div><h1>${mode==="overview"?(isToday?"今日赛事概览":"赛事概览"):"赛事洞察"}</h1>${stats}</div>${mode==="overview"?overviewArt:pitch+'<div class="hero-badge">TACTICAL VIEW</div>'}<div class="hero-status"><span class="hero-dot"></span><span id="heroSourceStatus">数据待更新</span></div>`;
  }
  function beijingDay(now=Date.now()){return new Date(now+8*3600000).toISOString().slice(0,10);}
  function withinScheduleHorizon(day,today=beijingDay()){
    if(!datePattern.test(day)||!datePattern.test(today))return false;
    const d=Date.parse(day+"T00:00:00Z"),t=Date.parse(today+"T00:00:00Z");
    return Number.isFinite(d)&&Number.isFinite(t)&&new Date(d).toISOString().slice(0,10)===day&&d>=t&&d<=t+5*86400000;
  }
  function defaultScheduleDate(days,today=beijingDay()){
    return [...new Set(days)].filter(d=>withinScheduleHorizon(d,today)).sort()[0]||today;
  }
  const api={dayMode,dailyTheme,datePicker,heroContent,beijingDay,withinScheduleHorizon,defaultScheduleDate};
  if(typeof module!=="undefined"&&module.exports)module.exports=api;
  else root.HomeVisual=api;
})(globalThis);
