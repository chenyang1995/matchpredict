const {test}=require('node:test');const assert=require('node:assert/strict');
const {view,markup,highlightFor}=require('./north-paper-combo.js');
const now=Date.parse('2026-12-24T12:00:00+08:00');
const leg=(id,market='handicap')=>({fixture_id:id,day:'2026-12-24',market,home:'<虚构>',away:'演示',market_name:'让球',selection_labels:['胜'],current_sp:[2.5],cutoff:'2026-12-24T20:00:00+08:00',snapshot_at:'2026-12-24T11:59:00+08:00'});
const b={has_errors:false,paper_filter:{version:'north-paper-combo-v2',at:'2026-12-24T11:59:00+08:00',state:'research_only',groups:[{day:'2026-12-24',market:'handicap',market_name:'让球',size:2,research_only:true,featured:true,floating_sp:true,stake:100,legs:[leg('a'),leg('b')],hypothetical_sp_net:10,adverse_sp_net:1,illustrative_cover:60,score:1}],independent_observations:[leg('a'),leg('c','goals')]}};
test('stale and missing never present candidates',()=>{assert.equal(view({},'2026-12-24',now).groups.length,0);assert.equal(view(b,'2026-12-24',now+100*60*1000).groups.length,0)});
test('same-market label cannot hide a mixed leg',()=>{const c=structuredClone(b);c.paper_filter.groups[0].legs[1].market='goals';assert.equal(view(c,'2026-12-24',now).groups.length,0)});
test('mixed group keeps one market per match',()=>{const c=structuredClone(b);c.paper_filter.groups=[{...c.paper_filter.groups[0],market:'mixed',market_name:'混买',legs:[leg('a'),leg('c','goals')]}];assert.equal(view(c,'2026-12-24',now).groups.length,1)});
test('floating SP and mixed observations stay explicit',()=>{const html=markup(b,'2026-12-24',now);assert.match(html,/浮动奖池参考，不是固定赔率/);assert.match(html,/可再组成混买/);assert.match(html,/&lt;虚构&gt;/);assert.match(html,/不追亏/);assert.match(html,/2串1/);assert.match(html,/3串1/);});

test('existing qualified single observation highlights only its matching current SP; no stale, conflicting, or mismatched line',()=>{
 const example=structuredClone(b);
 const fixture={id:'a',date:'2026-12-24',status:'selling',kickoff:'2026-12-24T20:10:00+08:00',cutoff:'2026-12-24T20:00:00+08:00',line:-1,markets:{handicap:{ref_sp:{"3":2.5,"1":3.2,"0":3.6}}}};
 for(const l of [...example.paper_filter.groups[0].legs,...example.paper_filter.independent_observations])l.line=-1;
 assert.equal(highlightFor(example,fixture,fixture.date,now),'3');
 assert.equal(highlightFor(example,{...fixture,line:0},fixture.date,now),null);
 assert.equal(highlightFor(example,{...fixture,publicPreview:true},fixture.date,now),null);
 assert.equal(highlightFor(example,{...fixture,status:'settled'},fixture.date,now),null);
 assert.equal(highlightFor(example,fixture,fixture.date,now+76*60*1000),null);
 assert.equal(highlightFor(example,{...fixture,markets:{handicap:{ref_sp:{"3":2.6}}}},fixture.date,now),null);
 const no=structuredClone(example);no.paper_filter.groups=[];no.paper_filter.independent_observations=[];
 assert.equal(highlightFor(no,fixture,fixture.date,now),null);
 example.paper_filter.independent_observations[0].selection_labels=['负'];example.paper_filter.independent_observations[0].current_sp=[3.6];
 assert.equal(highlightFor(example,fixture,fixture.date,now),null);
});
