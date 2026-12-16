export interface MobileRow { label: string; value: string; detail: string; }
export interface MobileFace {
  version: number; size: string; kind: string; title: string; headline: string;
  unit: string; subtitle: string; rows: MobileRow[];
  progress: number | null; total: number | null; feature: boolean;
}
export const EMPTY_MOBILE_FACE: MobileFace = {
  version: 1, size: '2x2', kind: 'metric', title: '卡片', headline: '', unit: '', subtitle: '',
  rows: [], progress: null, total: null, feature: false
};
function bounded(value: string, limit: number): boolean {
  return typeof value === 'string' && value.length <= limit;
}
export function validMobileFace(card: MobileFace, size: string): boolean {
  if (!card || card.version !== 1 || card.size !== size || !['2x2', '2x4', '4x4'].includes(size) ||
    !['metric', 'entries', 'progress'].includes(card.kind) || !bounded(card.title, 80) || card.title.trim().length === 0 ||
    !bounded(card.headline, 160) || !bounded(card.unit, 16) || !bounded(card.subtitle, 160) ||
    typeof card.feature !== 'boolean' || !Array.isArray(card.rows) || card.rows.length > 6) { return false; }
  for (const row of card.rows) {
    if (!row || !bounded(row.label, 80) || !bounded(row.value, 160) || !bounded(row.detail, 160)) { return false; }
  }
  if (card.kind === 'entries' && card.rows.length === 0) { return false; }
  if (card.kind === 'progress') {
    return typeof card.progress === 'number' && Number.isFinite(card.progress) &&
      typeof card.total === 'number' && Number.isFinite(card.total) && card.total > 0 &&
      card.progress >= 0 && card.progress <= card.total;
  }
  return card.progress === null && card.total === null;
}
