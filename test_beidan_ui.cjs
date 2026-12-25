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

test("North public preview restores only crosschecked facts, never sale locks or SP",()=>{
 const {validPublicNorth,northPreviewRows}=require("./beidan.js");
 const data=require("./data/beidan/public_schedule.json"),at=Date.parse("2026-12-25T13:10:00+08:00");
 const rows=validPublicNorth(data,at);assert.equal(rows.length,83);
 assert.deepEqual(rows.reduce((a,r)=>(a[r.date]=(a[r.date]||0)+1,a),{}),{"2026-12-26":56,"2026-12-27":23,"2026-12-28":4});
 assert.ok(rows.every(r=>!r.cutoff&&!r.markets&&!r.status&&!r.odds&&!isUpcoming(r,at)));
 assert.equal(northPreviewRows(rows,[{issue:"26128",no:1}],at).length,82);
 assert.equal(northPreviewRows(rows,[],Date.parse("2026-12-29T05:00:00+08:00")).length,83);
 assert.equal(validPublicNorth({...data,sources:[data.sources[0]]},at).length,83);
});
test("North legacy archive has 219 records without market data or new-cycle predictions",()=>{
 const {validNorthArchive}=require("./beidan.js");
 const rows=validNorthArchive(require("./data/beidan/archive_results.json"));
 assert.equal(rows.length,219);assert.equal(rows.filter(r=>r.status==="settled").length,211);
 assert.equal(rows.filter(r=>r.status==="void").length,1);
 assert.ok(rows.every(r=>!r.markets&&!r.cutoff&&r.legacyArchive&&!isUpcoming(r)));
});

test("North tab rendering keeps all future schedules visible in each market without consuming the legacy ledger",()=>{
 const vm=require("node:vm"), fs=require("node:fs"), contents=fs.readFileSync("beidan.js","utf8");
 const {validPublicNorth,validNorthArchive,northPreviewRows,isUpcoming}=require("./beidan.js");
 const at=Date.parse("2026-12-25T13:10:00+08:00");
 const publicRows=validPublicNorth(require("./data/beidan/public_schedule.json"),at),archiveRows=validNorthArchive(require("./data/beidan/archive_results.json"));
 const els={bdListTitle:{},bdListCount:{},bdMatches:{},bdClosed:{},bdClosedCount:{},bdClosedBox:{}};
 const c={date:"2026-12-26",currentDate:"2026-12-26",view:"schedule",marketView:"mixed",matchSearch:"",openMatches:new Set(),doc:{history:{fixtures:{}},publicRows,archiveRows},$:id=>els[id],label:{handicap:"让球",goals:"进球数",score:"比分"},esc:String,empty:String,searchedRows:x=>x,isLive:()=>false,isUpcoming:r=>isUpcoming(r,at),northPreviewRows:(p,o)=>northPreviewRows(p,o,at),scrollList:()=>{},fixture:()=>{throw Error("preview entered official fixture")},closedFixture:()=>{throw Error("preview entered closed official fixture")}};
 vm.createContext(c);
 vm.runInContext(contents.slice(contents.indexOf("function publicFixture("),contents.indexOf("function render(){")),c);
 c.renderMatches([]);assert.equal((els.bdMatches.innerHTML.match(/class="bd-fixture"/g)||[]).length,0);assert.equal((els.bdClosed.innerHTML.match(/class="bd-fixture/g)||[]).length,56);assert.match(els.bdClosed.innerHTML,/西悉尼流浪者/);assert.match(els.bdListCount.textContent,/0 场/);assert.doesNotMatch(els.bdClosed.innerHTML,/SP /);
 c.currentDate="2026-12-27";c.renderMatches([]);assert.match(els.bdClosedCount.textContent,/23 场/);
 c.currentDate="2026-12-28";c.renderMatches([]);assert.match(els.bdClosedCount.textContent,/4 场/);
 assert.equal(c.doc.history.fixtures.length,undefined);
});
