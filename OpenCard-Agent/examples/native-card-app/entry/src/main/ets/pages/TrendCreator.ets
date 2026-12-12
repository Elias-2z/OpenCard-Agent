import common from '@ohos.app.ability.common';
import router from '@ohos.router';
import { TrendPreview } from '../components/TrendPreview';
import { TrendCard, TREND_EXAMPLE, SAMPLE_TREND } from '../model/TrendCard';
import { generateTrend } from '../services/TrendGeneration';
import { applyTrend } from '../services/TrendWidget';
import { loadReadingViewport } from '../services/ReadingWidget';
import { cleanupReady, onSessionInvalidated, session, sessionEpoch } from '../services/AuthSession';

@Entry
@Component
struct TrendCreator {
  @State private description: string = '';
  @State private card: TrendCard | null = null;
  @State private busy: boolean = false;
  @State private message: string = '';
  private release: (() => void) | null = null;
  aboutToAppear(): void {
    this.release = onSessionInvalidated(() => {
      this.card = null; this.description = ''; this.message = ''; this.busy = false;
    });
    this.checkSession();
  }
  onPageShow(): void { this.checkSession(); }
  aboutToBeDeleted(): void { if (this.release !== null) { this.release(); } }
  private checkSession(): boolean {
    if (session() === null) { router.replaceUrl({ url: 'pages/Login' }); return false; }
    if (!cleanupReady()) { router.replaceUrl({ url: 'pages/MySpace' }); return false; }
    return true;
  }
  private previewWidth(): number {
    const context = this.getUIContext().getHostContext() as common.UIAbilityContext;
    const viewport = loadReadingViewport(context, 4);
    return viewport.width > 0 ? this.getUIContext().px2vp(viewport.width) : 320;
  }
  private async generate(): Promise<void> {
    if (!this.checkSession() || this.busy || !this.description.trim()) { return; }
    const epoch = sessionEpoch();
    this.busy = true; this.card = null; this.message = '正在生成并编译卡片，请稍候…';
    try {
      const card = await generateTrend(this.description);
      if (epoch !== sessionEpoch()) { return; }
      this.card = card;
      this.message = '生成完成。下方为 App 数据预览，桌面使用同一数据渲染。';
    } catch (error) {
      if (epoch === sessionEpoch()) { this.message = error instanceof Error ? error.message : '生成失败，请检查服务。'; }
    } finally { if (epoch === sessionEpoch()) { this.busy = false; } }
  }
  private async apply(): Promise<void> {
    if (!this.checkSession() || this.busy || this.card === null) { return; }
    const epoch = sessionEpoch();
    this.busy = true;
    try {
      const context = this.getUIContext().getHostContext() as common.UIAbilityContext;
      const count = await applyTrend(context, this.card, () => session() !== null && epoch === sessionEpoch());
      if (epoch !== sessionEpoch()) { return; }
      this.message = count > 0 ? '已更新 ' + count + ' 张桌面折线卡。' :
        '已保存。返回桌面，长按 OpenCard Studio → 服务卡片 → 选择趋势折线 → 添加到桌面。';
    } catch (error) {
      if (epoch === sessionEpoch()) { this.message = error instanceof Error ? error.message : '桌面更新失败。'; }
    } finally { if (epoch === sessionEpoch()) { this.busy = false; } }
  }
  build() {
    Scroll() {
      Column({ space: 14 }) {
        Row() {
          Button('返回创作').fontColor('#5127D9').backgroundColor('#EFE9FF').onClick(() => { router.back(); })
          Blank()
          Text('4×4').fontSize(16).fontColor('#625976')
        }.width('100%')
        Text('创作折线卡').fontSize(32).fontWeight(FontWeight.Bold).fontColor('#241B3E')
        Text('描述标题、时间和数值。支持 3–7 个等间隔时间点、单条数列，缺测处断线。').fontSize(14).fontColor('#625976')
        TextArea({ text: this.description, placeholder: '例如：生成睡眠时长折线图，周一6.5小时…' })
          .fontSize(16).height(115).maxLength(160).enabled(!this.busy).backgroundColor(Color.White)
          .onChange((value: string) => { this.description = value; this.card = null; this.message = ''; })
        Row({ space: 8 }) {
          Button('填入示例需求').layoutWeight(1).fontColor('#5127D9').backgroundColor('#EFE9FF').enabled(!this.busy)
            .onClick(() => { this.description = TREND_EXAMPLE; this.card = null; this.message = ''; })
          Button(this.busy ? '处理中…' : '联网生成').layoutWeight(1).backgroundColor('#5127D9')
            .enabled(!this.busy && this.description.trim().length > 0).onClick(() => { this.generate(); })
        }.width('100%')
        Button('查看本地示例').fontColor('#625976').backgroundColor(Color.Transparent).enabled(!this.busy)
          .onClick(() => { this.card = SAMPLE_TREND; this.message = '本地示例预览，未调用生成服务。'; })
        if (this.message.length > 0) { Text(this.message).fontSize(14).fontColor('#625976') }
        if (this.card !== null) {
          Text('4×4 数据预览').fontSize(18).fontWeight(FontWeight.Bold).fontColor('#241B3E')
          Column() { TrendPreview({ card: this.card, desktopPreview: true }) }.width(this.previewWidth()).aspectRatio(1)
          Button('应用到桌面').width('100%').height(46).backgroundColor('#5127D9').enabled(!this.busy)
            .onClick(() => { this.apply(); })
        }
      }.width('100%').constraintSize({ maxWidth: 540 }).padding(20).alignItems(HorizontalAlign.Start)
    }.width('100%').height('100%').backgroundColor('#F5F3FC').align(Alignment.Top)
  }
}
