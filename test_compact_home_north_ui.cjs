const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const paper=require('./paper-combo.js');
const now=Date.parse("2026-12-24T16:00:00+08:00");
const leg=(i)=>({fixture_id:String(i),match_no:"周四00"+i,home:"主队"+i,away:"客队"+i,market_name:"胜平负",selections:["主胜","平"],kickoff:'2026-12-24 20:00',cutoff:'2026-12-24T19:45:00+08:00',route:'A',route_reason:'细项数据',input_revision:'synthetic',forecast_at:'2026-12-24T15:59:00+08:00',at:'2026-12-24T15:59:00+08:00'});
function paperGroup(n,i=1){return {day:'2026-12-24',size:n,kind:'mixed',research_only:true,featured:true,stake:100,legs:Array.from({length:n},(_,j)=>leg(i+j)),model_net:10,stress_net:1,illustrative_cover:60,per_leg_stress:1}}
function paperDoc(groups){return {research_epoch:'V150-2026-12-24',epoch_started_at:'2026-12-24T14:56:00+08:00',paper_combo:{version:'paper-combo-v2',at:'2026-12-24T15:59:00+08:00',state:'research_only',groups}}}
test("all 2 to 5 paper matchups remain names-only in summary, detailed controls and labels stay below",()=>{
 for(const n of [2,3,4,5]){
  const html=paper.markup(paperDoc([paperGroup(n)]),"2026-12-24",now);
  const card=html.match(/<details class="paper-combo-candidate[^"]*"><summary>(.*?)<\/summary>(.*?)<\/details>/s);
  // Five-leg groups are deliberately in the folded other groups as before.
  assert.ok(card);
  assert.equal((card[1].match(/paper-compact-teams/g)||[]).length,n);
  assert.doesNotMatch(card[1],/周四|胜平负|主胜|细项数据|净收益/);
  assert.match(card[2],/周四|胜平负/);
  assert.match(card[2],/主胜/);
  assert.match(card[2],/细项数据/);
 }
});
test("all fallback old-model combos show team names only and fold remaining groups",()=>{
 const s=fs.readFileSync("app.js","utf8"), start=s.indexOf("function showScoredCombos()"),end=s.indexOf("function renderMixedRecommendations()",start);
 const raw=(n,score)=>({day:"2026-12-27",size:n,score,scope:"listed",strategy:"mixed",width:1,legs:Array.from({length:n},(_,i)=>({match_no:"周日00"+(i+1),home:"主队"+i,away:"客队"+i,market:"had",names:["主胜"],prices:[2.5],kickoff:"2026-12-27 20:00"}))});
 let rendered="";
 const body={querySelector:()=>null,insertAdjacentHTML:(where,html)=>{assert.equal(where,"beforeend");rendered=html}};
 const c={document:{getElementById:()=>body},board:{mixed_recommendations:[raw(3,100),raw(4,90),raw(2,80)]},researchTicket:()=>true,activeDay:"2026-12-27",Date:class extends Date{static now(){return now}},ticketLeg:x=>x,ticketMarket:()=>"胜平负",ticketOptions:()=>"主胜 (2.50)",safeName:String,ticketPanel:()=>"<section class='ticket-panel'>保留试算</section>"};
 vm.createContext(c);vm.runInContext(s.slice(start,end),c);c.showScoredCombos();
 assert.equal((rendered.split('class="paper-combo-others"')[0].match(/paper-combo-candidate/g)||[]).length,1);
 assert.equal((rendered.match(/paper-combo-candidate/g)||[]).length,3);
 for(const m of rendered.matchAll(/<details class="paper-combo-candidate[^"]+"><summary>(.*?)<\/summary>(.*?)<\/details>/gs)){
  assert.doesNotMatch(m[1],/周日|胜平负|主胜/);assert.match(m[1],/vs/);assert.match(m[2],/胜平负/);assert.match(m[2],/2\.50/);assert.match(m[2],/保留试算/);
 }
});
test("North neutral summary keeps SP and expandable play controls without pseudo-recommendation",()=>{
 const s=fs.readFileSync("beidan.js","utf8"),a=s.indexOf("function oddCell("),b=s.indexOf("function measureScroll(",a);
 const picks=new Map([["x",{market:"handicap",picks:[{key:"3",label:"让胜"}]}]]);
 const marketKeys={handicap:["3","1","0"],goals:["2"],score:["2:1"],half_full:["3-3"],odd_even:["1"]};
 const ctx={bdSlip:picks,quoteSp:()=>2.55,fmt:(m,k)=>k,esc:String,label:{handicap:"让球",goals:"总进球",score:"比分",half_full:"半全场",odd_even:"上下单双"},isLive:()=>true,marketView:"mixed",marketOrder:Object.keys(marketKeys),marketKeys,openMatches:new Set(),doc:{publicRows:[]}};
 vm.createContext(ctx);vm.runInContext(s.slice(a,b),ctx);
 const row={id:"x",no:1,home:"主队",away:"客队",league:"联赛",kickoff:"2026-12-27T20:30:00+08:00",cutoff:"2026-12-27T20:25:00+08:00",line:-1,markets:{handicap:{ref_sp:{"3":2.55,"1":2.55,"0":2.55}}}};
 const html=ctx.fixture(row,"upcoming"),[summary,detail]=html.split("</summary>");
 assert.match(summary,/bd-match-sp/);assert.equal((summary.match(/2\.55/g)||[]).length,3);
 assert.match(summary,/bd-match-number[^>]*>001/);assert.match(summary,/bd-sp-handicap/);assert.match(summary,/让球 -1<\/span>/);assert.match(summary,/让胜/);assert.match(summary,/让平/);assert.match(summary,/让负/);
 assert.match(ctx.fixture({...row,line:0},"upcoming"),/bd-sp-normal[^]*普通/);assert.match(ctx.fixture({...row,line:null},"upcoming"),/bd-sp-unknown[^]*让球数缺失/);assert.match(summary,/bd-match-side[^]*bd-match-number[^]*bd-match-meta/);
 const marked=ctx.fixture(row,"upcoming","0").split("</summary>")[0];assert.equal((marked.match(/bd-picked-option/g)||[]).length,1);assert.match(marked,/bd-picked-option">让负/);assert.match(marked,/bd-recommended/);assert.match(marked,/bd-match-qualifier[^>]*>[^]*推荐/);assert.doesNotMatch(summary,/bd-picked-option|bd-match-qualifier/);
 assert.doesNotMatch(summary,/bd-recommended|bd-inline-recommended|推荐|button|data-bd-bet/);assert.doesNotMatch(ctx.fixture({...row,markets:{}},"upcoming").split("</summary>")[0],/bd-match-sp/);
 assert.match(summary,/让胜/);assert.match(summary,/VS/);
 for(const market of Object.keys(marketKeys))assert.match(detail,new RegExp('data-bd-market="'+market+'"'));
 assert.match(detail,/data-bd-key="3" aria-pressed="true"/);
 assert.doesNotMatch(html,/<details[^>]* open>/);
 ctx.openMatches.add("x");assert.match(ctx.fixture(row,"upcoming"),/<details[^>]* open>/);
 const done=ctx.fixture({...row,score:"2:1"},"finished");
 assert.match(done,/bd-match-finished/);assert.match(done,/<em>2:1<\/em>/);assert.doesNotMatch(done,/data-bd-bet/);
});
test("North two-line summary uses stored research fields, never substitutes nonzero handicap for ordinary direction",()=>{
 const s=fs.readFileSync("beidan.js","utf8"),a=s.indexOf("function summaryAnalysis("),b=s.indexOf("function fixture(",a);
 const ctx={esc:String,marketKeys:{handicap:["3","1","0"],score:["1:2"],goals:["2","3"]},predFor:()=>({pre_match_line:0,markets:{handicap:{ranked:["3","1","0"],pair:["3","1"]},score:{ranked:["1:2"]},goals:{ranked:["2","3"],pair:["2","3"]}}})};
 vm.createContext(ctx);vm.runInContext(s.slice(a,b),ctx);
 const zero=ctx.summaryAnalysis({line:0},"upcoming");
 assert.match(zero,/单向 <b>胜/);assert.match(zero,/双向 <b>胜\/平/);assert.match(zero,/比分 <b>1:2/);assert.match(zero,/进球 <b>2\/3球/);
 assert.equal((zero.match(/bd-analysis-line/g)||[]).length,2);
 ctx.predFor=()=>({pre_match_line:-1,markets:{handicap:{ranked:["0"],pair:null}}});
 const nonzero=ctx.summaryAnalysis({line:-1},"upcoming");
 assert.match(nonzero,/让球 <b>-1 让负/);assert.doesNotMatch(nonzero,/单向|双向/);
 assert.equal(ctx.summaryAnalysis({line:-1,publicPreview:true},"upcoming"),"");
 assert.equal(ctx.summaryAnalysis({line:-1},"finished"),"");
});
