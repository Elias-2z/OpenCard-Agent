// Runs the actual layout policy; does not certify ArkUI rendering or a physical board.
const { test } = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const { stripTypeScriptTypes } = require('node:module');
const vm = require('node:vm');
const code = readFileSync(join(__dirname,
  '../examples/native-card-app/entry/src/main/ets/model/ReadingLayout.ets'), 'utf8')
  .replace(/^import .*;$/gm, '');
const context = vm.createContext({});
vm.runInContext(stripTypeScriptTypes(code).replace(/\bexport\s+/g, '') +
  '\nglobalThis.layout = readingLayout;', context);
const layout = context.layout;

const widgetCode = readFileSync(join(__dirname,
  '../examples/native-card-app/entry/src/main/ets/services/ReadingWidget.ets'), 'utf8')
  .replace(/^import[\s\S]*?;\s*/gm, '');
const widgetContext = vm.createContext({ formBindingData: { createFormBindingData: v => v } });
vm.runInContext(stripTypeScriptTypes(widgetCode).replace(/\bexport\s+/g, '') +
  '\nglobalThis.binding = widgetBinding;', widgetContext);

test('host dimensions survive content refreshes and malformed dimensions are ignored', () => {
  const card = { title: '人月神话', completed: 80, total: 200 };
  const initial = widgetContext.binding(card, 2, 212.3, 212.3);
  const refreshed = { ...initial, ...widgetContext.binding({ ...card, completed: 120 }, 2) };
  assert.equal(refreshed.hostWidth, 212.3);
  assert.equal(refreshed.hostHeight, 212.3);
  assert.equal(refreshed.completedPages, 120);
  assert.equal(refreshed.dimension, 2);
  for (const [w, h] of [[NaN, 200], [Infinity, 200], [200, 0], [-1, 200]]) {
    assert.equal('hostWidth' in widgetContext.binding(card, 2, w, h), false);
  }
});

test('baseline 132/140 vp small cards retain readable type and padding', () => {
  for (const width of [0, 132, 140, 152]) {
    const result = layout('2×2', width, width, 200);
    assert.equal(result.titleSize, 13);
    assert.equal(result.counterSize, 22);
    assert.equal(result.inset, 12);
  }
});
test('larger measured small host grows text roles independently, without unbounded scaling', () => {
  const roomy = layout('2×2', 210, 210, 200);
  assert.equal(roomy.titleSize, 18);
  assert.equal(roomy.counterSize, 30);
  assert.equal(roomy.labelSize, 14);
  assert.equal(roomy.inset, 16);
  assert.deepEqual(layout('2×2', 1000, 1000, 200), roomy);
  assert.equal(layout('2×2', 210, 132, 200).counterSize, 22);
});
test('six digit page counts use two lines instead of squeezing both numbers across a small card', () => {
  for (const total of [10000, 999999]) {
    const result = layout('2×2', 132, 132, total);
    assert.equal(result.stackCounter, true);
    assert.equal(result.counterSize, 18);
    assert.equal(result.titleLines, 2);
  }
  assert.equal(layout('2×2', 132, 132, 9999).stackCounter, false);
});
test('wide and large variants keep their independent baseline and require room on both axes', () => {
  assert.equal(layout('2×4', 285, 132, 200).titleSize, 17);
  assert.equal(layout('2×4', 420, 132, 200).titleSize, 17);
  assert.equal(layout('2×4', 420, 180, 200).titleSize, 24);
  assert.equal(layout('2×4', 480, 210, 200).counterSize, 34);
  assert.equal(layout('2×4', 480, 210, 200).percentSize, 22);
  assert.equal(layout('4×4', 285, 293, 200).titleSize, 24);
  assert.equal(layout('4×4', 420, 420, 200).titleSize, 32);
  assert.equal(layout('4×4', 480, 480, 200).percentSize, 74);
});
