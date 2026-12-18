// Execute actual service/page logic with platform substitutes; not UI/runtime evidence.
const { test } = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const { stripTypeScriptTypes } = require('node:module');
const vm = require('node:vm');
const root = join(__dirname, '../examples/native-card-app/entry/src/main/ets');
const id = 'req_' + 'a'.repeat(32), other = 'req_' + 'b'.repeat(32), work = 'wrk_' + 'c'.repeat(32);
const task = (state = 'QUEUED') => ({ requestId: id, state });
const flush = () => new Promise(resolve => setImmediate(resolve));
function load(file, injected, expression, page = false) {
  let text = readFileSync(join(root, file), 'utf8').replace(/^import[\s\S]*?;\s*/gm, '');
  if (page) text = (text.slice(0, text.indexOf('  build()')) + '\n}').replace(/^@Entry.*$/gm, '')
    .replace(/^@Component.*$/gm, '').replace(/@State\s+/g, '').replace('struct CardCreator', 'class CardCreator');
  const context = vm.createContext({ Error, ...injected });
  vm.runInContext(stripTypeScriptTypes(text).replace(/\bexport\s+/g, '') + '\nglobalThis.result = ' + expression, context);
  return context.result;
}
function auth() {
  let epoch = 1; const listeners = [];
  return { session: () => ({}), sessionEpoch: () => epoch,
    onSessionInvalidated: fn => { listeners.push(fn); return () => {}; },
    change: () => { epoch++; listeners.forEach(fn => fn()); } };
}
function service(state, request) {
  let uuid = 0;
  return load('services/CardGeneration.ets', { ...state, apiRequest: request,
    http: { RequestMethod: { POST: 'POST', GET: 'GET' } }, util: { generateRandomUUID: () => 'key-' + (++uuid) } },
    '{submitCard, cardTask, runCard, cancelCard, cardWork, cardDraft}');
}
test('retry reuses idempotency key and existing request; editing input creates another key', async () => {
  const calls = []; let fail = true;
  const api = service(auth(), async (path, method, body, privateCall, key) => {
    calls.push({ path, method, body, key });
    if (path === '/v1/card-tasks' && fail) { fail = false; throw new Error('network'); }
    return JSON.stringify({ task: task() });
  });
  await assert.rejects(api.submitCard('训练11/30天'), /network/);
  await api.submitCard('训练11/30天'); await api.submitCard('训练11/30天');
  const posts = calls.filter(c => c.path === '/v1/card-tasks');
  assert.equal(posts.length, 2); assert.equal(posts[0].key, posts[1].key);
  assert.equal(JSON.parse(posts[1].body).description, '训练11/30天');
  assert.equal(calls.some(c => c.path.endsWith('/run')), false);
  await api.submitCard('其他需求'); assert.notEqual(calls.at(-2).key, posts[0].key);
});
test('late submission from old account is rejected; next account gets fresh key', async () => {
  const state = auth(); let finish; const keys = [];
  const api = service(state, (path, method, body, privateCall, key) => {
    if (path === '/v1/card-tasks') { keys.push(key); return new Promise(r => { finish = r; }); }
    return JSON.stringify({ task: task() });
  });
  const old = api.submitCard('需求'); state.change(); finish(JSON.stringify({ task: task() }));
  await assert.rejects(old, /已变化/);
  const next = api.submitCard('需求'); finish(JSON.stringify({ task: task() })); await next;
  assert.notEqual(keys[0], keys[1]);
});
test('malformed or mismatched task/delivery identities are rejected', async () => {
  const api = service(auth(), async path => JSON.stringify(path.endsWith('/delivery') ?
    { requestId: other, workId: work } : { task: { requestId: other, state: 'COMPLETED' } }));
  for (const fn of [api.cardTask, api.runCard, api.cancelCard, api.cardWork]) {
    await assert.rejects(fn(id), /无效/); await assert.rejects(fn('../bad'), /无效/);
  }
});
function controller(overrides = {}) {
  const state = auth(), navigation = [];
  const page = load('pages/CardCreator.ets', { ...state, router: { replaceUrl() {}, pushUrl: value => navigation.push(value) },
    cardDraft: () => null, submitCard: async () => task(), runCard: async () => task('COMPLETED'), cardWork: async () => work,
    cancelCard: async () => task('CANCELLED'), cardTask: async () => task(), ...overrides }, 'new CardCreator()', true);
  page.aboutToAppear(); page.onPageShow(); page.description = '自然语言需求';
  return { page, state, navigation };
}
test('double tap executes once and page leave suppresses late navigation', async () => {
  let finish, runs = 0;
  const { page, navigation } = controller({ runCard: () => { runs++; return new Promise(r => { finish = r; }); } });
  const first = page.generate(); await page.generate(); await flush(); assert.equal(runs, 1);
  page.onPageHide(); finish(task('COMPLETED')); await first; assert.equal(navigation.length, 0);
});
test('completed result opens stable work; account change clears input and suppresses result', async () => {
  const first = controller(); await first.page.generate();
  assert.equal(first.navigation[0].params.workId, work);
  let finish; const second = controller({ runCard: () => new Promise(r => { finish = r; }) });
  const pending = second.page.generate(); await flush(); second.state.change(); finish(task('COMPLETED')); await pending;
  assert.equal(second.navigation.length, 0); assert.equal(second.page.description, ''); assert.equal(second.page.requestId, '');
});
test('cancel and status query do not invoke generation again', async () => {
  let runs = 0, cancels = 0;
  const { page } = controller({ runCard: async () => { runs++; throw new Error('timeout'); },
    cancelCard: async () => { cancels++; return task('CANCELLED'); } });
  await page.generate(); assert.equal(page.requestId, id);
  await page.refresh(false); await page.refresh(true);
  assert.equal(runs, 1); assert.equal(cancels, 1); assert.equal(page.state, 'CANCELLED');
});

test('page restores session task by querying only, without model execution', async () => {
  let queries = 0, submissions = 0;
  const { page } = controller({ cardDraft: () => ({ description: '原始需求', requestId: id }),
    cardTask: async () => { queries++; return task('PLANNING'); },
    submitCard: async () => { submissions++; return task(); } });
  await flush();
  assert.equal(page.requestId, id); assert.equal(page.state, 'PLANNING');
  assert.equal(queries, 1); assert.equal(submissions, 0);
});
test('draft restoration is isolated by account and exposes a copy', async () => {
  const state = auth(); const api = service(state, async () => JSON.stringify({ task: task() }));
  await api.submitCard('原始需求');
  const copy = api.cardDraft(); copy.description = '修改副本';
  assert.equal(api.cardDraft().description, '原始需求');
  state.change(); assert.equal(api.cardDraft(), null);
});
test('returning from completed work updates status without opening it again', async () => {
  const { page, navigation } = controller({ cardDraft: () => ({ description: '需求', requestId: id }),
    cardTask: async () => task('COMPLETED') });
  await flush(); assert.equal(page.state, 'COMPLETED'); assert.equal(navigation.length, 0);
  await page.refresh(false); assert.equal(navigation[0].params.workId, work);
});
