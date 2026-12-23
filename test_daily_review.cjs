const test=require("node:test");
const assert=require("node:assert/strict");
const {dailyPoster,reviewData,reviewCounts,issueDate}=require("./daily-review.js");
const row={home:"主队 & A",away:"客队",kickoff:"2026-12-23 04:45",match_no:"周二003",score:"3:1"};
const day="2026-12-22";
const history={
  draws:[row],
  market_locks:[{...row,line:{value:-2,pick:0},goal:{span:3}}],
  score_locks:[{...row,picks:[[3,0],[3,1],[2,1]]}],
  sale:[{...row,single:"平",dual:["平","主胜"]}]
};
test("Overnight matches use their issue day and exact pre-match selections",()=>{
  assert.equal(issueDate(row),day);
  assert.equal(dailyPoster("2026-12-23",history),null);
  const data=reviewData(row,history);
  assert.deepEqual(reviewCounts([data]).map(s=>s.hits),[0,1,0,1,1]);
  assert.equal(reviewData({...row,home:"另一队"},history).total,0);
  assert.match(dailyPoster(day,history).source,/主队 &amp; A/);
});
test("No double counting, void or pending grades, or invented scores",()=>{
  const pending={...row,score:null,match_no:"周二001"};
  const invalid={...row,void:true,match_no:"周二002"};
  assert.equal(dailyPoster(day,{draws:[pending,invalid]}),null);
  const poster=dailyPoster(day,{draws:[row,row,pending,invalid]});
  assert.match(poster.source,/完赛 1 场.*待赛果 1 场.*作废 1 场/);
  assert.match(poster.source,/无赛前推荐/);
  assert.doesNotMatch(poster.source,/比分首选/);
});

test("Daily retention: only five dates, complete issues, and one stable poster per date",()=>{
  const {retainDailyPosters,completedReview,withinReviewDays,showRankHistory,latestReviewDay}=require("./daily-review.js");
  const today="2026-12-23";
  const make=(day,num=1,score="2:1")=>({home:"Home",away:"Away",kickoff:day+" 20:00",match_no:"周"+"日一二三四五六"[new Date(day+"T00:00:00Z").getUTCDay()]+String(num).padStart(3,"0"),score});
  const draws=["17","18","19","20","21","22","23"].map(d=>make("2026-12-"+d));
  draws.push(make("2026-12-23",2,null));
  const history={draws, daily_posters:{"2026-12-18":{day:"2026-12-18",source:"expired"},"2026-12-22":{day:"2026-12-22",source:"cached",theme:"amber"}}};
  const kept=retainDailyPosters(history,today,"lime");
  assert.deepEqual(Object.keys(kept),["2026-12-19","2026-12-20","2026-12-21","2026-12-22"]);
  assert.equal(kept["2026-12-22"].source,"cached");
  assert.equal(completedReview(today,history,today),false);
  assert.equal(latestReviewDay(history,today),"2026-12-22");
  assert.equal(withinReviewDays("2026-12-18",5,today),false);
  assert.equal(showRankHistory("2026-12-09",today),true);
  assert.equal(showRankHistory("2026-12-08",today),false);
  assert.equal(showRankHistory("2026-12-24",today),true);
  assert.equal(history.draws.length,8);
});
