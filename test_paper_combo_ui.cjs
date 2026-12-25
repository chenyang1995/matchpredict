const {test}=require('node:test');const assert=require('node:assert/strict');
const {displayData,markup}=require('./paper-combo.js');
const now=Date.parse('2026-12-24T16:00:00+08:00');
const leg=(id)=>({fixture_id:id,home:'<虚构>',away:'演示',match_no:'周四001',market_name:'胜平负',selections:['主胜'],kickoff:'2026-12-24 20:00',cutoff:'2026-12-24T19:45:00+08:00',route:'A',route_reason:'虚构方向证据',input_revision:'synthetic',forecast_at:'2026-12-24T15:59:00+08:00',at:'2026-12-24T15:59:00+08:00'});
const good={research_epoch:'V150-2026-12-24',epoch_started_at:'2026-12-24T14:56:00+08:00',paper_combo:{version:'paper-combo-v2',at:'2026-12-24T15:59:00+08:00',state:'research_only',groups:[{day:'2026-12-24',size:2,kind:'mixed',research_only:true,featured:true,stake:100,legs:[leg('a'),leg('b')],model_net:10,stress_net:1,illustrative_cover:60,per_leg_stress:1}]}};
test('empty and stale never show candidates',()=>{assert.equal(displayData({},'2026-12-24',now).groups.length,0);assert.equal(displayData(good,'2026-12-24',now+100*60*1000).groups.length,0)});
test('valid paper candidate only, HTML escaped',()=>{assert.equal(displayData(good,'2026-12-24',now).groups.length,1);const s=markup(good,'2026-12-24',now);assert.match(s,/未通过长期收益验证/);assert.match(s,/&lt;虚构&gt;/);assert.match(s,/不单打/);for(const n of [2,3,4,5])assert.match(s,new RegExp(n+'串1'));assert.match(s,/虚构方向证据/);assert.match(s,/优选/);assert.match(s,/组合分/);assert.match(s,/其他观察组合/);assert.doesNotMatch(s,/<虚构>/)});
test('no singles and repeated fixtures',()=>{let d=structuredClone(good);d.paper_combo.groups[0].size=1;assert.equal(displayData(d,'2026-12-24',now).groups.length,0);d=structuredClone(good);d.paper_combo.groups[0].legs[1].fixture_id='a';assert.equal(displayData(d,'2026-12-24',now).groups.length,0)});
test('one default featured group, all other groups folded and retained',()=>{
  const d=structuredClone(good),group=d.paper_combo.groups[0];
  d.paper_combo.groups.push({...group,size:3,legs:[leg('c'),leg('d'),leg('e')]},{...group,size:4,legs:[leg('f'),leg('g'),leg('h'),leg('i')]});
  const s=markup(d,'2026-12-24',now),[primary,folded]=s.split('<details class="paper-combo-others">');
  assert.equal((primary.match(/paper-combo-candidate paper-combo-compact/g)||[]).length,1);
  assert.match(folded,/3串1 · 混合/);assert.match(folded,/4串1 · 混合/);
  assert.match(folded,/其他观察组合 <small>2 组/);
});
test('historical results never create candidate groups or statistics',()=>{
 const api=require('./paper-combo.js');
 const history={listed:[{date:'2026-12-18',match_no:'周五001',home:'甲',away:'乙',pick:['主胜'],confidence:90,score:'9:0'}]};
 const rendered=markup({},'2026-12-24',now,history);
 assert.match(rendered,/暂无符合条件赛前观察/);assert.doesNotMatch(rendered,/甲|乙|9:0|历史推演/);
 assert.equal(api.historicalGroups,undefined);assert.equal(api.historicalStats,undefined);
});
test('missing epoch, historical timestamps and after-close lock rejected',()=>{
 let d=structuredClone(good);delete d.research_epoch;assert.equal(displayData(d,'2026-12-24',now).groups.length,0);
 d=structuredClone(good);d.paper_combo.groups[0].legs[0].at='2026-12-24T14:55:59+08:00';assert.equal(displayData(d,'2026-12-24',now).groups.length,0);
 d=structuredClone(good);d.paper_combo.groups[0].legs[0].cutoff='2026-12-24T15:55:00+08:00';assert.equal(displayData(d,'2026-12-24',now).groups.length,0);
});

test('empty state has one notice and no empty group selector',()=>{const s=markup({},'2026-12-24',now);assert.equal((s.match(/暂无符合条件赛前观察/g)||[]).length,1);assert.doesNotMatch(s,/其他观察组合/);assert.match(s,/模拟规则/);});
