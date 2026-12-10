import image from '@ohos.multimedia.image';
import { ReadingPreview } from './ReadingPreview';
import { CardSize } from '../model/ReadingCard';
import { onSessionInvalidated, session, sessionEpoch } from '../services/AuthSession';
import { binaryRequest } from '../services/BinaryClient';
import { CaptureInfo, previewSlot, workPath, workPreview, WorkPreviewData } from '../services/WorksClient';

@Component
export struct WorkPreview {
  @Prop workId: string = '';
  @Prop @Watch('changed') size: string = '2x2';
  @Prop @Watch('changed') enabled: boolean = true;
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
  private changed(): void { this.clear(); if (this.visible && this.enabled) { this.load(); } }
  private async load(index: number = 0): Promise<void> {
    const seq = ++this.sequence; const epoch = sessionEpoch();
    const valid = (): boolean => seq === this.sequence && this.visible && this.enabled && epoch === sessionEpoch() && session() !== null;
    this.releasePixels(); this.message = '正在读取预览…';
    let release: (() => void) | null = null;
    try {
      release = await previewSlot(valid);
      const data = await workPreview(this.workId, this.size);
      if (!valid()) { return; }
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
  build() {
    Column({ space: 8 }) {
      if (this.pixels !== null) {
        Image(this.pixels).width('100%').height(this.compact ? 120 : 280).objectFit(ImageFit.Contain)
      } else if (this.descriptor?.kind === 'APP_RENDER' && this.descriptor.card !== undefined) {
        ReadingPreview({ card: this.descriptor.card, previewSize: this.size.replace('x', '×') as CardSize })
          .width(this.compact ? 150 : 280).height(this.compact ? 150 : 220)
      }
      Text(this.message).fontSize(12).fontColor('#625976')
      if (!this.compact && this.descriptor?.kind === 'SDK_CAPTURE' && this.descriptor.items !== undefined) {
        Row({ space: 8 }) {
          ForEach(this.descriptor.items, (item: CaptureInfo, index: number) => {
            Button((index + 1).toString()).onClick(() => { this.load(index); })
          })
        }
      }
    }.width('100%').onVisibleAreaChange([0.0, 0.1], (visible: boolean) => {
      if (visible && !this.visible) { this.visible = true; if (this.enabled) { this.load(); } }
      else if (!visible) { this.visible = false; this.clear(); }
    })
  }
}
