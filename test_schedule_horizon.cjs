const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs');
const home=require('./home-visual.js');
test('nearest published date up to five Beijing calendar days, today otherwise',()=>{
 const now=Date.parse('2026-12-24T17:00:00+08:00');
 assert.equal(home.beijingDay(now),'2026-12-24');
 assert.equal(home.defaultScheduleDate(['2026-12-23','2026-12-27','2026-12-26'],'2026-12-24'),'2026-12-26');
 assert.equal(home.defaultScheduleDate(['2026-12-26','2026-12-24'],'2026-12-24'),'2026-12-24');
 assert.equal(home.defaultScheduleDate(['2026-12-30'],'2026-12-24'),'2026-12-24');
 assert.equal(home.defaultScheduleDate(['2026-12-29'],'2026-12-24'),'2026-12-29');
});
test('preview separate from recommendation and manual date preserved',()=>{
 const s=fs.readFileSync('app.js','utf8'),b=fs.readFileSync('beidan.js','utf8');
 assert.match(s,/function currentPublishedSchedule/);assert.match(s,/market_reference\.json/);assert.match(s,/return manualQuoteReference26\[row.match_no\]\?\.rank/);
 assert.match(s,/赛程已公布，开售后显示赔率与预测/);
 assert.match(s,/previewGroup\.filter\(r=>!onlyListed.checked\|\|\(referenceOnly&&snapshotRanked\(r\)\)\)/);
 assert.match(s,/!manualFixtureDate&&activeDay!==latest/);
 assert.match(b,/defaultScheduleDate\(upcoming\.concat\(preview\)\.map\(r=>r\.date\),today\)/);
});
test('real JC renderSaleList displays 26th price-free preview and preserves manual earlier date',()=>{
 const vm=require('node:vm');
 const now=Date.parse('2026-12-24T17:00:00+08:00');
 const row={research_epoch:'V150-2026-12-24',epoch_started_at:'2026-12-24T14:56:00+08:00',official_match_id:'synthetic',match_no:'周六001',issue_date:'2026-12-26',kickoff:'2026-12-27 01:00',home:'A',away:'B',schedule_status:'published',schedule_observed_at:'2026-12-24T16:50:00+08:00',source:'https://webapi.sporttery.cn/gateway/jc/football/getMatchCalculatorV1.qry?poolCode=had&channel=c'};
 const el={saleCount:{},saleList:{querySelectorAll:()=>[]}};
 const context={HomeVisual:{...home,beijingDay:()=>home.beijingDay(now)},Date:class extends Date{static now(){return now}},board:{...row,published_schedule:[row]},isResearchEpoch:r=>r?.research_epoch==='V150-2026-12-24',epochTime:s=>Date.parse(s?.replace(' ','T')+(s?.includes('+')?'':'+08:00')),RESEARCH_EPOCH_AT:row.epoch_started_at,issueDate:r=>r.issue_date,issueKey:r=>r.issue_date+'/'+r.match_no,homeRanking:()=>[],archivedFixtures:()=>new Map(),saleRows:()=>[],onHome:()=>false,safeName:String,compactSummary:r=>r.home+' VS '+r.away,showRankHistory:()=>false,recordLabel:s=>s,renderDailyHero:()=>{},calendarButtons:(a,b,c)=>home.datePicker(b,c),Option:class{},saleDay:{replaceChildren:()=>{}},dayStrip:{},scoreDays:{},marketOnly:{},onlyListed:{},activeDay:'',currentIssue:'',manualFixtureDate:false,calendarStart:'',shiftDay:s=>s,jingcaiSaleStop:()=>"当日停售",showScoredCombos:()=>{},window:{},document:{getElementById:id=>el[id]}};
 vm.createContext(context);
 const text=fs.readFileSync('app.js','utf8');
 vm.runInContext(text.slice(text.indexOf('let selectedArchive=[];'),text.indexOf('function calendarButtons(')),context);
 context.renderSaleList();
 assert.equal(context.activeDay,'2026-12-26');
 assert.match(el.saleList.innerHTML,/A VS B/);assert.match(el.saleList.innerHTML,/赛程已公布，开售后显示赔率与预测/);
 context.board.published_schedule=[];context.renderSaleList();assert.equal(context.activeDay,'2026-12-24');
});
test('existing exact 3d search routes to authorized public statistics site only',()=>{
 const vm=require('node:vm'),s=fs.readFileSync('app.js','utf8');
 const box={},input={value:' 3D '};
 const context={document:{getElementById:id=>id==='matchSearchBody'?box:input}};
 vm.createContext(context);
 vm.runInContext(s.slice(s.indexOf('function renderMatchSearch('),s.indexOf('function renderMatchSearch(')+s.slice(s.indexOf('function renderMatchSearch(')).indexOf('\n}\n')+3),context);
 context.renderMatchSearch();
 assert.match(box.innerHTML,/https:\/\/chenyang1995\.github\.io\/public-statistics\//);
 assert.doesNotMatch(box.innerHTML,/chatgpt\.site/);
});
test('six real source-crosschecked 26th facts are display-only, deduplicated and expire at kickoff',()=>{
 const vm=require('node:vm'),s=fs.readFileSync('app.js','utf8');
 let now=Date.parse('2026-12-25T09:30:00+08:00');
 const meta={research_epoch:'V150-2026-12-24',epoch_started_at:'2026-12-24T14:56:00+08:00'};
 const el={saleCount:{},saleList:{querySelectorAll:()=>[]}};
 const context={HomeVisual:{...home,beijingDay:(t=now)=>home.beijingDay(t)},Date:class extends Date{static now(){return now}},board:{...meta,published_schedule:[]},
   isResearchEpoch:r=>r?.research_epoch===meta.research_epoch,
   epochTime:s=>Date.parse(s?.replace(' ','T')+(s?.includes('+')?'':'+08:00')),RESEARCH_EPOCH_AT:meta.epoch_started_at,
   issueDate:r=>r.issue_date,issueKey:r=>r.issue_date+'/'+r.match_no,homeRanking:()=>[],archivedFixtures:()=>new Map(),saleRows:()=>[],onHome:()=>false,safeName:String,compactSummary:(r,rank,label,state,prices,badge)=>r.home+' VS '+r.away+label+prices+badge,showRankHistory:()=>true,recordLabel:s=>s,renderDailyHero:()=>{},calendarButtons:(a,b,c)=>home.datePicker(b,c),Option:class{},saleDay:{replaceChildren:()=>{}},dayStrip:{},scoreDays:{},marketOnly:{},onlyListed:{},activeDay:'',currentIssue:'',manualFixtureDate:false,calendarStart:'',shiftDay:s=>s,jingcaiSaleStop:()=>"当日停售",showScoredCombos:()=>{},window:{},document:{getElementById:id=>el[id]}};
 vm.createContext(context);vm.runInContext(s.slice(s.indexOf('function homeRowOdds('),s.indexOf('function homeLiveDirections(')),context);vm.runInContext(s.slice(s.indexOf('function rankBadge('),s.indexOf('function compactSummary(')),context);vm.runInContext(s.slice(s.indexOf('let selectedArchive=[];'),s.indexOf('function calendarButtons(')),context);
 context.setMarketReference(JSON.parse(fs.readFileSync("data/market_reference.json","utf8")));
 let rows=context.currentPublishedSchedule();
 assert.equal(rows.length,6);
 assert.deepEqual(Array.from(rows,r=>r.match_no),['周六002','周六005','周六006','周六007','周六016','周六017']);
 assert.equal(rows.every(r=>r.issue_date==='2026-12-26'&&!r.official_match_id&&!r.odds&&!r.pick&&!r.sale_verified&&!r.forecast_version),true);
 assert.equal(rows.filter(r=>r.kickoff.startsWith('2026-12-27')).length,2);
 context.renderSaleList();assert.equal(context.activeDay,'2026-12-26');assert.match(el.saleCount.innerHTML,/6 场/);assert.match(el.saleCount.innerHTML,/上榜 0 场 · 市场参考 4/);assert.deepEqual(Array.from(rows.filter(r=>context.marketSnapshotRank(r)),r=>r.match_no),["周六005","周六007","周六016","周六017"]);context.onlyListed.checked=true;context.renderSaleList();assert.equal((el.saleList.innerHTML.match(/schedule-preview/g)||[]).length,4);context.onlyListed.checked=false;context.renderSaleList();assert.doesNotMatch(el.saleList.innerHTML,/体彩官方计算器|API市场概率排序|相差38分01秒/);assert.match(el.saleList.innerHTML,/单向/);assert.match(el.saleList.innerHTML,/主 <b>2.03<\/b>/);assert.match(el.saleList.innerHTML,/让胜 <b>4.30<\/b>/);assert.match(el.saleList.innerHTML,/rank-card-scored/);assert.equal((el.saleList.innerHTML.match(/schedule-preview ranked/g)||[]).length,4);assert.match(el.saleList.innerHTML,/市场概率 50.9%/);assert.doesNotMatch(el.saleList.innerHTML,/实力模型、综合分、让球方向：待脚本更新/);assert.match(el.saleList.innerHTML,/schedule-preview/);
 context.board.published_schedule=[{...rows[0],...meta,schedule_status:'published',official_match_id:'synthetic-real-id',schedule_observed_at:'2026-12-24T17:20:00+08:00',source:'https://webapi.sporttery.cn/gateway/jc/football/getMatchCalculatorV1.qry?poolCode=had&channel=c'}];
 assert.equal(context.currentPublishedSchedule().length,6);
 assert.equal(context.currentPublishedSchedule()[0].official_match_id,'synthetic-real-id');
 context.board.published_schedule=[];now=Date.parse('2026-12-26T20:31:00+08:00');assert.equal(context.currentPublishedSchedule().length,5);
 now=Date.parse('2026-12-27T00:30:00+08:00');assert.equal(context.currentPublishedSchedule().length,2);
 now=Date.parse('2026-12-27T04:01:00+08:00');assert.equal(context.currentPublishedSchedule().length,0);
});
test('crosschecked schedule supports any issue day, deduplicates and strips all quote/forecast data',()=>{
 const vm=require('node:vm'),s=fs.readFileSync('app.js','utf8'),review=fs.readFileSync('daily-review.js','utf8');
 let now=Date.parse('2026-12-25T12:48:00+08:00');
 const meta={research_epoch:'V150-2026-12-24',epoch_started_at:'2026-12-24T14:56:00+08:00'};
 const context={URL,Date:class extends Date{static now(){return now}},HomeVisual:home,board:{...meta,published_schedule:[]},safeName:String,jingcaiSaleStop:()=>"当日停售",compactSummary:(r,rank,label)=>r.home+' '+r.away+' '+label};
 vm.createContext(context);
 vm.runInContext(review.slice(0,review.indexOf('function savedRow(')),context);
 vm.runInContext('function issueKey(r){return issueDate(r)+"/"+r.match_no}',context);
 vm.runInContext(s.slice(s.indexOf('let selectedArchive=[];'),s.indexOf('function renderSaleList(')),context);
 const data=JSON.parse(fs.readFileSync('data/public_schedule.json','utf8'));
 data.rows[1].odds={home:3};data.rows[1].sale_verified=true;data.rows[1].pick=['主胜'];
 assert.equal(context.setPublicSchedule(data),true);
 assert.equal(context.currentPublishedSchedule().length,21);
 assert.equal(context.currentPublishedSchedule().filter(r=>r.issue_date==='2026-12-27').length,6);
 assert.equal(context.currentPublishedSchedule().every(r=>!r.odds&&!r.sale_verified&&!r.pick&&!context.marketSnapshotRank(r)),true);
 assert.match(context.publishedScheduleLine(context.currentPublishedSchedule()[1]),/开售待核验/);
 assert.equal(context.setMarketReference(JSON.parse(fs.readFileSync('data/market_reference.json','utf8'))),true);
 assert.equal(context.currentPublishedSchedule().length,27);
 assert.equal(context.currentPublishedSchedule().filter(r=>context.marketSnapshotRank(r)).length,4);
 let later={...data,checked_at:'2026-12-25T12:47:30+08:00',rows:[data.rows[0]]};
 assert.equal(context.setPublicSchedule(later),true);assert.equal(context.currentPublishedSchedule().length,27);
 assert.equal(context.setPublicSchedule(data),false);
 assert.equal(context.setPublicSchedule({...later,rows:[{...data.rows[0],sources:[data.rows[0].sources[0]]}]}),false);
 assert.equal(context.currentPublishedSchedule().length,27);
 assert.equal(context.setPublicSchedule({...later,rows:[{...data.rows[0],issue_date:'2026-12-27'}]}),false);
 now=Date.parse('2026-12-27T15:01:00+08:00');assert.equal(context.currentPublishedSchedule().length,9);
});

test("all three analytical market pages merge price-free schedule without manufacturing predictions",()=>{
 const vm=require("node:vm"),s=fs.readFileSync("app.js","utf8");
 const source=s.slice(s.indexOf("function renderGoals()"),s.indexOf("let swipeStart=null"));
 const day="2026-12-26",row={issue_date:day,match_no:"周六001",home:"A",away:"B",kickoff:"2026-12-26 20:00",schedule_status:"crosschecked_public_schedule"};
 const el={combosView:{},marketCards:{},goalsList:{querySelectorAll:()=>[]},goalCount:{}};
 const c={marketKind:"line",showResults:()=>true,document:{getElementById:k=>el[k]},saleRows:()=>[],onHome:()=>true,board:{goal_fixtures:[]},selectedArchive:[],currentPublishedSchedule:()=>[row],issueKey:r=>r.match_no,issueDate:r=>r.issue_date,activeDay:day,showRankHistory:()=>true,marketOnly:{parentElement:{},checked:false},recordLabel:String,compactSummary:(r,rank,title)=>r.home+" vs "+r.away+" "+title,safeName:String,manualQuoteReference26:{}};
 vm.createContext(c);vm.runInContext(source,c);
 for(const [kind,title] of [["line","让球分析待更新"],["goals","进球数分析待更新"],["scores","比分待更新"]]){
   c.marketKind=kind;c.renderGoals();assert.match(el.goalsList.innerHTML,/A vs B/);assert.ok(el.goalsList.innerHTML.includes(title));assert.match(el.goalCount.innerHTML,/共 1 场/);assert.doesNotMatch(el.goalsList.innerHTML,/首选/);
 }
});

test("verified sale facts display current prices independently of model locks and suppress the older fallback",()=>{
 const vm=require('node:vm'),s=fs.readFileSync('app.js','utf8');
 let now=Date.parse('2026-12-26T12:00:00+08:00'); const meta={research_epoch:'V150-2026-12-24',epoch_started_at:'2026-12-24T14:56:00+08:00'};
 const row={...meta,issue_date:'2026-12-26',match_no:'周六007',home:'真实主队',away:'真实客队',kickoff:'2026-12-26 23:00',cutoff:'2026-12-26 22:40',sale_verified:true,official_match_id:'actual-7',sale_source_at:'2026-12-26T11:30:00+08:00',quote_at:'2026-12-26T11:30:00+08:00',forecast_at:null,forecast_version:null,forecast_revision:null,odds:{home:4.5,draw:3.85,away:1.52,handicap_home:2.15,handicap_draw:3.45,handicap_away:2.6},handicap:"+1"};
 const el={saleCount:{},saleList:{querySelectorAll:()=>[]}};
 const context={HomeVisual:{...home,beijingDay:(value=now)=>home.beijingDay(value)},Date:class extends Date{static now(){return now}},board:{...meta,sources:{lottery:{ok:true}},board:[row,{...row,match_no:'周六008',sale_verified:false}],published_schedule:[]},isResearchEpoch:r=>r?.research_epoch===meta.research_epoch,epochTime:s=>Date.parse(s?.replace(' ','T')+(s?.includes('+')?'':'+08:00')),RESEARCH_EPOCH_AT:meta.epoch_started_at,issueDate:r=>r.issue_date,issueKey:r=>r.issue_date+'/'+r.match_no,homeRanking:()=>[],archivedFixtures:()=>new Map(),saleRows:()=>[],onHome:()=>false,safeName:String,compactSummary:(r,rank,label,state,prices,badge)=>r.home+' VS '+r.away+label+prices+badge,showRankHistory:()=>true,recordLabel:s=>s,renderDailyHero:()=>{},calendarButtons:(a,b,c)=>home.datePicker(b,c),Option:class{},saleDay:{replaceChildren:()=>{}},dayStrip:{},scoreDays:{},marketOnly:{},onlyListed:{},activeDay:'',currentIssue:'',manualFixtureDate:false,calendarStart:'',shiftDay:s=>s,jingcaiSaleStop:()=>"当日停售",showScoredCombos:()=>{},window:{},document:{getElementById:id=>el[id]}};
 vm.createContext(context);vm.runInContext(s.slice(s.indexOf('function homeRowOdds('),s.indexOf('function homeLiveDirections(')),context);vm.runInContext(s.slice(s.indexOf('function rankBadge('),s.indexOf('function compactSummary(')),context);vm.runInContext(s.slice(s.indexOf('let selectedArchive=[];'),s.indexOf('function calendarButtons(')),context);
 context.setMarketReference(JSON.parse(fs.readFileSync('data/market_reference.json','utf8')));
 const facts=context.verifiedSaleFacts();assert.equal(facts.length,1);assert.equal(facts[0].forecast_version,null);assert.equal(facts[0].qualified,false);assert.equal(facts[0].odds.away,1.52);
 context.renderSaleList();assert.match(el.saleList.innerHTML,/已开售 · 模型待更新/);assert.match(el.saleList.innerHTML,/客 <b>1.52<\/b>/);assert.doesNotMatch(el.saleList.innerHTML,/55.8%/);
 assert.equal((el.saleList.innerHTML.match(/2026-12-26\/周六007/g)||[]).length,1);
 context.onlyListed.checked=true;context.renderSaleList();assert.doesNotMatch(el.saleList.innerHTML,/真实主队/);
 context.onlyListed.checked=false;
 const refs=context.currentPublishedSchedule().filter(r=>["周六007","周六016","周六017"].includes(r.match_no)); assert.equal(refs.length,3);
 for(const ref of refs.filter(r=>r.match_no!=="周六007"))context.board.board.push({...row,match_no:ref.match_no,issue_date:ref.issue_date,kickoff:ref.kickoff,home:ref.home,away:ref.away,official_match_id:ref.match_no});
 now=Date.parse('2026-12-26T22:40:00+08:00');
 const closedRefs=context.currentPublishedSchedule().filter(r=>["周六007","周六016","周六017"].includes(r.match_no));assert.equal(closedRefs.length,3);
 for(const ref of closedRefs){
   assert.equal(context.marketSnapshotRank(ref),null);
   const html=context.publishedScheduleLine(ref);assert.match(html,/已过停售时间/);assert.doesNotMatch(html,/rank-card|55.8%|单向/);
 }
 now=Date.parse('2026-12-27T00:01:00+08:00');
 const midnightRefs=context.currentPublishedSchedule().filter(r=>["周六016","周六017"].includes(r.match_no));assert.equal(midnightRefs.length,2);for(const ref of midnightRefs)assert.equal(context.marketSnapshotRank(ref),null);
});
