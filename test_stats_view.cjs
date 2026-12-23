const test=require("node:test"), assert=require("node:assert/strict"),fs=require("node:fs"),vm=require("node:vm");
const app=fs.readFileSync("app.js","utf8"), page=fs.readFileSync("index.html","utf8");
test("statistics panels and strategy buttons have stable targets",()=>{
 for(const id of ["statsPeriod","statsCoverage","rateCards","comboRateCards","apiCompare","apiCompareTitle","longSize"])
   assert.equal((page.match(new RegExp('id="'+id+'"','g'))||[]).length,1);
 for(const k of ["had","hhad","ttg","crs","hafu","mixed","all"])assert.match(page,new RegExp('data-long-market="'+k+'"'));
 const context={};vm.createContext(context);vm.runInContext(app.slice(app.indexOf('function strategyMarket('),app.indexOf('function longReport(')),context);
 assert.equal(context.longMarketMatches(["ttg1","ttg2"],"ttg"),true);
 assert.equal(context.longMarketMatches(["crs1","crs3"],"crs"),true);
 assert.equal(context.longMarketMatches(["had1","ttg1"],"mixed"),true);
 assert.equal(context.longMarketMatches(["had1","ttg1"],"had"),false);
 assert.equal(context.longMarketMatches(["hafu1"],"all"),true);
 assert.equal(context.longMarketMatches(["hhad1"],"hhad"),true);
});
test("API records are kept separate and missing is not a failure",()=>{
 const elements={apiCompareTitle:{},apiCompare:{}};
 const context={document:{getElementById:id=>elements[id]},recentDate:()=>true,issueDate:r=>r.date,
   issueKey:r=>r.id};
 vm.createContext(context);vm.runInContext(app.slice(app.indexOf('function renderApiCompare('),app.indexOf('function renderRate(')),context);
 context.renderApiCompare({},new Map());assert.match(elements.apiCompare.innerHTML,/暂无赛前接口记录/);
 const record={id:"a",date:"2026-12-22",home:"A",away:"B",probabilities:{home:60,draw:20,away:20},total_goals:{side:"under",value:2.5}};
 context.renderApiCompare({api_predictions:[record]},new Map([["a",{home:"A",away:"B",score:"1:0",result:"主胜"}]]));
 assert.match(elements.apiCompareTitle.textContent,/1 场/);
 assert.match(elements.apiCompare.innerHTML,/1 \/ 1/);
});

test("daily review lives inside the result card and is collapsed by default",()=>{
 const panel=page.slice(page.indexOf('class="sheet results-panel"'),page.indexOf('id="rateDashboard"'));
 assert.match(panel,/<details class="rules detail-fold" id="dailyBreakdown">/);
 assert.match(panel,/id="dailyBreakdownLabel"/);
 assert.match(panel,/id="dailyAudit"/);
 assert.equal((page.match(/id="dailyAudit"/g)||[]).length,1);
});

test("daily combo detail contains hit and miss only for the selected issue date",()=>{
 const context={ticketLeg:l=>l,savedRow:(_,l)=>l.result,safeName:s=>String(s)};
 vm.createContext(context);vm.runInContext(app.slice(app.indexOf('function dailyComboAudit('),app.indexOf('function renderResults(')),context);
 const t={date:"2026-12-22",kind:"2串1",picks:[["主胜"],["主胜"]],legs:[
   {home:"A",away:"B",result:{result:"主胜",score:"2:0"}},
   {home:"C",away:"D",result:{result:"客胜",score:"0:1"}}]};
 const html=context.dailyComboAudit("2026-12-22",{parlays:[t]});
 assert.match(html,/中 0 · 未中 1/);assert.match(html,/✓ 命中/);assert.match(html,/× 未中/);
 assert.equal(context.dailyComboAudit("2026-12-21",{parlays:[t]}),"");
 assert.match(app,/briefReview\(r,\[line\?2:scores\?4:3\],true\)/);
});
