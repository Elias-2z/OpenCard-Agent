import common from '@ohos.app.ability.common';
import { BusinessError } from '@ohos.base';
import formBindingData from '@ohos.app.form.formBindingData';
import formProvider from '@ohos.app.form.formProvider';
import fs from '@ohos.file.fs';
import { NEUTRAL_READING_CARD, formatReadingCard, parseReadingCard, ReadingCard } from '../model/ReadingCard';

const INSTANCE_PREFIX: string = 'reading-widget-instance-';
const VIEWPORT_PREFIX: string = 'reading-desktop-viewport-';

export interface ReadingViewport {
  width: number;
  height: number;
}

export function loadReadingViewport(context: common.Context, dimension: number): ReadingViewport {
  try {
    const path = context.getApplicationContext().filesDir + '/' + VIEWPORT_PREFIX + dimension;
    const values = fs.readTextSync(path).split(',');
    const width = Number(values[0]);
    const height = Number(values[1]);
    if (validViewport(width, height)) {
      return { width, height };
    }
  } catch {
    // No desktop viewport has been recorded for this size yet.
  }
  return { width: 0, height: 0 };
}

function validViewport(width: number, height: number): boolean {
  return Number.isFinite(width) && Number.isFinite(height) && width > 0 && height > 0;
}

export function saveReadingViewport(context: common.Context, dimension: number, width: number, height: number): void {
  if ((dimension === 2 || dimension === 3 || dimension === 4) && validViewport(width, height)) {
    const path = context.getApplicationContext().filesDir + '/' + VIEWPORT_PREFIX + dimension;
    writeSnapshot(path, width.toString() + ',' + height.toString());
  }
}

function snapshotPath(context: common.Context): string {
  return context.getApplicationContext().filesDir + '/reading-widget.txt';
}

export function loadReadingWidget(context: common.Context): ReadingCard {
  try {
    return parseReadingCard(fs.readTextSync(snapshotPath(context))) ?? NEUTRAL_READING_CARD;
  } catch {
    return NEUTRAL_READING_CARD;
  }
}

interface ReadingWidgetPayload {
  dimension: number;
  bookTitle: string;
  completedPages: number;
  totalPages: number;
  hostWidth?: number;
  hostHeight?: number;
}

export function widgetBinding(
  card: ReadingCard, dimension: number, width: number = 0, height: number = 0
): formBindingData.FormBindingData {
  const payload: ReadingWidgetPayload = {
    dimension,
    bookTitle: card.title,
    completedPages: card.completed,
    totalPages: card.total
  };
  // This board does not dispatch onSizeChange in the form renderer. Pass the host's
  // own initial dimensions too. Content-only updates must not erase that metadata.
  if (validViewport(width, height)) {
    payload.hostWidth = width;
    payload.hostHeight = height;
  }
  return formBindingData.createFormBindingData(payload);
}

function writeSnapshot(path: string, content: string): void {
  const temporary = path + '.new';
  const file = fs.openSync(temporary, fs.OpenMode.CREATE | fs.OpenMode.WRITE_ONLY | fs.OpenMode.TRUNC);
  try {
    fs.writeSync(file.fd, content);
    fs.fsyncSync(file.fd);
  } finally {
    fs.closeSync(file);
  }
  fs.renameSync(temporary, path);
}

export function rememberReadingWidget(context: common.Context, id: string, dimension: number): void {
  if (/^\d+$/.test(id)) {
    const directory = context.getApplicationContext().filesDir;
    writeSnapshot(directory + '/' + INSTANCE_PREFIX + id, dimension.toString());
  }
}

export function forgetReadingWidget(context: common.Context, id: string): void {
  if (/^\d+$/.test(id)) {
    const path = context.getApplicationContext().filesDir + '/' + INSTANCE_PREFIX + id;
    try {
      fs.unlinkSync(path);
    } catch (error) {
      if ((error as BusinessError).code !== 13900002) {
        throw new Error('Cannot remove reading widget record: ' + (error as BusinessError).code);
      }
    }
  }
}

async function applySnapshot(
  context: common.Context,
  card: ReadingCard,
  valid: () => boolean,
  tolerateErrors: boolean = false
): Promise<number> {
  if (!valid()) { throw new Error('登录状态已变化。'); }
  writeSnapshot(snapshotPath(context), formatReadingCard(card));
  const directory = context.getApplicationContext().filesDir;
  let updated = 0;
  let failed = 0;
  for (const file of fs.listFileSync(directory)) {
    if (!valid()) { break; }
    if (!file.startsWith(INSTANCE_PREFIX)) {
      continue;
    }
    const id = file.slice(INSTANCE_PREFIX.length);
    if (!/^\d+$/.test(id)) {
      continue;
    }
    try {
      const dimension = Number(fs.readTextSync(directory + '/' + file));
      await formProvider.updateForm(id, widgetBinding(card, dimension));
      updated++;
    } catch (error) {
      const code = (error as BusinessError).code;
      if (code !== 16501001 && code !== 13900002) {
        if (tolerateErrors) { failed++; continue; }
        throw new Error('Cannot update reading widget: ' + code);
      }
      // The launcher may remove an instance while an app-side refresh is pending.
      forgetReadingWidget(context, id);
    }
  }
  return tolerateErrors ? failed : updated;
}

// Never race a logout's final neutral refresh against an in-flight updateForm.
let mutationTail: Promise<void> = Promise.resolve();

function enqueueMutation(operation: () => Promise<number>): Promise<number> {
  const result = mutationTail.then(operation);
  mutationTail = result.then(() => {}).catch(() => {});
  return result;
}

export function applyReadingWidget(
  context: common.Context, card: ReadingCard, valid: () => boolean
): Promise<number> {
  return enqueueMutation(() => applySnapshot(context, card, valid));
}

export function clearReadingWidgets(context: common.Context): Promise<number> {
  return enqueueMutation(() => applySnapshot(context, NEUTRAL_READING_CARD, () => true, true));
}
