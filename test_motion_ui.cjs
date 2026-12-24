const test=require("node:test");
const assert=require("node:assert/strict");
const fs=require("node:fs");
const {dailyMotionMode}=require("./motion.js");
const {datePicker}=require("./home-visual.js");
test("Daily modes use Beijing midnight and rotate C A B",()=>{
  assert.equal(dailyMotionMode(Date.parse("2026-12-23T15:59:59Z")),"scale");
  assert.equal(dailyMotionMode(Date.parse("2026-12-23T16:00:00Z")),"fade");
  assert.equal(dailyMotionMode(Date.parse("2026-12-24T16:00:00Z")),"slide");
  assert.equal(dailyMotionMode(Date.parse("2026-12-25T16:00:00Z")),"scale");
});
test("Date selector keeps working previous and next controls without dropdown",()=>{
 const html=datePicker(["2026-12-18","2026-12-21","2026-12-22"],"2026-12-21");
 assert.match(html,/data-issue="2026-12-18"/);
 assert.match(html,/data-issue="2026-12-22"/);
 assert.match(html,/周一 21日/);
 assert.doesNotMatch(html,/<select|<option|▾/);
});
test("Four navigation pages preserve IDs, new order home scores history simulation",()=>{
 const nav=fs.readFileSync("index.html","utf8").match(/<nav class="nav"[\s\S]*?<\/nav>/)[0];
 assert.deepEqual([...nav.matchAll(/data-page="([^"]+)"/g)].map(m=>m[1]),["home","scores","history","sim"]);
});
test("Page transition uses CSS rather than requiring Web Animations API",()=>{
 const js=fs.readFileSync("motion.js","utf8");
 const css=fs.readFileSync("motion.css","utf8");
 for(const mode of ["fade","slide","scale"])assert.match(css,new RegExp("mp-page-"+mode));
 assert.match(js,/if\(!button\|\|reduce\.matches\)return/);
 assert.match(css,/animation-duration:380ms/);
});
