const test=require("node:test");
const assert=require("node:assert/strict");
const {isUpcoming,reviewRow}=require("./beidan.js");
const now=Date.parse("2026-12-24T09:37:00+08:00");
test("North future sales stay in fixtures; past, settled and void rows belong to result area",()=>{
 assert.equal(isUpcoming({status:"selling",cutoff:"2026-12-24T12:00:00+08:00"},now),true);
 assert.equal(isUpcoming({status:"scheduled",cutoff:"2026-12-24T12:00:00+08:00"},now),true);
 assert.equal(isUpcoming({status:"selling",cutoff:"2026-12-24T09:00:00+08:00"},now),false);
 assert.equal(isUpcoming({status:"settled",cutoff:"2026-12-24T08:00:00+08:00"},now),false);
 assert.equal(isUpcoming({status:"pending",cutoff:"2026-12-24T08:00:00+08:00"},now),false);
});
test("Batch review shows locked score, direction, goals and explicit hit/miss/pending without inventing grades",()=>{
 const r={id:"x",markets:{score:{winning:"1:2"},goals:{winning:"3"},handicap:{winning:"0"}}};
 const entry=(strategy,market,picks,result)=>({strategy,legs:[{id:"x",market,picks}],settlement:result});
 const orders=[entry("比分前三","score",["1:2","1:1","0:0"],{status:"settled",hit:true}),
 entry("方向单向","handicap",["3"],{status:"settled",hit:false}),
 entry("进球数首选","goals",["3"],null),
 entry("比分首选","score",["1:2"],{status:"void",hit:null})];
 const a=reviewRow(r,orders);assert.equal(a.hits,1);assert.equal(a.misses,1);
 assert.deepEqual(a.entries.map(x=>x.state),["hit","miss","pending","void"]);
 assert.equal(a.entries[0].winning,"1:2");
 assert.equal(reviewRow({id:"historical"},orders).entries.length,0);
});
