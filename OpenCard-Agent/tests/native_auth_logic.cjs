// SDK-free behavioral tests of the actual .ets service source (Node >= 22.13).
// These exercise logic with platform substitutes, not ArkTS compilation or UI.
const { test } = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const { stripTypeScriptTypes } = require('node:module');
const vm = require('node:vm');
const root = join(__dirname, '../examples/native-card-app/entry/src/main/ets');

function load(file, injected, names) {
  const source = readFileSync(join(root, file), 'utf8').replace(/^\uFEFF/, '')
    .replace(/^import[\s\S]*?;\s*/gm, '');
  const js = stripTypeScriptTypes(source, { mode: 'strip' }).replace(/\bexport\s+/g, '');
  const context = vm.createContext({ clearTrendWidgets: async () => 0, ...injected });
  vm.runInContext(js + `\nglobalThis.result = {${names.join(',')}};`, context);
  return context.result;
}

function widgets(update) {
  const model = load('model/ReadingCard.ets', {}, ['NEUTRAL_READING_CARD','formatReadingCard','parseReadingCard']);
  const files = new Map([['/data/reading-widget-instance-1', '2'], ['/data/reading-widget-instance-2', '3']]);
  const fs = {
    OpenMode: { CREATE: 1, WRITE_ONLY: 2, TRUNC: 4 },
    openSync: path => ({ fd: path }), writeSync: (fd, content) => files.set(fd, content),
    closeSync() {}, fsyncSync() {},
    renameSync(from, to) { files.set(to, files.get(from)); files.delete(from); },
    readTextSync(path) { if (!files.has(path)) throw new Error('missing'); return files.get(path); },
    listFileSync() { return [...files.keys()].map(p => p.slice('/data/'.length)); },
    unlinkSync(path) { files.delete(path); }
  };
  return { files, api: load('services/ReadingWidget.ets', {
    ...model, fs, formBindingData: { createFormBindingData: v => v },
    formProvider: { updateForm: update }
  }, ['applyReadingWidget','clearReadingWidgets','loadReadingWidget']) };
}
const context = { getApplicationContext: () => ({ filesDir: '/data' }) };
const card = name => ({ title: name, completed: 1, total: 2 });

test('logout drains old updateForm before neutral refresh and new account updates', async () => {
  let release, started;
  const ready = new Promise(resolve => { started = resolve; });
  const gate = new Promise(resolve => { release = resolve; });
  const trace = [];
  let first = true, valid = true;
  const { api, files } = widgets(async (id, binding) => {
    if (first) { first = false; started(); await gate; }
    trace.push(binding.bookTitle);
  });
  const a = api.applyReadingWidget(context, card('Alice'), () => valid);
  await ready;
  valid = false;
  const clear = api.clearReadingWidgets(context);
  const b = api.applyReadingWidget(context, card('Bobby'), () => true);
  release();
  await Promise.all([a, clear, b]);
  assert.deepEqual(trace, ['Alice', '请登录后创建卡片', '请登录后创建卡片', 'Bobby', 'Bobby']);
  assert.equal(files.get('/data/reading-widget.txt'), '《Bobby》1/2 页');
});

test('stale queued desktop writes cannot poison the cleanup queue', async () => {
  const { api, files } = widgets(async () => {});
  await assert.rejects(api.applyReadingWidget(context, card('Alice'), () => false));
  assert.equal(await api.clearReadingWidgets(context), 0);
  assert.match(files.get('/data/reading-widget.txt'), /请登录后创建卡片/);
});

test('neutral snapshot persists and failed desktop refreshes are counted', async () => {
  const { api, files } = widgets(async () => { throw { code: 999 }; });
  assert.equal(await api.clearReadingWidgets(context), 2);
  assert.match(files.get('/data/reading-widget.txt'), /请登录后创建卡片/);
});

function sessions() {
  const api = load('services/AuthSession.ets', { clearReadingWidgets: async () => 0 },
    ['bindAuthContext','session','sessionEpoch','invalidateSession','acceptSession','cleanupMessage',
      'cleanupReady','cleanupPending','onSessionInvalidated']);
  api.bindAuthContext(context);
  return api;
}
function login(username) {
  return { accessToken: username.repeat(10), tokenType: 'Bearer',
    expiresAt: '2030-01-01T00:00:00Z', user: { id: username, username, createdAt: 'now' } };
}

test('session is memory-only and invalidate removes identity before awaited cleanup', async () => {
  let release;
  const api = load('services/AuthSession.ets', { clearReadingWidgets: () => new Promise(r => { release = r; }) },
    ['bindAuthContext','session','sessionEpoch','invalidateSession','acceptSession']);
  // A new process/module has no stored token.
  assert.equal(api.session(), null);
  api.bindAuthContext(context);
  const closing = api.invalidateSession();
  assert.equal(api.session(), null);
  assert.equal(api.sessionEpoch(), 1);
  release(0);
  await closing;
});

test('late old-account 401 does not invalidate a newly logged in account', async () => {
  const auth = sessions();
  await auth.acceptSession(login('Alice'));
  let finish;
  const client = load('services/ApiClient.ets', {
    ...auth, checkedApiBase: () => 'http://127.0.0.1:8812',
    http: { HttpDataType: { STRING: 0 }, createHttp: () => ({
      request: () => new Promise(resolve => { finish = resolve; }), destroy() {}
    }) }
  }, ['apiRequest']);
  const old = client.apiRequest('/v1/auth/me', 'GET');
  await auth.acceptSession(login('Bobby'));
  finish({ responseCode: 401, result: '{}' });
  await assert.rejects(old, /状态已变化/);
  assert.equal(auth.session().user.username, 'Bobby');
});

test('current-account 401 clears session', async () => {
  const auth = sessions();
  await auth.acceptSession(login('Alice'));
  const client = load('services/ApiClient.ets', {
    ...auth, checkedApiBase: () => 'http://127.0.0.1:8812',
    http: { HttpDataType: { STRING: 0 }, createHttp: () => ({
      request: async () => ({ responseCode: 401, result: '{}' }), destroy() {}
    }) }
  }, ['apiRequest']);
  await assert.rejects(client.apiRequest('/v1/auth/me', 'GET'), /失效/);
  assert.equal(auth.session(), null);
});

test('network failure reuses task identity without a second create or a new key', async () => {
  const calls = [];
  let failure = true;
  const client = load('services/ReadingGeneration.ets', {
    sessionEpoch: () => 1, onSessionInvalidated() {}, util: { generateRandomUUID: () => 'stable-key' },
    http: { RequestMethod: { POST: 'POST', GET: 'GET' } },
    apiRequest: async (path, method, body, auth, key) => {
      calls.push({ path, key });
      if (path === '/v1/tasks') return JSON.stringify({ task: { requestId: 'req_' + 'a'.repeat(32) } });
      if (path.endsWith('/run')) {
        if (failure) { failure = false; throw new Error('network'); }
        return JSON.stringify({ task: { state: 'COMPLETED' } });
      }
      return JSON.stringify({ card: card('Book') });
    }
  }, ['generateReadingCard']);
  await assert.rejects(client.generateReadingCard('Read Book'), /network/);
  assert.equal((await client.generateReadingCard('Read Book')).title, 'Book');
  assert.equal(calls.filter(c => c.path === '/v1/tasks').length, 1);
  assert.equal(calls[0].key, 'stable-key');
});

test('release transport rejects loopback and cleartext', () => {
  const source = readFileSync(join(root, 'services/ApiConfig.ets'), 'utf8')
    .replace('RELEASE_BUILD: boolean = false', 'RELEASE_BUILD: boolean = true');
  const js = stripTypeScriptTypes(source).replace(/\bexport\s+/g, '');
  const sandbox = vm.createContext({});
  vm.runInContext(js + '\nglobalThis.check = checkedApiBase;', sandbox);
  assert.throws(() => sandbox.check(), /HTTPS/);
});

test('stuck desktop cleanup preserves the barrier without blocking login or logout', async () => {
  const auth = load('services/AuthSession.ets', { clearReadingWidgets: () => new Promise(() => {}) },
    ['bindAuthContext','session','sessionEpoch','invalidateSession','acceptSession','cleanupReady',
      'cleanupPending','cleanupMessage']);
  auth.bindAuthContext(context);
  await auth.acceptSession(login('Alice'));
  assert.equal(auth.session().user.username, 'Alice');
  assert.equal(auth.cleanupReady(), false);
  assert.equal(auth.cleanupPending(), true);
  assert.match(auth.cleanupMessage(), /正在清理/);
  await auth.invalidateSession();
  assert.equal(auth.session(), null);
  await auth.acceptSession(login('Bobby'));
  assert.equal(auth.session().user.username, 'Bobby');
  assert.equal(auth.cleanupReady(), false);
});

function pageController(file, injected, name) {
  // Execute actual non-rendering page lifecycle/actions; ArkUI build DSL needs SDK.
  let source = readFileSync(join(root, file), 'utf8').replace(/^\uFEFF/, '')
    .replace(/^import[\s\S]*?;\s*/gm, '');
  const end = source.includes('  @Builder') ? source.indexOf('  @Builder') : source.indexOf('  build()');
  source = source.slice(0, end) + '\n}';
  source = source.replace(/^@Entry.*$/gm, '').replace(/^@Component.*$/gm, '')
    .replace(/@State\s+/g, '').replace(`struct ${name}`, `class ${name}`);
  const js = stripTypeScriptTypes(source).replace(/\bexport\s+/g, '');
  const sandbox = vm.createContext({ ...injected });
  vm.runInContext(js + `\nglobalThis.Page = ${name};`, sandbox);
  const page = new sandbox.Page();
  page.getUIContext = () => ({ getHostContext: () => context });
  return page;
}

test('cached creator clears A immediately on invalidation and checks every page show/action', async () => {
  const auth = sessions();
  await auth.acceptSession(login('Alice'));
  await Promise.resolve();
  const routes = [], applied = [];
  const model = load('model/ReadingCard.ets', {}, ['NEUTRAL_READING_CARD','READING_EXAMPLE',
    'formatReadingCard','parseReadingCard']);
  const page = pageController('pages/Index.ets', {
    ...auth, ...model, router: { replaceUrl: async route => { routes.push(route.url); } },
    loadReadingViewport: () => ({ width: 0, height: 0 }), loadReadingWidget: () => model.NEUTRAL_READING_CARD,
    applyReadingWidget: async (context, card) => { applied.push(card.title); return 0; }
  }, 'Index');
  page.aboutToAppear(); page.onPageShow();
  page.description = 'Alice private draft'; page.card = card('Alice private book');
  await auth.invalidateSession();
  assert.equal(page.card, null);
  assert.equal(page.description, '');
  page.onPageShow();
  assert.equal(routes.at(-1), 'pages/Login');
  await page.applyToDesktop();
  assert.equal(applied.length, 0);
  await auth.acceptSession(login('Bobby'));
  await Promise.resolve();
  // Back reuses the same instance; it does not call aboutToAppear again.
  page.onPageShow();
  assert.notEqual(page.description, 'Alice private draft');
  assert.notEqual(page.card?.title, 'Alice private book');
  page.aboutToBeDeleted();
});

test('cached my-space clears A and revalidates on page show while cleanup is pending', async () => {
  const auth = sessions();
  await auth.acceptSession(login('Alice')); await Promise.resolve();
  const routes = [];
  const page = pageController('pages/MySpace.ets', {
    ...auth, retryWidgetCleanup() {},
    router: { replaceUrl: async route => { routes.push(route.url); } },
    http: { RequestMethod: { GET: 'GET' } },
    apiRequest: async () => '{"items":[],"nextCursor":null}',
    clearTimeout() {}, setTimeout: () => 1
  }, 'MySpace');
  page.aboutToAppear(); page.onPageShow(); await Promise.resolve();
  page.tasks = [{ requestId: 'Alice-private-task', state: 'COMPLETED' }];
  await auth.invalidateSession();
  assert.equal(page.tasks.length, 0);
  assert.equal(page.username, '');
  page.onPageShow();
  assert.equal(routes.at(-1), 'pages/Login');
  await auth.acceptSession(login('Bobby')); await Promise.resolve();
  page.onPageShow(); await Promise.resolve();
  assert.equal(page.username, 'Bobby');
  assert.equal(page.tasks.length, 0);
  page.aboutToBeDeleted();
});
