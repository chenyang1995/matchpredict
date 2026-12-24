const {test}=require('node:test');const assert=require('node:assert/strict');
const {displayData,markup}=require('./paper-combo.js');
const now=Date.parse('2026-12-24T12:00:00+08:00');
const leg=(id)=>({fixture_id:id,home:'<虚构>',away:'演示',match_no:'周四001',market_name:'胜平负',selections:['主胜'],kickoff:'2026-12-24 20:00',cutoff:'2026-12-24T19:45:00+08:00',route:'A',route_reason:'虚构方向证据',at:'2026-12-24T11:59:00+08:00'});
const good={paper_combo:{version:'paper-combo-v2',at:'2026-12-24T11:59:00+08:00',state:'research_only',groups:[{day:'2026-12-24',size:2,kind:'mixed',research_only:true,featured:true,stake:100,legs:[leg('a'),leg('b')],model_net:10,stress_net:1,illustrative_cover:60,per_leg_stress:1}]}};
test('empty and stale never show candidates',()=>{assert.equal(displayData({},'2026-12-24',now).groups.length,0);assert.equal(displayData(good,'2026-12-24',now+100*60*1000).groups.length,0)});
test('valid paper candidate only, HTML escaped',()=>{assert.equal(displayData(good,'2026-12-24',now).groups.length,1);const s=markup(good,'2026-12-24',now);assert.match(s,/未通过长期收益验证/);assert.match(s,/&lt;虚构&gt;/);assert.match(s,/不单打/);for(const n of [2,3,4,5])assert.match(s,new RegExp(n+'串1'));assert.match(s,/虚构方向证据/);assert.match(s,/优选/);assert.match(s,/其他观察组合/);assert.doesNotMatch(s,/<虚构>/)});
test('no singles and repeated fixtures',()=>{let d=structuredClone(good);d.paper_combo.groups[0].size=1;assert.equal(displayData(d,'2026-12-24',now).groups.length,0);d=structuredClone(good);d.paper_combo.groups[0].legs[1].fixture_id='a';assert.equal(displayData(d,'2026-12-24',now).groups.length,0)});
test('one default featured group, all other groups folded and retained',()=>{
  const d=structuredClone(good),group=d.paper_combo.groups[0];
  d.paper_combo.groups.push({...group,size:3,legs:[leg('c'),leg('d'),leg('e')]},{...group,size:4,legs:[leg('f'),leg('g'),leg('h'),leg('i')]});
  const s=markup(d,'2026-12-24',now),[primary,folded]=s.split('<details class="paper-combo-others">');
  assert.equal((primary.match(/paper-combo-candidate paper-combo-compact/g)||[]).length,1);
  assert.match(folded,/3串1 · 混合/);assert.match(folded,/4串1 · 混合/);
  assert.match(folded,/其他观察组合 <small>2 组/);
});
test('historical fallback uses prior archived picks only, not settlement outcomes',()=>{
 const {historicalGroups}=require('./paper-combo.js');const row=(date,n,conf)=>({date,match_no:'周五00'+n,home:'甲'+n,away:'乙'+n,pick:['主胜'],confidence:conf,result:'客胜',score:'0:9'});
 const history={listed:[row('2026-12-18',1,60),row('2026-12-18',2,59),row('2026-12-18',3,58),row('2026-12-18',4,57)]};
 assert.deepEqual(historicalGroups(history,'2026-12-18',now).groups.map(g=>g.size),[2,3,4]);
 const rendered=markup({},'2026-12-24',now,history);assert.match(rendered,/2026-12-18 历史推演/);assert.match(rendered,/赛果 0:9/);assert.match(rendered,/未中/);assert.doesNotMatch(rendered,/胜平负 客胜/);assert.match(rendered,/不计入新模型的真实战绩/);assert.match(rendered,/其他观察组合/);
 assert.doesNotMatch(markup(good,'2026-12-24',now,history),/2026-12-18 历史推演/);
});
test('historical outcome only evaluated after selections fixed; independent date statistics',()=>{
 const {historicalGroups,historicalOutcome,historicalStats}=require('./paper-combo.js');
 const r=(n,score)=>({date:'2026-12-18',match_no:'周五00'+n,home:'甲'+n,away:'乙'+n,kickoff:'2026-12-18 20:00',pick:['主胜'],confidence:70-n,score,settled:true});
 const h={listed:[r(1,'2:1'),r(2,'1:0'),r(3,'0:1'),r(4,undefined)]};
 const x=historicalGroups(h,'2026-12-18',now);assert.deepEqual(x.groups.map(g=>historicalOutcome(h,x.day,g).state),['hit','miss','pending']);
 const h2=structuredClone(h);h2.listed[0].score='0:1';assert.deepEqual(historicalGroups(h2,'2026-12-18',now),x);
 assert.deepEqual(historicalStats(h,now).map(r=>[r.size,r.total,r.hit,r.miss,r.pending]),[[2,1,1,0,0],[3,1,0,1,0],[4,1,0,0,1]]);
 const handicap={size:2,legs:[{...x.groups[0].legs[0],marketCode:'hhad',line:-1,picks:['让平']},{...x.groups[0].legs[1],marketCode:'ttg',picks:['1球']}]};
 assert.equal(historicalOutcome(h,x.day,handicap).state,'hit');
 const conflict=structuredClone(h);conflict.draws=[{...h.listed[0],score:'2:0'}];assert.equal(historicalOutcome(conflict,x.day,x.groups[0]).state,'pending');
 const voided=structuredClone(h);voided.listed[0].void=true;assert.equal(historicalOutcome(voided,x.day,x.groups[0]).state,'void');
});
