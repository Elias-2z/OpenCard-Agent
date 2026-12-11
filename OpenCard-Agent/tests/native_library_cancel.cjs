// Actual BinaryClient/SourceExport source with platform substitutes, not SDK certification.
const { test } = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const { stripTypeScriptTypes } = require('node:module');
const { createHash } = require('node:crypto');
const vm = require('node:vm');
const root = join(__dirname, '../examples/native-card-app/entry/src/main/ets');

function load(file, injected, names) {
  const source = readFileSync(join(root, file), 'utf8').replace(/^import[\s\S]*?;\s*/gm, '');
  const sandbox = vm.createContext({ ArrayBuffer, Uint8Array, Error, ...injected });
  vm.runInContext(stripTypeScriptTypes(source).replace(/\bexport\s+/g, '') +
    '\nglobalThis.result = {' + names.join(',') + '}', sandbox);
  return sandbox.result;
}

function auth() {
  let epoch = 1, active = { accessToken: 'Alice-private-token' }, invalidations = 0;
  const handlers = new Set();
  const state = {
    session: () => active,
    sessionEpoch: () => epoch,
    onSessionInvalidated(handler) { handlers.add(handler); return () => handlers.delete(handler); },
    async invalidateSession() {
      active = null; epoch++; invalidations++;
      for (const handler of [...handlers]) handler();
    },
    async changeAccount() { await state.invalidateSession(); active = { accessToken: 'Bobby-private-token' }; epoch++; },
    listeners: () => handlers.size,
    invalidations: () => invalidations
  };
  return state;
}

function response() {
  const bytes = new Uint8Array([1, 2, 3]);
  return { responseCode: 200, result: bytes.buffer, header: {
    'Content-Type': 'application/zip', 'Content-Length': '3',
    'X-Content-SHA256': createHash('sha256').update(bytes).digest('hex')
  } };
}

function client(state, request, cancel = () => {}) {
  let destroys = 0;
  const api = load('services/BinaryClient.ets', {
    ...state, checkedApiBase: () => 'https://example.invalid',
    cryptoFramework: { createMd: () => {
      let bytes;
      return { update: async blob => { bytes = blob.data; }, digest: async () => ({
        data: new Uint8Array(createHash('sha256').update(bytes).digest()) }) };
    } },
    http: { RequestMethod: { GET: 'GET' }, HttpDataType: { ARRAY_BUFFER: 1 },
      createHttp: () => ({ request, destroy() { destroys++; cancel(); } }) }
  }, ['binaryRequest']);
  return { ...api, destroys: () => destroys };
}

test('logout destroys a pending download immediately and unregisters after cancellation', async () => {
  const state = auth(); let rejectRequest;
  const api = client(state, () => new Promise((resolve, reject) => { rejectRequest = reject; }),
    () => rejectRequest(new Error('request cancelled')));
  const pending = api.binaryRequest('/source', false, () => true);
  const rejected = assert.rejects(pending, /cancelled/);
  assert.equal(state.listeners(), 1);
  const logout = state.invalidateSession();
  assert.equal(api.destroys(), 1);
  await logout; await rejected;
  assert.equal(state.listeners(), 0);
  assert.equal(api.destroys(), 1);
});

test('late successful download after cancellation cannot open a save picker or write files', async () => {
  const state = auth(); let finish, picks = 0, writes = 0;
  // Simulate a platform callback arriving even after destroy was requested.
  const api = client(state, () => new Promise(resolve => { finish = resolve; }));
  const save = load('services/SourceExport.ets', {
    ...state, ...api, workPath: () => '/work',
    picker: { DocumentSaveOptions: class {}, DocumentViewPicker: class {
      async save() { picks++; return ['file://chosen']; }
    } },
    fs: { OpenMode: {}, openSync: () => ({ fd: 1 }), writeSync: () => { writes++; return 3; }, closeSync() {} }
  }, ['saveWorkSource']);
  const pending = save.saveWorkSource({}, 'work', { bytes: 3,
    sha256: response().header['X-Content-SHA256'] }, () => true);
  const rejected = assert.rejects(pending, /已变化/);
  await state.changeAccount(); assert.equal(api.destroys(), 1);
  finish(response()); await rejected;
  assert.equal(picks, 0); assert.equal(writes, 0); assert.equal(state.listeners(), 0);
  assert.equal(api.destroys(), 1);
});

test('current-account 401 invalidates and destroys exactly once without leaking subscription', async () => {
  const state = auth(); const api = client(state, async () => ({ responseCode: 401 }));
  await assert.rejects(api.binaryRequest('/source', false, () => true), /失效/);
  assert.equal(state.session(), null); assert.equal(state.invalidations(), 1);
  assert.equal(state.listeners(), 0); assert.equal(api.destroys(), 1);
});

test('late old-account 401 cannot invalidate the replacement account', async () => {
  const state = auth(); let finish;
  const api = client(state, () => new Promise(resolve => { finish = resolve; }));
  const pending = api.binaryRequest('/source', false, () => true);
  const rejected = assert.rejects(pending, /已变化/);
  await state.changeAccount(); finish({ responseCode: 401 }); await rejected;
  assert.equal(state.session().accessToken, 'Bobby-private-token');
  assert.equal(state.invalidations(), 1); assert.equal(state.listeners(), 0); assert.equal(api.destroys(), 1);
});

test('success and network failure both unsubscribe before later account invalidation', async () => {
  for (const networkFailure of [false, true]) {
    const state = auth(); const api = client(state, async () => {
      if (networkFailure) throw new Error('offline');
      return response();
    });
    const pending = api.binaryRequest('/source', false, () => true);
    if (networkFailure) await assert.rejects(pending, /offline/);
    else assert.equal((await pending).data.byteLength, 3);
    assert.equal(state.listeners(), 0); assert.equal(api.destroys(), 1);
    await state.invalidateSession(); assert.equal(api.destroys(), 1);
  }
});
