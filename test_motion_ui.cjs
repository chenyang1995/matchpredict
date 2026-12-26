const test=require("node:test");
const assert=require("node:assert/strict");
const fs=require("node:fs");
const {dailyMotionMode}=require("./motion.js");
const {datePicker}=require("./home-visual.js");
test("Animation rotates A/B/C every 5 hours across Beijing midnight",()=>{
  const d=s=>Date.parse(s);
  assert.equal(dailyMotionMode(d("2026-12-23T16:00:00Z")),"fade");
  assert.equal(dailyMotionMode(d("2026-12-23T20:59:59Z")),"fade");
  assert.equal(dailyMotionMode(d("2026-12-23T21:00:00Z")),"slide");
  assert.equal(dailyMotionMode(d("2026-12-24T02:00:00Z")),"scale");
  assert.equal(dailyMotionMode(d("2026-12-24T07:00:00Z")),"fade");
  assert.equal(dailyMotionMode(d("2026-12-24T16:00:00Z")),"slide");
  assert.equal(dailyMotionMode(d("2026-12-24T17:00:00Z")),"scale");
});
test("Date selector keeps working previous and next controls without dropdown",()=>{
 const html=datePicker(["2026-12-18","2026-12-21","2026-12-22"],"2026-12-21");
 assert.match(html,/data-issue="2026-12-18"/);
 assert.match(html,/data-issue="2026-12-22"/);
 assert.match(html,/周一 21日/);
 assert.doesNotMatch(html,/<select|<option|▾/);
});
test("Five navigation pages preserve IDs, North fourth and simulation fifth",()=>{
 const nav=fs.readFileSync("index.html","utf8").match(/<nav class="nav"[\s\S]*?<\/nav>/)[0];
 assert.deepEqual([...nav.matchAll(/data-page="([^"]+)"/g)].map(m=>m[1]),["home","scores","history","beidan","sim"]);
});
test("Page transition uses CSS rather than requiring Web Animations API",()=>{
 const js=fs.readFileSync("motion.js","utf8");
 const css=fs.readFileSync("motion.css","utf8");
 for(const mode of ["fade","slide","scale"])assert.match(css,new RegExp("mp-page-"+mode));
 assert.match(js,/if\(!button\|\|!motionEnabled\(\)\)return/);
 assert.match(js,/element\.animate\(/);assert.match(js,/pulse\(element,"mp-page-enter"\)/);
 assert.match(css,/animation-duration:380ms/);
});
test("North page is the mixed purchase list and simulation accounts stay separate",()=>{
 const html=fs.readFileSync("index.html","utf8");
 const start=html.indexOf('<section id="beidanPage"');
 const dialog=html.indexOf('<dialog id="storeSlip"');
 assert.ok(start>=0&&dialog>start);
 const fixture=html.slice(start,dialog);
 assert.match(fixture,/id="bdMatches"/);
 assert.match(fixture,/id="bdSlip"/);
 assert.match(fixture,/id="bdMarketSelect"/);
 assert.match(fixture,/id="bdMatches"[^>]*bd-fixture-feed/);
 assert.doesNotMatch(fixture,/id="bdClosed"/);
 assert.match(fixture,/<option value="score">比分<\/option>/);
 assert.match(fixture,/id="bdResults"/);
 assert.match(fixture,/id="bdStats"/);
 assert.match(fixture,/<details class="sheet bd-fold bd-statistics">/);
 assert.match(fixture,/<details class="sheet bd-fold" id="bdPaperFilter">/);
 assert.doesNotMatch(fixture,/id="bdPaper"/);
 const sim=html.slice(html.indexOf('<section id="simulationPage"'),start);
 assert.match(sim,/data-sim-market="jc"/);assert.match(sim,/data-sim-market="beidan"/);
 assert.match(sim,/id="jcSimulationPanel"/);assert.match(sim,/id="bdPaper" hidden/);assert.match(sim,/id="bdCompare"/);
 assert.doesNotMatch(html,/id="beidanStatsPage"/);
});
test("Old photo carousel is removed but daily hero and review poster remain",()=>{
 const html=fs.readFileSync("index.html","utf8");const js=fs.readFileSync("app.js","utf8");
 assert.doesNotMatch(html,/id="posterBox"|class="home-poster"/);
 assert.doesNotMatch(js,/football-home-clean|loadSlide\(/);
 assert.match(html,/id="dailyHomeHero"/);
 assert.match(html,/id="reviewPoster"/);
 assert.match(js,/dailyPoster\(/);
});
