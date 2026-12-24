const {test}=require('node:test');const assert=require('node:assert/strict');
const {markup,scoreMarkup}=require('./combo-audit-ui.js');
test('no fabricated real samples',()=>{assert.match(markup({},'jc',true),/0\/1000/);assert.doesNotMatch(markup({},'jc',true),/ROI/);assert.match(scoreMarkup({}),/暂无真实/)});
test('only strategy-specific aggregates and distinct cohorts',()=>{const a={x:{size:2,kind:'mixed',cohort:'featured',independent_groups:3,independent_fixtures:6,group_hits:1,net:-150,roi_pct:-50,drawdown:200,route_hits:{A:{count:2,hit:1}}}};const html=markup(a,'jc',true);assert.match(html,/首选/);assert.match(html,/1\/3/);assert.match(html,/方向 1\/2/);assert.match(html,/不将重叠组合/);assert.match(html,/-50\.0%/)});
