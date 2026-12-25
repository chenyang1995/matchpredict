const {test}=require('node:test'), assert=require('node:assert/strict'), fs=require('node:fs');
test('refresh toolbar removes only specifically requested controls; keeps status inside update details',()=>{
 const html=fs.readFileSync('index.html','utf8'),toolbar=html.split('id="refreshBar"')[1].split('</div>\n</div>')[0];
 assert.doesNotMatch(toolbar,/id="motionPreference"|id="sourceStatus"/);
 assert.match(toolbar,/id="manualRefreshBtn"/);
 assert.match(html,/<summary>更新详情<\/summary>[\s\S]*?id="sourceStatus"/);
});
test('manual refresh bypasses north read cache and performs both fresh snapshot reads',()=>{
 const app=fs.readFileSync('app.js','utf8'),north=fs.readFileSync('beidan.js','utf8');
 assert.match(app,/Promise\.allSettled\(\[loadBoard\(\),window\.BeidanUI\?\.activate\(true\)\]\)/);
 assert.match(north,/async function activate\(force=false\)/);
 assert.match(north,/loadedAt<60000&&!force/);
 assert.match(app,/已重新读取竞彩，源端暂无新数据/);
});
