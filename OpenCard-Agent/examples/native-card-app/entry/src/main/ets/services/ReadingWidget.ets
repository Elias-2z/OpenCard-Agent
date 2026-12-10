import common from '@ohos.app.ability.common';
import { BusinessError } from '@ohos.base';
import formBindingData from '@ohos.app.form.formBindingData';
import formProvider from '@ohos.app.form.formProvider';
import fs from '@ohos.file.fs';
import { DEFAULT_READING_CARD, formatReadingCard, parseReadingCard, ReadingCard } from '../model/ReadingCard';

const INSTANCE_PREFIX: string = 'reading-widget-instance-';

function snapshotPath(context: common.Context): string {
  return context.getApplicationContext().filesDir + '/reading-widget.txt';
}

export function loadReadingWidget(context: common.Context): ReadingCard {
  try {
    return parseReadingCard(fs.readTextSync(snapshotPath(context))) ?? DEFAULT_READING_CARD;
  } catch {
    return DEFAULT_READING_CARD;
  }
}

export function widgetBinding(card: ReadingCard, dimension: number): formBindingData.FormBindingData {
  return formBindingData.createFormBindingData({
    dimension,
    bookTitle: card.title,
    completedPages: card.completed,
    totalPages: card.total
  });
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

export async function applyReadingWidget(
  context: common.Context,
  card: ReadingCard
): Promise<number> {
  writeSnapshot(snapshotPath(context), formatReadingCard(card));
  const directory = context.getApplicationContext().filesDir;
  let updated = 0;
  for (const file of fs.listFileSync(directory)) {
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
        throw new Error('Cannot update reading widget: ' + code);
      }
      // The launcher may remove an instance while an app-side refresh is pending.
      forgetReadingWidget(context, id);
    }
  }
  return updated;
}
