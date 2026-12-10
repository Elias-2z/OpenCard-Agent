import router from '@ohos.router';
import { WorkPreview } from '../components/WorkPreview';
import { onSessionInvalidated, session, sessionEpoch } from '../services/AuthSession';
import { worksPage, workTime, WorkSummary } from '../services/WorksClient';

@Entry
@Component
struct WorksList {
  @State private query: string = '';
  @State private items: WorkSummary[] = [];
  @State private busy: boolean = false;
  @State private problem: string = '';
  @State private sync: string = '';
  @State private more: boolean = false;
  @State private newWorks: boolean = false;
  private cursor: string | null = null;
  private sequence: number = 0;
  private pageEpoch: number = -1;
  @State private active: boolean = false;
  private debounce: number = -1;
  private unsubscribe: (() => void) | null = null;

  aboutToAppear(): void { this.unsubscribe = onSessionInvalidated(() => this.clear()); }
  onPageShow(): void {
    this.active = true;
    if (session() === null) { this.clear(); router.replaceUrl({ url: 'pages/Login' }); return; }
    if (this.pageEpoch !== sessionEpoch()) { this.clear(); this.active = true; }
    this.pageEpoch = sessionEpoch(); this.refresh();
  }
  onPageHide(): void { this.active = false; this.sequence++; this.cancelDebounce(); }
  aboutToBeDeleted(): void { this.onPageHide(); this.clear(); if (this.unsubscribe !== null) { this.unsubscribe(); } }
  private cancelDebounce(): void { if (this.debounce >= 0) { clearTimeout(this.debounce); this.debounce = -1; } }
  private clear(): void {
    this.sequence++; this.cancelDebounce(); this.items = []; this.query = ''; this.cursor = null;
    this.more = false; this.busy = false; this.problem = ''; this.sync = ''; this.newWorks = false; this.pageEpoch = -1;
  }
  private search(value: string): void {
    this.query = value; this.sequence++; this.cancelDebounce();
    this.items = []; this.cursor = null; this.more = false; this.busy = false;
    this.debounce = setTimeout(() => { this.debounce = -1; this.refresh(); }, 300);
  }
  private refresh(): void { this.cursor = null; this.more = false; this.items = []; this.fetch(false); }
  private async fetch(append: boolean): Promise<void> {
    if (!this.active || session() === null || this.pageEpoch !== sessionEpoch() || (append && this.busy)) { return; }
    const seq = ++this.sequence; const epoch = this.pageEpoch; const q = this.query;
    this.busy = true; this.problem = '';
    try {
      const page = await worksPage(q, append ? this.cursor : null);
      if (!this.active || seq !== this.sequence || epoch !== sessionEpoch()) { return; }
      this.items = append ? this.items.concat(page.items) : page.items;
      this.cursor = page.nextCursor; this.more = page.nextCursor !== null; this.newWorks = page.hasNewWorks;
      this.sync = page.syncStatus.state === 'READY' ? '' : page.syncStatus.state === 'ERROR' ?
        '部分已完成任务暂未入库，稍后刷新会重试。' : '作品同步中，请稍后刷新。';
    } catch (error) {
      if (this.active && seq === this.sequence && epoch === sessionEpoch()) {
        this.problem = error instanceof Error ? error.message : '无法读取作品，请重试。';
      }
      if (this.active && session() === null) { router.replaceUrl({ url: 'pages/Login' }); }
    } finally { if (seq === this.sequence) { this.busy = false; } }
  }
  private open(item: WorkSummary): void {
    if (this.pageEpoch === sessionEpoch() && session() !== null) {
      router.pushUrl({ url: 'pages/WorkDetail', params: { workId: item.workId } });
    }
  }
  build() {
    Column({ space: 12 }) {
      Row() {
        Button('返回').onClick(() => { router.back(); })
        Text('我的作品').fontSize(28).fontWeight(FontWeight.Bold).layoutWeight(1)
        Button('刷新').enabled(!this.busy).onClick(() => { this.refresh(); })
      }.width('100%')
      TextInput({ text: this.query, placeholder: '搜索标题或原始需求' }).maxLength(100)
        .onChange((value: string) => { this.search(value); })
      if (this.sync.length > 0) { Text(this.sync).fontColor('#625976').fontSize(14) }
      if (this.newWorks) { Text('有新作品，刷新后查看。').fontColor('#5127D9') }
      if (this.problem.length > 0) { Text(this.problem).fontColor('#973A2B') }
      if (this.busy) { Text('正在读取作品…').fontColor('#625976') }
      if (!this.busy && this.items.length === 0 && this.problem.length === 0) {
        Text(this.query.trim().length > 0 ? '没有匹配的作品。' : '暂无作品，生成并构建成功后会自动保存。').fontColor('#625976')
      }
      List({ space: 14 }) {
        ForEach(this.items, (item: WorkSummary) => {
          ListItem() {
            Column({ space: 8 }) {
              Text(item.title).fontSize(20).fontWeight(FontWeight.Medium).fontColor('#241B3E')
              Text(item.descriptionSummary).maxLines(3).fontSize(14).fontColor('#625976')
              Text(workTime(item.createdAt) + ' · ' + item.sizes.join(' / ')).fontSize(12).fontColor('#625976')
              WorkPreview({ workId: item.workId, size: item.sizes[0], compact: true, enabled: this.active })
              Button('查看作品').onClick(() => { this.open(item); })
            }.width('100%').padding(16).borderRadius(16).backgroundColor(Color.White)
          }
        }, (item: WorkSummary) => item.workId)
        if (this.more) {
          ListItem() { Button('加载更多').enabled(!this.busy).onClick(() => { this.fetch(true); }) }
        }
      }.layoutWeight(1).width('100%')
    }.padding(20).width('100%').height('100%').backgroundColor('#F5F3FC')
  }
}
