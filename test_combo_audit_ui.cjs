const {test}=require('node:test');const assert=require('node:assert/strict');
const {markup,scoreMarkup}=require('./combo-audit-ui.js');
test('no fabricated real samples',()=>{assert.match(markup({},'jc',true),/0\/1000/);assert.doesNotMatch(markup({},'jc',true),/ROI/);assert.match(scoreMarkup({}),/暂无真实/)});
test('only strategy-specific aggregates and distinct cohorts',()=>{const a={x:{size:2,kind:'mixed',cohort:'featured',independent_groups:3,independent_fixtures:6,group_hits:1,net:-150,roi_pct:-50,drawdown:200,route_hits:{A:{count:2,hit:1}}}};const html=markup(a,'jc',true);assert.match(html,/首选/);assert.match(html,/1\/3/);assert.match(html,/方向 1\/2/);assert.match(html,/不将重叠组合/);assert.match(html,/-50\.0%/)});

test('score comparison clearly separates pending and settled',()=>{const html=scoreMarkup({models:{'pacecal-dc-conditional-shadow-v1':{'进球区间':{hits:0,settled:0,pending:13}}}});assert.match(html,/尚无已结算样本/);assert.match(html,/待赛果 13 场/);assert.doesNotMatch(html,/0\/0/);const s=scoreMarkup({models:{'pacecal-dc-conditional-shadow-v1':{'比分首选':{hits:1,settled:4,pending:2}}}});assert.match(s,/命中观察 1\/4/);assert.match(s,/待赛果 2 场/)});
