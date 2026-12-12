export interface TrendPoint { label: string; value: number | null; }
export interface TrendCard {
  title: string;
  unit: string;
  points: TrendPoint[];
  sourceLabel: string;
  details: string[];
}

export const TREND_EXAMPLE: string = '生成一张睡眠时长折线卡，单位小时。周一6.5、周二7.2、周三6.8、周四7.6、周五8.0。保留五天数据，4×4显示折线。';
export const EMPTY_TREND: TrendCard = {
  title: '请登录后创建折线卡', unit: '', points: [], sourceLabel: '', details: []
};
export const SAMPLE_TREND: TrendCard = {
  title: '睡眠时长', unit: '小时', sourceLabel: '本地示例数据', details: [],
  points: [{ label: '周一', value: 6.5 }, { label: '周二', value: 7.2 },
    { label: '周三', value: 6.8 }, { label: '周四', value: 7.6 }, { label: '周五', value: 8.0 }]
};

export function validTrend(card: TrendCard): boolean {
  if (!card || typeof card.title !== 'string' || card.title.trim().length === 0 || card.title.length > 24 ||
    typeof card.unit !== 'string' || card.unit.length === 0 || card.unit.length > 12 ||
    typeof card.sourceLabel !== 'string' || card.sourceLabel.length > 80 ||
    !Array.isArray(card.points) || card.points.length < 3 || card.points.length > 7 ||
    !Array.isArray(card.details) || card.details.length > 3) { return false; }
  const labels: string[] = [];
  let measured = 0;
  for (const point of card.points) {
    if (!point || typeof point.label !== 'string' || point.label.trim().length === 0 ||
      point.label.length > 12 || labels.includes(point.label)) { return false; }
    labels.push(point.label);
    if (point.value !== null) {
      if (typeof point.value !== 'number' || !Number.isFinite(point.value) || Math.abs(point.value) > 1e9) {
        return false;
      }
      measured++;
    }
  }
  return measured >= 3 && card.details.every((text: string) => typeof text === 'string' && text.length <= 48);
}

export function parseTrend(text: string): TrendCard {
  try {
    const card = JSON.parse(text) as TrendCard;
    return validTrend(card) ? card : EMPTY_TREND;
  } catch { return EMPTY_TREND; }
}

export function trendLow(card: TrendCard): number {
  return Math.min(...card.points.filter((p: TrendPoint) => p.value !== null).map((p: TrendPoint) => p.value as number));
}
export function trendHigh(card: TrendCard): number {
  return Math.max(...card.points.filter((p: TrendPoint) => p.value !== null).map((p: TrendPoint) => p.value as number));
}
export function trendPath(card: TrendCard): string {
  if (!validTrend(card)) { return ''; }
  const low = trendLow(card);
  const span = trendHigh(card) - low;
  let connected = false;
  let path = '';
  card.points.forEach((p: TrendPoint, i: number) => {
    if (p.value === null) { connected = false; return; }
    const x = 240 * (i + 0.5) / card.points.length;
    const y = span === 0 ? 60 : 115 - 110 * (p.value - low) / span;
    path += (connected ? 'L' : 'M') + x.toFixed(2) + ' ' + y.toFixed(2) + ' ';
    // A tiny segment also displays an isolated point next to missing values.
    path += 'M' + (x - 0.5).toFixed(2) + ' ' + y.toFixed(2) + 'h1 M' + x.toFixed(2) + ' ' + y.toFixed(2) + ' ';
    connected = true;
  });
  return path;
}
