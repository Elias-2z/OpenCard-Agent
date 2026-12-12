import common from '@ohos.app.ability.common';
import { BusinessError } from '@ohos.base';
import formBindingData from '@ohos.app.form.formBindingData';
import formProvider from '@ohos.app.form.formProvider';
import fs from '@ohos.file.fs';
import { EMPTY_TREND, parseTrend, TrendCard } from '../model/TrendCard';

const PREFIX: string = 'trend-widget-instance-';
const SNAPSHOT: string = '/trend-widget.json';
function directory(context: common.Context): string { return context.getApplicationContext().filesDir; }
function write(path: string, text: string): void {
  const file = fs.openSync(path + '.tmp', fs.OpenMode.CREATE | fs.OpenMode.WRITE_ONLY | fs.OpenMode.TRUNC);
  try { fs.writeSync(file.fd, text); fs.fsyncSync(file.fd); } finally { fs.closeSync(file); }
  fs.renameSync(path + '.tmp', path);
}
export function loadTrend(context: common.Context): TrendCard {
  try { return parseTrend(fs.readTextSync(directory(context) + SNAPSHOT)); } catch { return EMPTY_TREND; }
}
export function trendBinding(card: TrendCard): formBindingData.FormBindingData {
  return formBindingData.createFormBindingData({ trendJson: JSON.stringify(card) });
}
export function rememberTrend(context: common.Context, id: string): void {
  if (/^\d+$/.test(id)) { write(directory(context) + '/' + PREFIX + id, '4'); }
}
export function isTrendWidget(context: common.Context, id: string): boolean {
  if (!/^\d+$/.test(id)) { return false; }
  try { return fs.accessSync(directory(context) + '/' + PREFIX + id); } catch { return false; }
}
export function forgetTrend(context: common.Context, id: string): void {
  if (!/^\d+$/.test(id)) { return; }
  try { fs.unlinkSync(directory(context) + '/' + PREFIX + id); }
  catch (error) {
    if ((error as BusinessError).code !== 13900002) {
      throw new Error('无法清除折线卡记录：' + (error as BusinessError).code);
    }
  }
}
let tail: Promise<void> = Promise.resolve();
function enqueue(context: common.Context, card: TrendCard, valid: () => boolean, cleanup: boolean): Promise<number> {
  const result = tail.then(async (): Promise<number> => {
    if (!valid()) { throw new Error('登录状态已变化。'); }
    write(directory(context) + SNAPSHOT, JSON.stringify(card));
    let count = 0;
    let failed = 0;
    for (const file of fs.listFileSync(directory(context))) {
      if (!valid()) { break; }
      if (!file.startsWith(PREFIX)) { continue; }
      const id = file.slice(PREFIX.length);
      if (!/^\d+$/.test(id)) { continue; }
      try { await formProvider.updateForm(id, trendBinding(card)); count++; }
      catch (error) {
        const code = (error as BusinessError).code;
        if (code === 16501001 || code === 13900002) { forgetTrend(context, id); }
        else if (cleanup) { failed++; } else { throw new Error('桌面折线卡更新失败：' + code); }
      }
    }
    return cleanup ? failed : count;
  });
  tail = result.then(() => {}).catch(() => {});
  return result;
}
export function applyTrend(context: common.Context, card: TrendCard, valid: () => boolean): Promise<number> {
  return enqueue(context, card, valid, false);
}
export function clearTrendWidgets(context: common.Context): Promise<number> {
  return enqueue(context, EMPTY_TREND, () => true, true);
}
