const {test}=require('node:test');const assert=require('node:assert/strict');
const {view,markup}=require('./north-paper-combo.js');
const now=Date.parse('2026-12-24T12:00:00+08:00');
const leg=(id,market='handicap')=>({fixture_id:id,day:'2026-12-24',market,home:'<虚构>',away:'演示',market_name:'让球',selection_labels:['胜'],current_sp:[2.5],cutoff:'2026-12-24T20:00:00+08:00',snapshot_at:'2026-12-24T11:59:00+08:00'});
const b={has_errors:false,paper_filter:{version:'north-paper-combo-v2',at:'2026-12-24T11:59:00+08:00',state:'research_only',groups:[{day:'2026-12-24',market:'handicap',market_name:'让球',size:2,research_only:true,featured:true,floating_sp:true,stake:100,legs:[leg('a'),leg('b')],hypothetical_sp_net:10,adverse_sp_net:1,illustrative_cover:60,score:1}],independent_observations:[leg('a'),leg('c','goals')]}};
test('stale and missing never present candidates',()=>{assert.equal(view({},'2026-12-24',now).groups.length,0);assert.equal(view(b,'2026-12-24',now+100*60*1000).groups.length,0)});
test('same-market label cannot hide a mixed leg',()=>{const c=structuredClone(b);c.paper_filter.groups[0].legs[1].market='goals';assert.equal(view(c,'2026-12-24',now).groups.length,0)});
test('mixed group keeps one market per match',()=>{const c=structuredClone(b);c.paper_filter.groups=[{...c.paper_filter.groups[0],market:'mixed',market_name:'混买',legs:[leg('a'),leg('c','goals')]}];assert.equal(view(c,'2026-12-24',now).groups.length,1)});
test('floating SP and mixed observations stay explicit',()=>{const html=markup(b,'2026-12-24',now);assert.match(html,/浮动奖池参考，不是固定赔率/);assert.match(html,/可再组成混买/);assert.match(html,/&lt;虚构&gt;/);assert.match(html,/不追亏/);assert.match(html,/2串1/);assert.match(html,/3串1/);});
