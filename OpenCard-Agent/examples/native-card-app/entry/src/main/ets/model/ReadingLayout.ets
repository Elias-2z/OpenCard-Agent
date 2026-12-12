import { CardSize } from './ReadingCard';

export interface ReadingLayout {
  inset: number;
  labelSize: number;
  titleSize: number;
  counterSize: number;
  detailSize: number;
  percentSize: number;
  gaugeStroke: number;
  remainingSize: number;
  titleLines: number;
  stackCounter: boolean;
}

// Sizes are measured in the card renderer's own vp, never inferred from HDMI pixels/VPR.
// Grow individual text roles only when BOTH axes have room; keep a readable baseline.
export function readingLayout(size: CardSize, width: number, height: number, total: number): ReadingLayout {
  const small = size === '2×2';
  const large = size === '4×4';
  const roomy = width >= (small ? 180 : 360) && height >= (large ? 360 : small ? 180 : 165);
  const stackCounter = small && total >= 10000;
  return {
    inset: large ? 18 : roomy ? 16 : 12,
    labelSize: roomy ? 14 : 12,
    titleSize: small ? (roomy ? 18 : 13) : large ? (roomy ? 32 : 24) : (roomy ? 24 : 17),
    counterSize: small ? (roomy ? 30 : stackCounter ? 18 : 22) : roomy ? 34 : 25,
    detailSize: roomy ? 15 : 13,
    percentSize: large ? (roomy ? 74 : 55) : roomy ? 22 : 16,
    gaugeStroke: large ? (roomy ? 12 : 10) : roomy ? 9 : 7,
    remainingSize: roomy ? 14 : 12,
    // Reserve the footer before allowing a long book name to occupy extra lines.
    titleLines: small && height < 160 && stackCounter ? 2 : 3,
    stackCounter
  };
}
