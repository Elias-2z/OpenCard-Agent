import image from '@ohos.multimedia.image';
import { ReadingPreview } from './ReadingPreview';
import { TrendPreview } from './TrendPreview';
import { validTrend } from '../model/TrendCard';
import { UniversalPreview } from './UniversalPreview';
import { validMobileFace } from '../model/MobileFace';
import { CardSize } from '../model/ReadingCard';
import { StudioTheme } from '../model/StudioTheme';
import { onSessionInvalidated, session, sessionEpoch } from '../services/AuthSession';
import { binaryRequest } from '../services/BinaryClient';
import { CaptureInfo, previewSlot, workPath, workPreview, WorkPreviewData } from '../services/WorksClient';

@Component
export struct WorkPreview {
  @Prop @Watch('changed') workId: string = '';
  @Prop @Watch('changed') cardSize: string = '2x2';
  @Prop @Watch('changed') previewEnabled: boolean = true;
  @Prop compact: boolean = false;
  @State private descriptor: WorkPreviewData | null = null;
  @State private pixels: image.PixelMap | null = null;
  @State private message: string = '预览待加载';
  @State private selected: number = 0;
  private sequence: number = 0;
  private visible: boolean = false;
  private unsubscribe: (() => void) | null = null;

  aboutToAppear(): void { this.unsubscribe = onSessionInvalidated(() => this.clear()); }
  aboutToDisappear(): void { this.visible = false; this.clear(); if (this.unsubscribe !== null) { this.unsubscribe(); } }
  private clear(): void {
    this.sequence++; this.descriptor = null; this.selected = 0; this.message = '预览待加载';
    this.releasePixels();
  }
  private releasePixels(): void {
    const old = this.pixels; this.pixels = null;
    if (old !== null) { old.release().catch(() => {}); }
  }
  private changed(): void { this.clear(); if (this.visible && this.previewEnabled) { this.load(); } }
  private async load(index: number = 0): Promise<void> {
    const seq = ++this.sequence; const epoch = sessionEpoch();
    const valid = (): boolean => seq === this.sequence && this.visible && this.previewEnabled && epoch === sessionEpoch() && session() !== null;
    this.releasePixels(); this.message = '正在读取预览…';
    let release: (() => void) | null = null;
    try {
      release = await previewSlot(valid);
      const data = await workPreview(this.workId, this.cardSize);
      if (!valid()) { return; }
      if (data.size !== this.cardSize || (data.trend !== undefined && !validTrend(data.trend)) ||
        (data.face !== undefined && !validMobileFace(data.face, this.cardSize))) {
        throw new Error('预览数据无效，请重新加载。');
      }
      this.descriptor = data; this.selected = index;
      if (data.kind === 'SDK_CAPTURE' && data.items !== undefined && data.items.length > index) {
        const capture = data.items[index];
        const reply = await binaryRequest(workPath(this.workId) + '/previews/' + capture.previewId + '/content', true, valid);
        if (!valid()) { return; }
        const source = image.createImageSource(reply.data);
        try {
          const info = await source.getImageInfo();
          if (info.size.width <= 0 || info.size.height <= 0 || info.size.width * info.size.height > 16000000) {
            throw new Error('截图尺寸超过预览上限。');
          }
          const scale = Math.min(1, (this.compact ? 320 : 800) / Math.max(info.size.width, info.size.height));
          const pixels = await source.createPixelMap({ desiredSize: {
            width: Math.max(1, Math.round(info.size.width * scale)), height: Math.max(1, Math.round(info.size.height * scale)) } });
          if (!valid()) { await pixels.release(); return; }
          this.pixels = pixels;
        } finally { await source.release(); }
        this.message = 'SDK 截图 · ' + capture.widthVp + '×' + capture.heightVp + ' vp · 渲染 ' +
          capture.renderStatus + ' / 视觉 ' + capture.visualStatus;
      } else { this.message = data.kind === 'APP_RENDER' ? 'App 渲染示意 · 非 SDK 截图' : '暂无预览'; }
      if (data.resourceStatus !== 'AVAILABLE') { this.message += ' · 部分资源不可用'; }
    } catch (error) {
      if (valid()) { this.message = error instanceof Error ? error.message : '预览暂不可用'; }
    } finally { if (release !== null) { release(); } }
  }
  private placeholderTitle(): string {
    if (this.message === '正在读取预览…' || this.message === '预览待加载') { return '正在准备预览'; }
    return this.descriptor?.kind === 'NONE' ? '暂无预览' : '预览暂不可用';
  }
  build() {
    Column({ space: 10 }) {
      Column({ space: 10 }) {
        if (this.pixels !== null) {
          Image(this.pixels).width('100%').height(this.compact ? 132 : this.cardSize === '4x4' ? 285 : 164)
            .objectFit(ImageFit.Contain).accessibilityText('当前尺寸的卡片预览')
        } else if (this.descriptor?.kind === 'APP_RENDER' && this.descriptor.face !== undefined) {
          Column() { UniversalPreview({ card: this.descriptor.face }) }
            .width('100%').constraintSize({ maxWidth: this.cardSize === '2x2' ? 132 : 285 })
            .height(this.cardSize === '4x4' ? 285 : 132)
        } else if (this.descriptor?.kind === 'APP_RENDER' && this.descriptor.card !== undefined) {
          Column() {
            ReadingPreview({ card: this.descriptor.card, previewSize: this.cardSize.replace('x', '×') as CardSize, fillHost: true })
          }.width('100%').constraintSize({ maxWidth: this.cardSize === '2x2' ? 132 : 285 })
            .height(this.cardSize === '4x4' ? 285 : 132)
        } else if (this.descriptor?.kind === 'APP_RENDER' && this.descriptor.trend !== undefined) {
          Column() {
            TrendPreview({ card: this.descriptor.trend, previewSize: this.cardSize })
          }.width('100%').constraintSize({ maxWidth: this.cardSize === '2x2' ? 132 : 285 })
            .height(this.cardSize === '4x4' ? 285 : 132)
        } else {
          Column() {
            if (this.message === '正在读取预览…' || this.message === '预览待加载') {
              LoadingProgress().width(28).height(28).color(StudioTheme.accent)
            } else { Image($r('app.media.studio_picture')).width(30).height(30).accessibilityLevel('no') }
          }.width(56).height(56).borderRadius(18).backgroundColor(Color.White).justifyContent(FlexAlign.Center)
          Text(this.placeholderTitle()).fontSize(this.compact ? 14 : 16).fontWeight(FontWeight.Medium).fontColor(StudioTheme.ink)
          Text(this.compact ? '打开详情，查看需求与源码' : '此尺寸的预览尚未就绪，作品记录仍会保留。')
            .fontSize(12).lineHeight(19).fontColor(StudioTheme.secondary).textAlign(TextAlign.Center)
        }
      }.width('100%').constraintSize({ minHeight: this.compact ? 156 : 220 })
        .padding(this.compact ? 14 : 16).justifyContent(FlexAlign.Center).borderRadius(16)
        .linearGradient({ angle: 125, colors: [['#EEE5FF', 0], ['#F5EBFF', 0.55], ['#FFE4DF', 1]] })
      Text(this.message).width('100%').fontSize(12).lineHeight(19).fontColor(StudioTheme.secondary)
      if (!this.compact && this.descriptor?.kind === 'SDK_CAPTURE' && this.descriptor.items !== undefined) {
        Scroll() {
          Row({ space: 8 }) {
            ForEach(this.descriptor.items, (item: CaptureInfo, index: number) => {
              Button((index + 1).toString() + ' · ' + item.widthVp.toString() + '×' + item.heightVp.toString())
                .height(44).padding({ left: 12, right: 12 }).borderRadius(11).fontSize(13)
                .fontColor(this.selected === index ? Color.White : StudioTheme.accent)
                .backgroundColor(this.selected === index ? StudioTheme.accent : StudioTheme.accentSoft)
                .accessibilityText('预览视口 ' + item.widthVp.toString() + '×' + item.heightVp.toString())
                .accessibilitySelected(this.selected === index).onClick(() => { this.load(index); })
            }, (item: CaptureInfo) => item.previewId)
          }
        }.width('100%').scrollable(ScrollDirection.Horizontal).scrollBar(BarState.Off)
      }
    }.width('100%').onVisibleAreaChange([0.0, 0.1], (visible: boolean) => {
      if (visible && !this.visible) { this.visible = true; if (this.previewEnabled) { this.load(); } }
      else if (!visible) { this.visible = false; this.clear(); }
    })
  }
}
