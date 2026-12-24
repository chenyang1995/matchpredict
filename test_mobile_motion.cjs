const test=require("node:test"),assert=require("node:assert/strict"),fs=require("node:fs");
const {swipeIntent,travelDistance}=require("./motion.js");
test("mobile gestures left=next, right=previous and vertical scroll does not flip",()=>{
 assert.equal(swipeIntent(-90,4),1);
 assert.equal(swipeIntent(100,10),-1);
 assert.equal(swipeIntent(-30,0),0);
 assert.equal(swipeIntent(70,85),0);
 assert.equal(swipeIntent(-100,75),0);
});
test("mobile slide is intentionally more visible while desktop remains unchanged",()=>{
 assert.equal(travelDistance(1280),36);
 assert.ok(travelDistance(390)>=100);
 assert.ok(travelDistance(320)>=80);
 assert.ok(travelDistance(740)<=136);
 const css=fs.readFileSync("motion.css","utf8");
 assert.match(css,/mp-swipe-drag/);assert.match(css,/mp-date-enter/);assert.match(css,/prefers-reduced-motion:reduce/);
});
test("theme rotates every 6 Beijing hours independently from 5-hour motion; hero remains daily",()=>{
 const {dailyTheme,dayMode}=require("./home-visual.js"),{dailyMotionMode}=require("./motion.js");
 const d=s=>Date.parse(s);
 assert.equal(dailyTheme(d("2026-12-23T16:00:00Z")),"crimson");
 assert.equal(dailyTheme(d("2026-12-23T21:59:59Z")),"crimson");
 assert.equal(dailyTheme(d("2026-12-23T22:00:00Z")),"amber");
 assert.equal(dailyTheme(d("2026-12-24T04:00:00Z")),"lime");
 assert.equal(dailyTheme(d("2026-12-24T10:00:00Z")),"crimson");
 assert.equal(dailyTheme(d("2026-12-24T16:00:00Z")),"amber");
 assert.equal(dailyMotionMode(d("2026-12-23T21:00:00Z")),"slide");
 assert.equal(dailyTheme(d("2026-12-23T21:00:00Z")),"crimson");
 assert.equal(dailyMotionMode(d("2026-12-23T22:00:00Z")),"slide");
 assert.notEqual(dayMode(d("2026-12-23T16:00:00Z")),dayMode(d("2026-12-24T16:00:00Z")));
 const app=fs.readFileSync("app.js","utf8");
 assert.doesNotMatch(app,/scan_number\s*\?\?\s*0\)\s*%\s*themes/);
 assert.match(app,/HomeVisual.dailyTheme\(\)/);
});
