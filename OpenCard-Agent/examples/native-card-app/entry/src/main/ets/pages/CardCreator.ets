import router from '@ohos.router';
import { StudioNav } from '../components/StudioChrome';
import { StudioTheme } from '../model/StudioTheme';
import { session, sessionEpoch, onSessionInvalidated } from '../services/AuthSession';
import { CardTask, cardDraft, submitCard, runCard, cancelCard, cardTask, cardWork } from '../services/CardGeneration';

@Entry
@Component
struct CardCreator {
  @State private description: string = '';
  @State private requestId: string = '';
  @State private state: string = '';
  @State private message: string = '';
  @State private busy: boolean = false;
  @State private checking: boolean = false;
  private active: boolean = false;
  private epoch: number = -1;
  private sequence: number = 0;
  private unsubscribe: (() => void) | null = null;

  aboutToAppear(): void {
    this.unsubscribe = onSessionInvalidated(() => {
      this.sequence++; this.description = ''; this.requestId = '';
      this.state = ''; this.message = ''; this.busy = false; this.checking = false;
    });
  }
  onPageShow(): void {
    this.active = true; this.epoch = sessionEpoch();
    if (session() === null) { router.replaceUrl({ url: 'pages/Login' }); return; }
    const draft = cardDraft();
    if (draft !== null && (this.description.length === 0 ||
      (this.description === draft.description && this.requestId.length === 0))) {
      this.description = draft.description; this.requestId = draft.requestId;
    }
    if (this.requestId.length > 0) { this.refresh(false, false); }
  }
  onPageHide(): void { this.active = false; this.sequence++; this.busy = false; this.checking = false; }
  aboutToBeDeleted(): void { this.onPageHide(); if (this.unsubscribe !== null) { this.unsubscribe(); } }
  private valid(seq: number): boolean {
    return this.active && seq === this.sequence && this.epoch === sessionEpoch() && session() !== null;
  }
  private async generate(): Promise<void> {
    if (this.busy || this.checking || !this.active || session() === null || this.description.trim().length === 0) { return; }
    const seq = ++this.sequence; this.busy = true; this.message = '正在创建任务';
    try {
      const task = await submitCard(this.description);
      if (!this.valid(seq)) { return; }
      this.requestId = task.requestId; this.state = task.state;
      this.message = '正在生成并构建三个规格';
      const result = await runCard(task.requestId);
      if (this.valid(seq)) { await this.showResult(result, seq); }
    } catch (error) {
      if (this.valid(seq)) { this.message = (error instanceof Error ? error.message : '请求未完成') + '，可查询原任务状态。'; }
    } finally { if (this.valid(seq)) { this.busy = false; } }
  }
  private async showResult(task: CardTask, seq: number): Promise<void> {
    this.state = task.state; this.message = '任务状态：' + task.state;
    if (task.state === 'COMPLETED') {
      const workId = await cardWork(task.requestId);
      if (this.valid(seq)) { router.pushUrl({ url: 'pages/WorkDetail', params: { workId } }); }
    }
  }
  private async refresh(cancel: boolean, openResult: boolean = true): Promise<void> {
    if (this.checking || this.requestId.length === 0 || !this.active || session() === null) { return; }
    const seq = this.sequence; this.checking = true;
    try {
      const task = cancel ? await cancelCard(this.requestId) : await cardTask(this.requestId);
      if (this.valid(seq)) {
        if (openResult) { await this.showResult(task, seq); }
        else { this.state = task.state; this.message = task.state === 'COMPLETED' ? '生成已完成，点击查询生成结果查看作品。' : '任务状态：' + task.state; }
      }
    } catch (error) {
      if (this.valid(seq)) { this.message = error instanceof Error ? error.message : '状态读取失败'; }
    } finally { if (this.valid(seq)) { this.checking = false; } }
  }
  build() {
    Column() {
      StudioNav({ title: '创作服务卡片', onBack: () => { router.back(); } })
      Scroll() {
        Column({ space: 18 }) {
          Text('你想在桌面上看到什么？').fontSize(25).fontWeight(FontWeight.Bold).fontColor(StudioTheme.ink)
          TextArea({ text: this.description, placeholder: '例如：待取包裹，东门柜 00-1234、南门驿站 02-0304。小卡突出东门柜，横卡和大卡显示全部条目。' })
            .height(180).maxLength(160).enabled(!this.busy).backgroundColor(Color.White)
            .borderRadius(16).padding(16).fontSize(16)
            .onChange((value: string) => { this.description = value; this.requestId = ''; this.state = ''; })
          Text('进度、关键数值、条目、清单、对照、趋势、日程及文字卡片')
            .fontSize(14).fontColor(StudioTheme.secondary)
          Button(this.busy ? '正在生成并构建…' : '生成三规格卡片')
            .width('100%').height(48).backgroundColor(StudioTheme.accent)
            .enabled(!this.busy && !this.checking && this.description.trim().length > 0)
            .onClick(() => { this.generate(); })
          if (this.message.length > 0) {
            Text(this.message).fontSize(14).fontColor(StudioTheme.secondary).width('100%')
          }
          if (this.requestId.length > 0) {
            Row({ space: 12 }) {
              Button('查询生成结果').layoutWeight(1).enabled(!this.checking)
                .onClick(() => { this.refresh(false); })
              Button('取消任务').layoutWeight(1).enabled(!this.checking && this.state !== 'COMPLETED')
                .onClick(() => { this.refresh(true); })
            }
          }
          Row({ space: 12 }) {
            Button('阅读卡与桌面').layoutWeight(1).enabled(!this.busy && !this.checking)
              .onClick(() => { router.pushUrl({ url: 'pages/Index' }); })
            Button('趋势卡与桌面').layoutWeight(1).enabled(!this.busy && !this.checking)
              .onClick(() => { router.pushUrl({ url: 'pages/TrendCreator' }); })
          }
          Text('完成后进入作品详情，可切换规格、下载源码、继续编辑和提交反馈。')
            .fontSize(14).fontColor(StudioTheme.secondary)
        }.padding(20).width('100%').alignItems(HorizontalAlign.Start)
      }.layoutWeight(1)
    }.width('100%').height('100%').backgroundColor(StudioTheme.page)
  }
}
