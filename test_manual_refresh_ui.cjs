const {test}=require('node:test'), assert=require('node:assert/strict'), fs=require('node:fs');
test('refresh toolbar removes only specifically requested controls; keeps status inside update details',()=>{
 const html=fs.readFileSync('index.html','utf8'),toolbar=html.split('id="refreshBar"')[1].split('</div>\n</div>')[0];
 assert.doesNotMatch(toolbar,/id="motionPreference"|id="sourceStatus"/);
 assert.match(toolbar,/id="manualRefreshBtn"/);
 assert.match(html,/<summary>更新详情<\/summary>[\s\S]*?id="sourceStatus"/);
});
test('manual refresh bypasses north read cache and performs both fresh snapshot reads',()=>{
 const app=fs.readFileSync('app.js','utf8'),north=fs.readFileSync('beidan.js','utf8');
 assert.match(app,/Promise\.allSettled\(\[loadBoard\(true\),window\.BeidanUI\?\.activate\(true\)\]\)/);
 assert.match(north,/async function activate\(force=false\)/);
 assert.match(north,/loadedAt<60000&&!force/);
 assert.match(app,/已重新读取竞彩，源端暂无新数据/);
});
test('a forced board refresh really rereads all six published datasets and rejects mixed snapshots',async()=>{
 const vm=require('node:vm'),s=fs.readFileSync('app.js','utf8');
 const refs=JSON.parse(fs.readFileSync('data/market_reference.json','utf8'));
 const calls=[],state={snapshot:'2026-12-25T09:00:00+08:00',ledger:'2026-12-25T09:00:00+08:00',ref:refs};
 const context={board:{},marketReference:null,manualQuoteReference26:{},publicSchedule:null,setPublicSchedule:x=>false,setLegacyResults:x=>false,epochTime:x=>Date.parse(x||''),
  fetchGithubJson:async name=>{calls.push(name);if(name==='market_reference.json')return state.ref;return {valid:true,snapshot_id:name==='ledger.json'?state.ledger:state.snapshot}},
  fetchLocalJson:async()=>null,isResearchEpoch:x=>x?.valid===true,acceptEpochData:(data,h)=>{context.board=data;return true}};
 vm.createContext(context);
 vm.runInContext(s.slice(s.indexOf('function setMarketReference('),s.indexOf('function marketSnapshotRank(')),context);
 vm.runInContext(s.slice(s.indexOf('let boardReadPromise='),s.indexOf('let lastResultRead=')),context);
 const first=await context.loadBoard(true);assert.equal(first.marketOk,true);
 assert.equal(calls.length,6);assert.deepEqual(calls.sort(),['board.json','history.json','ledger.json','market_reference.json','public_schedule.json','legacy_results.json'].sort());
 calls.length=0;state.ledger='2026-12-25T08:00:00+08:00';
 await assert.rejects(context.loadBoard(true),/版本不同/);assert.equal(calls.length,6);
 assert.equal(context.board.snapshot_id,state.snapshot);
 state.ledger=state.snapshot;state.ref=null;
 const partial=await context.loadBoard(true);assert.equal(partial.marketOk,false);
 assert.deepEqual(context.marketReference,refs);
 state.ref={...refs,api_quote_at:'2026-12-23T10:00:00+08:00'};
 assert.equal((await context.loadBoard(true)).marketOk,false);assert.deepEqual(context.marketReference,refs);
});
test('north forced read refreshes all three documents and comparison, and skips no-store cache',()=>{
 const north=fs.readFileSync('beidan.js','utf8');
 assert.match(north,/const results=await Promise\.all\(\["beidan\/board\.json","beidan\/history\.json","beidan\/ledger\.json"\]\.map\(readNorthJson\)\)/);
 assert.match(north,/readNorthJson\("beidan_comparison\.json"\)/);assert.match(north,/fetch\(url,\{cache:"no-store"/);
 assert.match(north,/if\(changed\|\|force\|\|auxChanged\)render\(\)/);
 assert.doesNotMatch(north,/if\(busy\)return false/);
});

test('old JC result archive validates 50 factual records without importing new-epoch locks or odds',()=>{
 const vm=require('node:vm'),s=fs.readFileSync('app.js','utf8'),d=require('./daily-review.js');
 const c={Date,RESEARCH_EPOCH_AT:"2026-12-24T14:56:00+08:00",epochTime:x=>Date.parse(x.includes(" ")?x.replace(" ","T")+"+08:00":x),issueDate:d.issueDate,issueKey:r=>d.issueDate(r)+"/"+r.match_no};
 vm.createContext(c); vm.runInContext(s.slice(s.indexOf('let legacyResults=[];'),s.indexOf('let resultStart=')),c);
 const a=JSON.parse(fs.readFileSync('data/legacy_results.json','utf8'));
 assert.equal(c.setLegacyResults(a,Date.parse("2026-12-25T13:30:00+08:00")),true);
 const rows=vm.runInContext('legacyResults',c);assert.equal(rows.length,50);
 assert.ok(Array.from(rows).every(r=>r.legacy&&!r.odds&&!r.pick&&!r.research_epoch));
 assert.equal(c.setLegacyResults({...a,rows:[{...a.rows[0],score:"bad"}]},Date.parse("2026-12-25T13:30:00+08:00")),false);
 assert.equal(vm.runInContext('legacyResults.length',c),50);
});

test('static refresh never sends workflow write API anonymously',()=>{const app=fs.readFileSync('app.js','utf8'),html=fs.readFileSync('index.html','utf8');assert.doesNotMatch(app,/workflows\/.*\/dispatches|requestGithubScan/);assert.match(html,/actions\/workflows\/scan\.yml/);assert.match(html,/actions\/workflows\/beidan\.yml/);});


test('first normal load shows verified preview before history begins; forced reads remain parallel and snapshot checks stay mandatory',async()=>{
 const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),s=fs.readFileSync('app.js','utf8');
 const calls=[],snapshot="2026-12-26T13:47:56+08:00",data={snapshot_id:snapshot,valid:true},preview=[];
 let pendingHistory, releaseHistory;
 const c={board:{},marketReference:null,manualQuoteReference26:{},publicSchedule:null,setMarketReference:()=>false,setPublicSchedule:()=>false,setLegacyResults:()=>false,epochTime:x=>Date.parse(x||''),isResearchEpoch:x=>x?.valid===true,
   renderVerifiedLoadingPreview:x=>{preview.push(x);assert.equal(calls.length,1);assert.equal(c.board.snapshot_id,undefined)},
   fetchGithubJson:(name,force)=>{calls.push([name,force]);if(name==="history.json"&&!force){pendingHistory=true;return new Promise(r=>{releaseHistory=r})}return Promise.resolve(data)},
   fetchLocalJson:async()=>null,acceptEpochData:(d,h)=>{c.board=d;return true}};
 vm.createContext(c);vm.runInContext(s.slice(s.indexOf('let boardReadPromise='),s.indexOf('let lastResultRead=')),c);
 const first=c.loadBoard();await new Promise(r=>setImmediate(r));assert.equal(preview.length,1);assert.equal(pendingHistory,true);assert.equal(c.board.snapshot_id,undefined);
 releaseHistory(data);await first;assert.equal(c.board.snapshot_id,snapshot);assert.equal(calls.length,6);
 calls.length=0;await c.loadBoard(true);assert.equal(calls.length,6);assert.ok(calls.every(x=>x[1]));
});
