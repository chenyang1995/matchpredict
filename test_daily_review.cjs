const test=require("node:test");
const assert=require("node:assert/strict");
const {dailyPoster,reviewData,reviewCounts,issueDate,cleanResearchHistory,researchLock,researchTicket,RESEARCH_EPOCH,RESEARCH_EPOCH_AT}=require("./daily-review.js");
const epoch={research_epoch:RESEARCH_EPOCH,epoch_started_at:RESEARCH_EPOCH_AT};
const at="2026-12-24T15:00:00+08:00";
const meta=(at,id="m")=>({...epoch,sale_verified:true,official_match_id:id,forecast_version:150,forecast_revision:"synthetic",quote_at:at,sale_source_at:at,forecast_at:at});
const row={...meta(at),home:"主队 & A",away:"客队",kickoff:"2026-12-25 04:45",cutoff:"2026-12-24 23:50",match_no:"周四003",score:"3:1",result:"主胜",official_confirmation:true,official_issue:"261224",result_source:"https://www.sporttery.cn/jc/official-result",confirmed_at:"2026-12-25T06:45:00+08:00",at};
const day="2026-12-24";
const history={...epoch,
  draws:[row],
  market_locks:[{...row,line:{value:-2,pick:0,at},goal:{span:3,at}}],
  score_locks:[{...row,picks:[[3,0],[3,1],[2,1]]}],
  sale:[{...row,single:"平",dual:["平","主胜"]}]
};
test("Overnight matches use their issue day and exact pre-match selections",()=>{
  assert.equal(issueDate(row),day);
  assert.equal(dailyPoster("2026-12-25",history),null);
  const data=reviewData(row,history);
  assert.deepEqual(reviewCounts([data]).map(s=>s.hits),[0,1,0,1,1]);
  assert.equal(reviewData({...row,home:"另一队"},history).total,0);
  assert.match(dailyPoster(day,history).source,/主队 &amp; A/);
});
test("No double counting, void or pending grades, or invented scores",()=>{
  const pending={...row,score:null,result:null,official_confirmation:false,match_no:"周四001",official_match_id:"m1"};
  const invalid={...row,score:null,result:null,void:true,match_no:"周四002",official_match_id:"m2"};
  const noLock={...row,match_no:"周四009",official_match_id:"m9"};
  assert.equal(dailyPoster(day,{...epoch,draws:[pending,invalid]}),null);
  const poster=dailyPoster(day,{...epoch,draws:[row,row,pending,invalid,noLock],sale:[row,pending,invalid]});
  assert.match(poster.source,/完赛 1 场.*待赛果 1 场.*作废 1 场/);
  assert.doesNotMatch(poster.source,/周四009/);
  assert.doesNotMatch(poster.source,/比分首选/);
});
test("Daily retention: only five dates, complete issues, and fresh verified poster",(t)=>{
  t.mock.method(Date,"now",()=>Date.parse("2027-01-01T09:00:00+08:00"));
  const {retainDailyPosters,completedReview,withinReviewDays,showRankHistory,latestReviewDay}=require("./daily-review.js");
  const today="2026-12-31";
  const make=(day,num=1,score="2:1")=>({...meta(day+"T16:00:00+08:00",day+"/"+num),home:"Home",away:"Away",kickoff:day+" 20:00",cutoff:day+" 19:45",at:day+"T16:00:00+08:00",match_no:"周"+"日一二三四五六"[new Date(day+"T00:00:00Z").getUTCDay()]+String(num).padStart(3,"0"),score,result:score?"主胜":null,official_confirmation:!!score,official_issue:day,result_source:"https://www.sporttery.cn/jc/official-result",confirmed_at:day+"T23:00:00+08:00"});
  const draws=["24","25","26","27","28","29","30","31"].map(d=>make("2026-12-"+d));
  draws.push(make("2026-12-31",2,null));
  const history={...epoch,draws,sale:draws,daily_posters:{"2026-12-30":{day:"2026-12-30",source:"old cached"}}};
  const kept=retainDailyPosters(history,today,"lime");
  assert.deepEqual(Object.keys(kept),["2026-12-27","2026-12-28","2026-12-29","2026-12-30"]);
  assert.notEqual(kept["2026-12-30"].source,"old cached");
  assert.equal(completedReview(today,history,today),false);
  assert.equal(latestReviewDay(history,today),"2026-12-30");
  assert.equal(withinReviewDays("2026-12-26",5,today),false);
  assert.equal(showRankHistory("2026-12-17",today),true);
  assert.equal(showRankHistory("2026-12-16",today),false);
  const keptPoster=retainDailyPosters({...epoch,draws:[],sale:[],daily_posters:{"2026-12-30":{day:"2026-12-30",source:"<svg>saved</svg>",height:100,theme:"lime"}}},today,"lime");
  assert.equal(keptPoster["2026-12-30"].source,"<svg>saved</svg>");
});
test("old epoch, missing cutoff, late lock and duplicate fixture combinations fail closed",()=>{
 const old={...history,research_epoch:"old"};
 assert.equal(cleanResearchHistory(old),null);
 assert.equal(dailyPoster(day,old),null);
 assert.equal(researchLock({...row,cutoff:undefined}),false);
 assert.equal(researchLock({...row,at:"2026-12-24T13:00:00+08:00"}),false);
 assert.equal(researchLock({...row,at:"2026-12-25T04:00:00+08:00"}),false);
 assert.equal(researchTicket({at,legs:[row,row]}),false);
 const cleaned=cleanResearchHistory({...epoch,sale:[{...row,at:"2026-12-24T13:00:00+08:00"}],draws:[row]});
 assert.deepEqual(cleaned.draws,[]);
 const kept=cleanResearchHistory({...epoch,daily_posters:{"2026-12-22":{day:"2026-12-22",source:"<svg>saved</svg>"},"2026-12-21":{day:"2026-12-21",source:"old cached"}}});
 assert.equal(kept.daily_posters["2026-12-22"].source,"<svg>saved</svg>");
 assert.equal(kept.daily_posters["2026-12-21"],undefined);
});

test("live offers require fresh official quote, verified source and forecast revision",()=>{
 const {freshResearchOffer}=require("./daily-review.js");
 const live={...row,result:null,score:null,official_confirmation:false,odds:{home:1.5,draw:4,away:5}};
 assert.equal(freshResearchOffer(live,Date.parse("2026-12-24T15:05:00+08:00")),true);
 assert.equal(freshResearchOffer(live,Date.parse("2026-12-24T15:40:00+08:00")),true);
 assert.equal(freshResearchOffer(live,Date.parse("2026-12-24T15:41:00+08:00")),false);
 assert.equal(freshResearchOffer({...live,sale_verified:false},Date.parse("2026-12-24T15:05:00+08:00")),false);
 assert.equal(freshResearchOffer({...live,forecast_revision:null},Date.parse("2026-12-24T15:05:00+08:00")),false);
});
test("UI load never reintroduces old reconstructed cache or public legacy history picker",()=>{
 const fs=require("node:fs"),app=fs.readFileSync("app.js","utf8"),bd=fs.readFileSync("beidan.js","utf8");
 assert.doesNotMatch(app,/recovered-parlays\.json|function mixedArchive\(/);
 assert.match(app,/!isResearchEpoch\(data\)\|\|!isResearchEpoch\(history\)/);
 assert.match(bd,/!results.every\(isResearchEpoch\)/);
});

test("official result history guards do not erase the underlying lock",()=>{
 const {officialResultEvidence}=require("./daily-review.js");
 const fake={...row,official_confirmation:false,settled:true,hit:true};
 const doc=cleanResearchHistory({...epoch,sale:[fake],draws:[fake]});
 assert.equal(doc.sale.length,1);assert.equal(doc.sale[0].settled,false);assert.equal(doc.sale[0].score,undefined);
 assert.equal(doc.draws[0].result,undefined);assert.equal(reviewData(fake,{...epoch,sale:[fake]}).done,false);
 assert.equal(officialResultEvidence(row),true);
 for (const patch of [{result_source:"https://other.example/"},{confirmed_at:"2026-12-24T15:00:00+08:00"},{result:"平"},{official_issue:""}])
   assert.equal(officialResultEvidence({...row,...patch}),false);
});
test("frontend honors known external quote audit failure and 48-hour freshness",()=>{
 const {freshResearchOffer}=require("./daily-review.js");
 const now=Date.parse("2026-12-24T15:05:00+08:00"),live={...row,result:null,score:null,odds:{home:1.5,draw:4,away:5}};
 const valid={schema:"v150-external-quote-audit-v1",status:"comparable",eligible:true,source_count:2,checked_at:at,max_age_seconds:60};
 assert.equal(freshResearchOffer({...live,external_quote_audit:valid},now),true);
 for(const patch of [{status:"pending"},{eligible:false},{source_count:1},{checked_at:"2026-12-24 15:00"},{max_age_seconds:48*3600}])
  assert.equal(freshResearchOffer({...live,external_quote_audit:{...valid,...patch}},now),false);
 assert.equal(issueDate({...row,kickoff:"2026-12-26 04:45"}),"");
});
test("ledger display requires exact locks, verified settlements and reconciled money",()=>{
 const {auditedResearchLedger}=require("./daily-review.js");
 const t=Date.parse("2026-12-25T08:00:00+08:00"),leg={...row,locked_at:at,api_fixture_id:"1"};
 const pending={...epoch,legs:[{...leg,result:null,score:null,official_confirmation:false}],stake:100,payout:0,status:"待结算",time:at};
 const settled={...pending,legs:[leg],status:"中奖",payout:190};
 const board={...epoch,initial:1000,invested:100,balance:1090,payout:190,orders:[settled]};
 assert.equal(auditedResearchLedger(board,t).totalsOk,true);
 assert.equal(auditedResearchLedger({...board,balance:999},t).totalsOk,false);
 assert.equal(auditedResearchLedger({...board,orders:[{...settled,legs:[{...leg,official_confirmation:false}]}]},t).orders.length,0);
 assert.equal(auditedResearchLedger({...board,invested:100,payout:0,balance:900,orders:[pending]},t).totalsOk,true);
});
