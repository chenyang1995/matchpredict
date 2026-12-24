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

test("cross-browser edge travel only decorates priority cards and honors reduced motion",()=>{
 const css=fs.readFileSync("theme-glow.css","utf8"),js=fs.readFileSync("motion.js","utf8"),app=fs.readFileSync("app.js","utf8");
 assert.doesNotMatch(css.split("/* On pointer/mouse desktops")[0],/@property\s+--mp-home-beam-angle|mask-composite:/);
 assert.match(css,/@-webkit-keyframes mp-edge-travel/);
 for(const selector of ["#historyPage .results-panel","#beidanPage .bd-overview","#beidanPage .bd-results","#saleList .compact.ranked"])assert.ok(css.includes(selector));
 assert.doesNotMatch(css.slice(css.indexOf("/* V148: compatible edge beam")),/#rateDashboard|#bdCombo|\.bd-statistics|#mixedSimulation|#directionReference|#bdPaper|#homePage #analysisPanel/);
 assert.match(css,/--edge-secondary/);assert.match(css,/prefers-reduced-motion:reduce/);
 assert.match(js,/motionEnabled = \(\) => !reduce.matches \|\| motionRoot.dataset.fullMotion/);
 assert.match(js,/localStorage.setItem\("mp-full-motion","1"\)/);
 assert.match(css,/html\[data-full-motion="true"\]/);
 assert.match(fs.readFileSync("motion.css","utf8"),/touch-action:pan-y pinch-zoom/);
 assert.match(app,/swipeStart.horizontal\?/);
 assert.equal(travelDistance(844,true),136);
});
