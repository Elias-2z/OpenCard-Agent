const { test } = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const { stripTypeScriptTypes } = require('node:module');
const vm = require('node:vm');
const root = join(__dirname, '../examples/native-card-app/entry/src/main/ets');
function load(file, injected, names) {
  const source = readFileSync(join(root, file), 'utf8').replace(/^import[\s\S]*?;\s*/gm, '');
  const js = stripTypeScriptTypes(source, { mode: 'strip' }).replace(/\bexport\s+/g, '');
  const context = vm.createContext(injected);
  vm.runInContext(js + `\nglobalThis.result={${names.join(',')}}`, context);
  return context.result;
}
const model = load('model/TrendCard.ets', {}, ['SAMPLE_TREND','EMPTY_TREND','parseTrend','validTrend','trendPath']);
test('missing readings break lines and invalid responses never become charts', () => {
  const card = JSON.parse(JSON.stringify(model.SAMPLE_TREND));
  card.points[2].value = null;
  const path = model.trendPath(card);
  assert.equal((path.match(/L/g) || []).length, 2);
  assert.equal(model.parseTrend(JSON.stringify(card)).points[2].value, null);
  card.points[1].value = '7.2';
  assert.equal(model.validTrend(card), false);
  assert.equal(model.parseTrend(JSON.stringify(card)).points.length, 0);
});
test('logout queues a neutral refresh after in-flight chart update and stale writes are rejected', async () => {
  const files = new Map([['/data/trend-widget-instance-1', '4']]);
  const fs = {
    OpenMode:{CREATE:1,WRITE_ONLY:2,TRUNC:4},openSync:p=>({fd:p}),writeSync:(p,s)=>files.set(p,s),
    closeSync(){},fsyncSync(){},renameSync(a,b){files.set(b,files.get(a));files.delete(a)},
    readTextSync:p=>files.get(p),listFileSync:()=>[...files.keys()].map(p=>p.slice(6)),unlinkSync:p=>files.delete(p)
  };
  let release, started, first = true, valid = true;
  const ready = new Promise(r=>started=r), gate = new Promise(r=>release=r), trace=[];
  const api = load('services/TrendWidget.ets', {...model,fs,formBindingData:{createFormBindingData:v=>v},
    formProvider:{async updateForm(id,b){if(first){first=false;started();await gate}trace.push(JSON.parse(b.trendJson).title)}}},
    ['applyTrend','clearTrendWidgets','loadTrend']);
  const context={getApplicationContext:()=>({filesDir:'/data'})};
  const update=api.applyTrend(context,model.SAMPLE_TREND,()=>valid);await ready;valid=false;
  const cleanup=api.clearTrendWidgets(context);release();await Promise.all([update,cleanup]);
  assert.deepEqual(trace,['睡眠时长','请登录后创建折线卡']);
  await assert.rejects(api.applyTrend(context,model.SAMPLE_TREND,()=>false));
  assert.equal(api.loadTrend(context).points.length,0);
});
