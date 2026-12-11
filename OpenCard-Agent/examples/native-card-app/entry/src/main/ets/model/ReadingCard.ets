export interface ReadingCard {
  title: string;
  completed: number;
  total: number;
}

export type CardSize = '2×2' | '2×4' | '4×4';

export const READING_EXAMPLE: string = '做一张阅读进度卡，《人月神话》已经读了 80/200 页。';
export const DEFAULT_READING_CARD: ReadingCard = { title: '人月神话', completed: 80, total: 200 };
export const NEUTRAL_READING_CARD: ReadingCard = { title: '请登录后创建卡片', completed: 0, total: 1 };

export function formatReadingCard(card: ReadingCard): string {
  return '《' + card.title + '》' + card.completed + '/' + card.total + ' 页';
}

const BOOK_PROGRESS: RegExp = /^(?:做一张阅读进度卡[，、：,:]\s*)?《([^《》\n]+)》\s*(?:(?:已经|已)?读了?|已读|阅读进度[：:])?\s*([0-9]{1,6})\s*(?:页\s*)?[/／]\s*([0-9]{1,6})\s*页\s*[。！!.]?$/;

export function parseReadingCard(description: string): ReadingCard | null {
  const match = description.trim().match(BOOK_PROGRESS);
  if (match === null) {
    return null;
  }
  const title = match[1].trim();
  const completed = Number(match[2]);
  const total = Number(match[3]);
  if (title.length === 0 || title.length > 24 || total === 0 || completed > total) {
    return null;
  }
  return { title, completed, total };
}
