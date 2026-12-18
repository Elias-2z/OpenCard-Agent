import common from '@ohos.app.ability.common';
import router from '@ohos.router';
import { cleanupReady, onSessionInvalidated, session, sessionEpoch } from '../services/AuthSession';
import { CardSize, NEUTRAL_READING_CARD, formatReadingCard, parseReadingCard,
  READING_EXAMPLE, ReadingCard } from '../model/ReadingCard';
import { ReadingPreview } from '../components/ReadingPreview';
import { saveCardPng } from '../services/CardImageExport';
import { applyReadingWidget, loadReadingViewport, loadReadingWidget, ReadingViewport } from '../services/ReadingWidget';
import { generateReadingCard } from '../services/ReadingGeneration';

const CARD_SNAPSHOT_ID: string = 'reading-preview-snapshot';
const PAGE_COLOR: string = '#F5F3FC';
const INK: string = '#241B3E';
const SECONDARY: string = '#625976';
const ACCENT: string = '#5127D9';
const ACCENT_SURFACE: string = '#EFE9FF';
const BORDER_COLOR: string = '#E8E1F5';

@Entry
@Component
struct Index {
  @State private description: string = READING_EXAMPLE;
  @State private card: ReadingCard | null = parseReadingCard(READING_EXAMPLE);
  @State private previewSize: CardSize = '2×4';
  @State private desktopViewport: ReadingViewport = { width: 0, height: 0 };
  @State private problem: string = '';
  @State private result: string = '';
  @State private busy: boolean = false;
  @State private generating: boolean = false;
  private readonly sizes: CardSize[] = ['2×2', '2×4', '4×4'];
  private pageEpoch: number = -1;
  private releaseInvalidation: (() => void) | null = null;

  aboutToAppear(): void {
    this.releaseInvalidation = onSessionInvalidated(() => this.clearPrivateState());
    this.ensureCurrentSession();
  }

  onPageShow(): void { this.ensureCurrentSession(); this.readDesktopViewport(); }

  aboutToBeDeleted(): void {
    if (this.releaseInvalidation !== null) { this.releaseInvalidation(); }
  }

  private clearPrivateState(): void {
    this.card = null; this.description = ''; this.problem = ''; this.result = '';
    this.busy = false; this.generating = false; this.pageEpoch = -1;
  }

  private ensureCurrentSession(): boolean {
    if (session() === null) {
      this.clearPrivateState();
      router.replaceUrl({ url: 'pages/Login' });
      return false;
    }
    if (!cleanupReady()) {
      this.clearPrivateState();
      router.replaceUrl({ url: 'pages/MySpace' });
      return false;
    }
    if (this.pageEpoch === sessionEpoch()) { return true; }
    if (this.pageEpoch !== sessionEpoch()) {
      this.description = READING_EXAMPLE; this.card = parseReadingCard(READING_EXAMPLE);
      this.problem = ''; this.result = ''; this.busy = false; this.generating = false;
      this.pageEpoch = sessionEpoch();
    }
    const context = this.getUIContext().getHostContext() as common.UIAbilityContext | undefined;
    if (context) {
      const saved = loadReadingWidget(context);
      if (saved.title !== NEUTRAL_READING_CARD.title) {
        this.description = formatReadingCard(saved);
        this.card = saved;
      }
    }
    return true;
  }

  private readDesktopViewport(): void {
    const context = this.getUIContext().getHostContext() as common.UIAbilityContext | undefined;
    if (context) {
      const dimension = this.previewSize === '2×2' ? 2 : this.previewSize === '2×4' ? 3 : 4;
      this.desktopViewport = loadReadingViewport(context, dimension);
    }
  }

  private previewWidth(): number {
    if (this.desktopViewport.width > 0) {
      return this.getUIContext().px2vp(this.desktopViewport.width);
    }
    return this.previewSize === '2×2' ? 132 : 285;
  }

  private previewAspectRatio(): number {
    if (this.desktopViewport.width > 0) {
      return this.desktopViewport.width / this.desktopViewport.height;
    }
    return this.previewWidth() / (this.previewSize === '4×4' ? 293 : 132);
  }

  private preparePreview(): void {
    if (!this.ensureCurrentSession()) { return; }
    const parsed = parseReadingCard(this.description);
    this.card = parsed;
    this.result = '';
    this.problem = parsed === null
      ? '请用《书名》80/200 页的格式。书名最多 24 字，总页数须大于 0，已读不能超过总页数。'
      : '';
  }

  private async generateOnline(): Promise<void> {
    if (!this.ensureCurrentSession()) { return; }
    if (this.busy || this.description.trim().length === 0) {
      return;
    }
    this.busy = true;
    this.generating = true;
    this.problem = '';
    this.result = '';
    const epoch = sessionEpoch();
    try {
      const generated = await generateReadingCard(this.description);
      if (epoch !== sessionEpoch()) { return; }
      this.card = generated;
      this.getUIContext().getPromptAction().showToast({ message: '卡片已生成' });
    } catch (error) {
      if (epoch !== sessionEpoch()) {
        if (session() === null) { router.replaceUrl({ url: 'pages/Login' }); }
        return;
      }
      this.problem = error instanceof Error ? error.message : '连接生成服务失败，请检查 Mac 端服务。';
    } finally {
      if (epoch === sessionEpoch()) { this.generating = false; this.busy = false; }
    }
  }

  private async applyToDesktop(): Promise<void> {
    if (!this.ensureCurrentSession()) { return; }
    const card = this.card;
    if (this.busy || card === null) {
      return;
    }
    this.busy = true;
    this.result = '';
    const epoch = sessionEpoch();
    try {
      const context = this.getUIContext().getHostContext() as common.UIAbilityContext;
      const updated = await applyReadingWidget(context, card,
        () => session() !== null && epoch === sessionEpoch());
      if (epoch !== sessionEpoch()) { return; }
      this.result = updated === 0
        ? '内容已保存。请在系统桌面长按 OpenCard Studio，选择「阅读进度」及所需尺寸（当前预览 ' + this.previewSize + '）。'
        : '已更新 ' + updated + ' 个桌面阅读卡片，保留各自尺寸。';
    } catch {
      if (epoch !== sessionEpoch()) { return; }
      this.result = '桌面卡片操作未完成，请在系统桌面检查卡片后重试。';
    } finally {
      if (epoch === sessionEpoch()) { this.busy = false; }
    }
  }

  private async exportPng(): Promise<void> {
    if (!this.ensureCurrentSession()) { return; }
    if (this.busy || this.card === null) {
      return;
    }
    this.busy = true;
    this.result = '';
    const epoch = sessionEpoch();
    try {
      const uiContext = this.getUIContext();
      const context = uiContext.getHostContext() as common.UIAbilityContext;
      const snapshot = await uiContext.getComponentSnapshot()
        .get(CARD_SNAPSHOT_ID, { waitUntilRenderFinished: true });
      try {
        if (epoch !== sessionEpoch()) { return; }
        const suffix = this.previewSize.replace('×', 'x');
        const saved = await saveCardPng(context, snapshot, 'OpenCard-' + suffix + '.png');
        if (epoch !== sessionEpoch()) { return; }
        this.result = saved ? '图片已保存。' : '已取消保存。';
      } finally {
        await snapshot.release();
      }
    } catch {
      if (epoch !== sessionEpoch()) { return; }
      this.result = '无法保存图片，请重试。';
    } finally {
      if (epoch === sessionEpoch()) { this.busy = false; }
    }
  }

  @Builder
  private pageHeading() {
    Row({ space: 12 }) {
      Column({ space: 6 }) {
        Text('OpenCard Studio').fontSize(14).fontWeight(FontWeight.Medium).fontColor('#F1E9FF')
        Text('创作卡片').fontSize(34).fontWeight(FontWeight.Bold).fontColor(Color.White)
      }.layoutWeight(1).alignItems(HorizontalAlign.Start)

      Stack() {
        Column().width(57).height(68).borderRadius(13).backgroundColor('#FDBE70')
          .rotate({ angle: 16 }).position({ x: 28, y: 5 })
        Column({ space: 7 }) {
          Row().width(22).height(6).borderRadius(3).backgroundColor('#613DEE')
          Row().width(32).height(5).borderRadius(3).backgroundColor('#CFBFFF')
          Row().width(20).height(5).borderRadius(3).backgroundColor('#CFBFFF')
        }.width(60).height(72).alignItems(HorizontalAlign.Start).justifyContent(FlexAlign.Center)
          .padding({ left: 12 }).borderRadius(13).backgroundColor('#FFF8FF')
          .rotate({ angle: -12 }).position({ x: 9, y: 12 })
      }.width(91).height(88).accessibilityLevel('no-hide-descendants')
    }.width('100%').alignItems(VerticalAlign.Center)
      .padding({ top: 20, bottom: 20, left: 22, right: 20 })
      .linearGradient({
        angle: 112,
        colors: [['#4220B4', 0], ['#6339E9', 0.65], ['#8555F3', 1]]
      }).borderRadius(24)
  }

  @Builder
  private requestEditor() {
    Column({ space: 11 }) {
      Row({ space: 6 }) {
        Text('卡片需求').fontSize(18).fontWeight(FontWeight.Bold).fontColor(INK).layoutWeight(1)
        Button('填入示例')
          .fontSize(14).fontWeight(FontWeight.Medium).fontColor(ACCENT).backgroundColor(ACCENT_SURFACE)
          .height(36).padding({ left: 12, right: 12 }).enabled(!this.busy)
          .onClick(() => {
            this.description = READING_EXAMPLE;
            this.preparePreview();
          })
      }.width('100%')

      TextArea({ text: this.description, placeholder: '描述你想要的卡片' })
        .fontSize(16).height(92).maxLength(160).enabled(!this.busy)
        .fontColor(INK).placeholderColor(SECONDARY)
        .padding(12).backgroundColor('#FAF8FF').borderRadius(14)
        .border({ width: 1, color: BORDER_COLOR })
        .onChange((value: string) => {
          this.description = value;
        })

      Button('创作其他类型卡片').width('100%').enabled(!this.busy)
        .onClick(() => { router.pushUrl({ url: 'pages/CardCreator' }); })

      Row({ space: 8 }) {
        Button(this.generating ? '生成中' : '联网生成')
          .fontSize(15).fontWeight(FontWeight.Medium).fontColor(Color.White)
          .backgroundColor(ACCENT).borderRadius(13).height(46).layoutWeight(1)
          .enabled(!this.busy && this.description.trim().length > 0)
          .onClick(() => { this.generateOnline(); })
        Button('本地预览')
          .fontSize(15).fontWeight(FontWeight.Medium).fontColor(ACCENT)
          .backgroundColor(ACCENT_SURFACE).borderRadius(13).height(46).layoutWeight(1)
          .enabled(!this.busy && this.description.trim().length > 0)
          .onClick(() => this.preparePreview())
      }.width('100%')

      if (this.problem.length > 0) {
        Text(this.problem).fontSize(14).fontColor('#973A2B')
      }
    }.width('100%').alignItems(HorizontalAlign.Start)
      .padding(16).borderRadius(22).backgroundColor(Color.White)
      .border({ width: 1, color: BORDER_COLOR })
  }

  @Builder
  private cardPreview() {
    Column({ space: 13 }) {
      Text('卡片预览').fontSize(18).fontWeight(FontWeight.Bold).fontColor(INK)
      Row({ space: 4 }) {
        ForEach(this.sizes, (size: CardSize) => {
          Button(size)
            .fontSize(14).fontWeight(FontWeight.Medium).height(36).layoutWeight(1)
            .fontColor(this.previewSize === size ? ACCENT : SECONDARY)
            .backgroundColor(this.previewSize === size ? Color.White : Color.Transparent)
            .borderRadius(10).enabled(!this.busy).onClick(() => {
              this.previewSize = size;
              this.readDesktopViewport();
              this.result = '';
            })
        }, (size: CardSize) => size)
      }.width('100%').padding(4).borderRadius(14).backgroundColor(ACCENT_SURFACE)

      Text(this.desktopViewport.width > 0
        ? '按桌面尺寸预览 · ' + this.previewSize
        : '标准预览 · ' + this.previewSize + '。添加同规格桌面卡片后可预览其实际尺寸。')
        .fontSize(12).fontColor(SECONDARY).width('100%')

      Column() {
        Column() {
          if (this.card !== null) {
            ReadingPreview({
              card: this.card, previewSize: this.previewSize, fillHost: true,
              initialHostWidth: this.desktopViewport.width, initialHostHeight: this.desktopViewport.height,
              desktopPreview: this.desktopViewport.width > 0
            })
          }
        }.width('100%').constraintSize({ maxWidth: this.previewWidth() })
          .aspectRatio(this.previewAspectRatio())
          .id(CARD_SNAPSHOT_ID).renderGroup(true)
      }.width('100%')
        .padding({ top: 16, bottom: 16, left: 8, right: 8 })
        .borderRadius(16)
        .linearGradient({ angle: 125, colors: [['#EEE5FF', 0], ['#F5EBFF', 0.55], ['#FFE4DF', 1]] })

      Row({ space: 8 }) {
        Button('应用到桌面')
          .fontSize(14).fontWeight(FontWeight.Medium).height(44).fontColor(ACCENT)
          .backgroundColor(ACCENT_SURFACE).borderRadius(12).layoutWeight(1).enabled(!this.busy)
          .onClick(() => { this.applyToDesktop(); })
        Button('保存 PNG')
          .fontSize(14).fontWeight(FontWeight.Medium).height(44).fontColor(INK)
          .backgroundColor(Color.Transparent).borderRadius(12).layoutWeight(1)
          .border({ width: 1, color: BORDER_COLOR }).enabled(!this.busy)
          .onClick(() => { this.exportPng(); })
      }.width('100%')

      if (this.result.length > 0) {
        Text(this.result).fontSize(14).fontColor(SECONDARY)
      }
    }.width('100%').alignItems(HorizontalAlign.Start).padding(16)
      .borderRadius(22).backgroundColor(Color.White).border({ width: 1, color: BORDER_COLOR })
  }

  build() {
    Scroll() {
      Column({ space: 15 }) {
        Button('我的空间').fontColor(ACCENT).backgroundColor(ACCENT_SURFACE)
          .onClick(() => { router.pushUrl({ url: 'pages/MySpace' }); })
        this.pageHeading()
        Button('创作折线卡 · 4×4').width('100%').height(46).fontColor(ACCENT)
          .backgroundColor(ACCENT_SURFACE).onClick(() => { router.pushUrl({ url: 'pages/TrendCreator' }); })
        this.requestEditor()
        if (this.card !== null) {
          this.cardPreview()
        }
      }.width('100%').constraintSize({ maxWidth: 540 })
        .padding({ left: 16, right: 16, top: 16, bottom: 24 })
        .alignItems(HorizontalAlign.Start)
    }.width('100%').height('100%').align(Alignment.Top)
      .backgroundColor(PAGE_COLOR).scrollBar(BarState.Auto)
  }
}
