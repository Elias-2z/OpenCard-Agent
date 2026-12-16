// Real model logic, platform-independent substitutes; not ArkUI visual evidence.
const { test } = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const { stripTypeScriptTypes } = require('node:module');
const vm = require('node:vm');
const root = join(__dirname, '../examples/native-card-app/entry/src/main/ets');
const code = readFileSync(join(root, 'model/MobileFace.ets'), 'utf8');
const context = vm.createContext({});
vm.runInContext(stripTypeScriptTypes(code).replace(/\bexport\s+/g, '') + '\nglobalThis.validate = validMobileFace;', context);
const validate = context.validate;
const face = () => ({ version: 1, size: '2x2', kind: 'metric', title: '打印余额', headline: '125.50',
  unit: '元', subtitle: '', rows: [{ label: '本月', value: '剩余', detail: '' }],
  progress: null, total: null, feature: false });
test('each size requires matching descriptor and keeps decimal/code text unchanged', () => {
  for (const size of ['2x2', '2x4', '4x4']) {
    const value = face(); value.size = size;
    assert.equal(validate(value, size), true); assert.equal(value.headline, '125.50');
    assert.equal(validate(value, 'unsupported'), false);
  }
  const value = face(); value.kind = 'entries'; value.rows[0].value = '00-1234';
  assert.equal(validate(value, '2x2'), true); assert.equal(value.rows[0].value, '00-1234');
});
test('unsupported version, kind, malformed rows and over-limit data are rejected', () => {
  for (const mutation of [c => c.version = 2, c => c.kind = 'script', c => c.title = '',
    c => c.title = 'x'.repeat(81), c => c.headline = 'x'.repeat(161), c => c.unit = 'x'.repeat(17),
    c => c.rows = null, c => c.rows = [null], c => c.rows[0].value = 3,
    c => c.rows = Array(7).fill(c.rows[0]), c => c.feature = 'true']) {
    const value = face(); mutation(value); assert.equal(validate(value, '2x2'), false);
  }
  const value = face(); value.kind = 'entries'; value.rows = [];
  assert.equal(validate(value, '2x2'), false);
});
test('progress requires finite ordered nonzero range; metric cannot carry hidden progress', () => {
  const value = face(); value.kind = 'progress'; value.progress = 11; value.total = 30;
  assert.equal(validate(value, '2x2'), true);
  for (const pair of [[11, 0], [-1, 30], [31, 30], [NaN, 30], [11, Infinity], [null, 30]]) {
    value.progress = pair[0]; value.total = pair[1]; assert.equal(validate(value, '2x2'), false);
  }
  value.kind = 'metric'; value.progress = 11; value.total = 30;
  assert.equal(validate(value, '2x2'), false);
});
