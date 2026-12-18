// Actual .ets logic with platform substitutes; no ArkTS/UI/SDK certification.
const { test } = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const { stripTypeScriptTypes } = require('node:module');
const { createHash } = require('node:crypto');
const vm = require('node:vm');
const root = join(__dirname, '../examples/native-card-app/entry/src/main/ets');
function source(file) { return readFileSync(join(root, file), 'utf8').replace(/^import[\s\S]*?;\s*/gm, ''); }
function execute(text, injected, expression) {
  const sandbox = vm.createContext({ ArrayBuffer, Uint8Array, Error, ...injected });
  vm.runInContext(stripTypeScriptTypes(text).replace(/\bexport\s+/g, '') + '\nglobalThis.result = ' + expression, sandbox);
  return sandbox.result;
}
function load(file, injected, names) { return execute(source(file), injected, '{' + names.join(',') + '}'); }
function page(file, name, injected) {
  let text = source(file); text = text.slice(0, text.indexOf('  build()')) + '\n}';
  text = text.replace(/^@Entry.*$/gm, '').replace(/^@Component.*$/gm, '').replace(/@State\s+/g, '')
    .replace('struct ' + name, 'class ' + name);
  const result = execute(text, injected, 'new ' + name + '()');
  result.getUIContext = () => ({ getHostContext: () => ({}) }); return result;
}
function auth() {
  let epoch = 1, active = true, handler;
  return { session: () => active ? { accessToken: 'private-token' } : null, sessionEpoch: () => epoch,
    invalidateSession: async () => { active = false; epoch++; handler?.(); },
    onSessionInvalidated: fn => { handler = fn; return () => { handler = null; }; }, change: () => { epoch++; handler?.(); } };
}
const flush = () => new Promise(resolve => setImmediate(resolve));
const workId = 'wrk_' + 'a'.repeat(32);
function binary(response, state) {
  let requestOptions, destroyed = false;
  const md = { update: async ({ data }) => { md.data = data; }, digest: async () => ({
    data: new Uint8Array(createHash('sha256').update(md.data).digest()) }) };
  const api = load('services/BinaryClient.ets', { ...state, checkedApiBase: () => 'https://example.invalid',
    cryptoFramework: { createMd: () => md }, http: { RequestMethod: { GET: 'GET' }, HttpDataType: { ARRAY_BUFFER: 1 },
      createHttp: () => ({ request: async (url, o) => { requestOptions = o; return typeof response === 'function' ? response() : response; },
        destroy() { destroyed = true; } }) } }, ['binaryRequest']);
  return { ...api, options: () => requestOptions, destroyed: () => destroyed };
}
function reply(length = 300000) {
  const raw = new Uint8Array(length).fill(7);
  return { responseCode: 200, result: raw.buffer, header: { 'Content-Type': 'application/zip',
    'Content-Length': String(length), 'X-Content-SHA256': createHash('sha256').update(raw).digest('hex') } };
}
test('ZIP above JSON cap is bounded, authenticated, verified, and destroys client', async () => {
  const api = binary(reply(), auth()); const result = await api.binaryRequest('/source', false, () => true);
  assert.equal(result.data.byteLength, 300000); assert.equal(api.options().maxLimit, 10 * 1024 * 1024);
  assert.equal(api.options().header.Authorization, 'Bearer private-token');
  assert.equal(api.options().usingCache, false); assert.equal(api.destroyed(), true);
});
test('binary rejects length, media type, hash and oversized content', async () => {
  for (const mutate of [r => r.header['Content-Length'] = '2', r => r.header['Content-Type'] = 'text/html',
    r => r.header['X-Content-SHA256'] = 'f'.repeat(64), r => r.result = new ArrayBuffer(10 * 1024 * 1024 + 1)]) {
    const response = reply(4); mutate(response); const api = binary(response, auth());
    await assert.rejects(api.binaryRequest('/source', false, () => true)); assert.equal(api.destroyed(), true);
  }
});
test('late binary 401 cannot invalidate new account; current 401 invalidates', async () => {
  const state = auth(); let finish; const api = binary(() => new Promise(r => { finish = r; }), state);
  const pending = api.binaryRequest('/source', false, () => true); state.change();
  finish({ responseCode: 401 }); await assert.rejects(pending, /已变化/); assert.notEqual(state.session(), null);
  await assert.rejects(binary({ responseCode: 401 }, state).binaryRequest('/source', false, () => true), /失效/);
  assert.equal(state.session(), null);
});
test('source save verifies before picker and handles cancel, stale picker and partial writes', async () => {
  const state = auth(); let picks = 0, writes = 0, closed = 0, finish, defer = false, partial = false;
  let locations = []; const payload = { data: new ArrayBuffer(3), sha256: 'abc' };
  const api = load('services/SourceExport.ets', { ...state, binaryRequest: async () => payload, workPath: () => '/source',
    picker: { DocumentSaveOptions: class {}, DocumentViewPicker: class { async save() {
      picks++; return defer ? new Promise(r => { finish = r; }) : locations; } } },
    fs: { OpenMode: {}, openSync: () => ({ fd: 1 }), writeSync: () => { writes++; return partial ? 1 : 3; }, closeSync: () => { closed++; } }
  }, ['saveWorkSource']);
  const expected = { status: 'AVAILABLE', bytes: 3, sha256: 'abc' };
  assert.equal(await api.saveWorkSource({}, workId, expected, () => true), false); assert.equal(writes, 0);
  locations = ['content://chosen']; assert.equal(await api.saveWorkSource({}, workId, expected, () => true), true);
  await assert.rejects(api.saveWorkSource({}, workId, { ...expected, bytes: 4 }, () => true)); assert.equal(picks, 2);
  defer = true; const pending = api.saveWorkSource({}, workId, expected, () => true); await flush();
  state.change(); finish(locations); await assert.rejects(pending, /未保存/); assert.equal(writes, 1);
  defer = false; partial = true; await assert.rejects(api.saveWorkSource({}, workId, expected, () => true), /不完整/);
  assert.equal(closed, 2);
});
function listController(state, request) {
  return page('pages/WorksList.ets', 'WorksList', { ...state, worksPage: request,
    router: { replaceUrl() {}, pushUrl() {} }, clearTimeout() {}, setTimeout: () => 1 });
}
function workPage(title) { return { items: [{ workId, title }], nextCursor: null, hasNewWorks: false, syncStatus: { state: 'READY' } }; }
test('search sequence rejects slow replies and pagination preserves query', async () => {
  const calls = [], controller = listController(auth(), (query, cursor) => new Promise(resolve => { calls.push({ query, cursor, resolve }); }));
  controller.aboutToAppear(); controller.onPageShow(); controller.search('latest'); controller.refresh();
  calls[1].resolve(workPage('latest')); await flush();
  calls[0].resolve(workPage('old')); await flush(); assert.equal(controller.items[0].title, 'latest');
  controller.cursor = 'cursor'; const next = controller.fetch(true);
  assert.equal(calls[2].query, 'latest'); assert.equal(calls[2].cursor, 'cursor'); calls[2].resolve(workPage('next')); await next;
});
test('list clears private state on account switch and checks cached page show', async () => {
  const state = auth(); let finish; const controller = listController(state, () => new Promise(r => { finish = r; }));
  controller.aboutToAppear(); controller.onPageShow(); controller.items = [{ title: 'private' }]; controller.query = 'private search';
  state.change(); assert.equal(controller.items.length, 0); assert.equal(controller.query, '');
  finish(workPage('late')); await flush(); assert.equal(controller.items.length, 0);
  controller.onPageShow(); finish(workPage('new')); await flush(); assert.equal(controller.items[0].title, 'new');
});
test('detail clears account data and download is guarded on hidden pages', async () => {
  const state = auth(); let saves = 0;
  const controller = page('pages/WorkDetail.ets', 'WorkDetail', { ...state,
    router: { getParams: () => ({ workId }), replaceUrl() {} },
    workDetail: async () => ({ workId, title: 'private', sizes: ['2x2'], sourceBundle: { status: 'AVAILABLE' } }),
    saveWorkSource: async () => { saves++; return true; } });
  controller.aboutToAppear(); controller.onPageShow(); await flush();
  await controller.download(); assert.equal(saves, 1); controller.onPageHide(); await controller.download(); assert.equal(saves, 1);
  state.change(); assert.equal(controller.data, null); controller.onPageShow(); await flush();
  assert.equal(controller.data.title, 'private'); await state.invalidateSession(); assert.equal(controller.data, null);
});
test('save, cancellation and failure feedback stay distinct and clear on account change', async () => {
  for (const outcome of ['saved', 'cancelled', 'failed']) {
    const state = auth();
    const controller = page('pages/WorkDetail.ets', 'WorkDetail', { ...state,
      router: { getParams: () => ({ workId }), replaceUrl() {} },
      workDetail: async () => ({ workId, sizes: ['2x2'], sourceBundle: { status: 'AVAILABLE' } }),
      saveWorkSource: async () => {
        if (outcome === 'failed') throw new Error('保存失败');
        return outcome === 'saved';
      } });
    controller.aboutToAppear(); controller.onPageShow(); await flush(); await controller.download();
    if (outcome === 'failed') {
      assert.equal(controller.problem, '保存失败'); assert.equal(controller.notice, '');
    } else {
      assert.equal(controller.problem, '');
      assert.match(controller.notice, outcome === 'saved' ? /已保存/ : /已取消/);
    }
    state.change(); assert.equal(controller.problem, ''); assert.equal(controller.notice, '');
  }
});

test('preview queue limits two active requests and safely drains stale waiters', async () => {
  const { previewSlot } = load('services/WorksClient.ets', {}, ['previewSlot']);
  const first = await previewSlot(() => true), second = await previewSlot(() => true); let started = false;
  const stale = previewSlot(() => false), pending = previewSlot(() => true).then(r => { started = true; return r; });
  assert.equal(started, false); first(); await assert.rejects(stale); const third = await pending;
  assert.equal(started, true); first(); second(); third();
});
test('work path validates identifiers and never embeds credentials', () => {
  const { workPath } = load('services/WorksClient.ets', {}, ['workPath']); assert.equal(workPath(workId), '/v1/works/' + workId);
  for (const id of ['../source', workId + '?token=secret', '']) { assert.throws(() => workPath(id)); }
});

test('late decoded preview pixels are released after account invalidation', async () => {
  const state = auth(); let resolvePixels, released = 0, sourceReleased = 0;
  let text = source('components/WorkPreview.ets'); text = text.slice(0, text.indexOf('  build()')) + '\n}';
  text = text.replace(/^@Component.*$/gm, '').replace(/@Watch\('[^']+'\)\s*/g, '')
    .replace(/@(State|Prop)\s*/g, '').replace('export struct WorkPreview', 'class WorkPreview');
  const controller = execute(text, { ...state,
    workPreview: async () => ({ kind: 'SDK_CAPTURE', size: '2x2', resourceStatus: 'AVAILABLE', items: [{ previewId: 'pv_test', widthVp: 140, heightVp: 140 }] }),
    previewSlot: async () => () => {}, workPath: () => '/work', binaryRequest: async () => ({ data: new ArrayBuffer(1) }),
    image: { createImageSource: () => ({ getImageInfo: async () => ({ size: { width: 140, height: 140 } }),
      createPixelMap: () => new Promise(r => { resolvePixels = r; }), release: async () => { sourceReleased++; } }) }
  }, 'new WorkPreview()');
  controller.aboutToAppear(); controller.visible = true;
  const pending = controller.load(); await flush(); assert.equal(typeof resolvePixels, 'function');
  state.change(); resolvePixels({ release: async () => { released++; } }); await pending;
  assert.equal(controller.pixels, null); assert.equal(controller.descriptor, null);
  assert.equal(released, 1); assert.equal(sourceReleased, 1);
});
