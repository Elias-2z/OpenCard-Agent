import router from '@ohos.router';
import { WorkPreview } from '../components/WorkPreview';
import { StudioBanner, StudioEmpty, StudioNav, StudioNotice } from '../components/StudioChrome';
import { StudioTheme } from '../model/StudioTheme';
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
    Column() {
      StudioNav({ title: '作品库', showRefresh: true, busy: this.busy,
        onBack: () => { router.back(); }, onRefresh: () => { this.refresh(); } })
      List({ space: 16 }) {
        ListItem() { StudioBanner({ title: '我的作品', subtitle: '每一次灵感，都值得好好收藏。' }) }
        ListItem() {
          Column({ space: 18 }) {
            Row({ space: 8 }) {
              Image($r('app.media.studio_search')).width(20).height(20).accessibilityLevel('no')
              TextInput({ text: this.query, placeholder: '搜索标题或原始需求' }).maxLength(100)
                .layoutWeight(1).height(48).padding({ left: 0, right: 8 }).fontSize(15)
                .fontColor(StudioTheme.ink).placeholderColor(StudioTheme.secondary).backgroundColor(Color.Transparent)
                .accessibilityText('搜索作品标题或原始需求').onChange((value: string) => { this.search(value); })
            }.width('100%').padding({ left: 14, right: 4 }).borderRadius(15)
              .backgroundColor(Color.White).border({ width: 1, color: StudioTheme.border })
            Row() {
              Text(this.query.trim().length > 0 ? '搜索结果' : '全部作品').fontSize(18)
                .fontWeight(FontWeight.Bold).fontColor(StudioTheme.ink).layoutWeight(1)
              Text('已加载 ' + this.items.length.toString() + ' 件').fontSize(13).fontColor(StudioTheme.secondary)
            }.width('100%')
          }.width('100%')
        }
        if (this.sync.length > 0) { ListItem() { StudioNotice({ message: this.sync }) } }
        if (this.newWorks) {
          ListItem() {
            Button('有新作品，点击刷新').width('100%').height(StudioTheme.actionHeight)
              .fontSize(14).fontColor(StudioTheme.accent).backgroundColor(StudioTheme.accentSoft).borderRadius(14)
              .enabled(!this.busy).onClick(() => { this.refresh(); })
          }
        }
        if (this.problem.length > 0) { ListItem() { StudioNotice({ message: this.problem, kind: 'error' }) } }
        if (this.busy && this.items.length === 0) {
          ListItem() { StudioEmpty({ title: '正在读取作品', message: '正在同步你的卡片与创作记录。', loading: true }) }
        }
        if (!this.busy && this.items.length === 0 && this.problem.length === 0) {
          ListItem() {
            StudioEmpty({ title: this.query.trim().length > 0 ? '没有找到相关作品' : '第一份灵感，等你收藏',
              message: this.query.trim().length > 0 ? '换个标题或需求关键词试试。' : '生成并构建成功后，卡片与源码会自动保存在这里。' })
          }
        }
        ForEach(this.items, (item: WorkSummary) => {
          ListItem() {
            Column({ space: 12 }) {
              Row({ space: 8 }) {
                Text('已保存').fontSize(12).fontWeight(FontWeight.Medium).fontColor(StudioTheme.accent)
                  .padding({ left: 8, right: 8, top: 4, bottom: 4 }).borderRadius(7).backgroundColor(StudioTheme.accentSoft)
                Text(workTime(item.createdAt)).fontSize(12).fontColor(StudioTheme.secondary).layoutWeight(1)
                  .textAlign(TextAlign.End).maxLines(1).textOverflow({ overflow: TextOverflow.Ellipsis })
              }.width('100%')
              Text(item.title).fontSize(20).fontWeight(FontWeight.Bold).fontColor(StudioTheme.ink)
                .maxLines(2).textOverflow({ overflow: TextOverflow.Ellipsis }).width('100%')
              if (item.descriptionSummary.length > 0) {
                Text(item.descriptionSummary).maxLines(2).textOverflow({ overflow: TextOverflow.Ellipsis })
                  .fontSize(14).lineHeight(21).fontColor(StudioTheme.secondary).width('100%')
              }
              WorkPreview({ workId: item.workId, cardSize: item.sizes[0], compact: true, previewEnabled: this.active })
              Row({ space: 10 }) {
                Flex({ wrap: FlexWrap.Wrap, alignItems: ItemAlign.Center }) {
                  ForEach(item.sizes, (size: string) => {
                    Text(size.replace('x', '×')).fontSize(12).fontColor(StudioTheme.secondary)
                      .padding({ left: 6, right: 6, top: 5, bottom: 5 }).margin({ right: 4, bottom: 4 })
                      .borderRadius(7).backgroundColor(StudioTheme.input)
                  }, (size: string) => size)
                }.layoutWeight(1)
                Button('查看作品').height(44).padding({ left: 16, right: 16 }).borderRadius(12)
                  .fontSize(14).fontWeight(FontWeight.Medium).fontColor(Color.White).backgroundColor(StudioTheme.accent)
                  .accessibilityText('查看作品：' + item.title).onClick(() => { this.open(item); })
              }.width('100%').alignItems(VerticalAlign.Center)
            }.width('100%').alignItems(HorizontalAlign.Start).padding(16).borderRadius(22)
              .backgroundColor(Color.White).border({ width: 1, color: StudioTheme.border })
          }
        }, (item: WorkSummary) => item.workId)
        if (this.more) {
          ListItem() {
            Button(this.busy ? '正在加载…' : '加载更多作品').width('100%').height(StudioTheme.actionHeight)
              .fontSize(14).fontColor(StudioTheme.accent).backgroundColor(StudioTheme.accentSoft).borderRadius(14)
              .enabled(!this.busy).onClick(() => { this.fetch(true); })
          }
        }
      }.layoutWeight(1).width('100%').constraintSize({ maxWidth: StudioTheme.contentWidth })
        .padding({ left: 16, right: 16, top: 8, bottom: 24 }).scrollBar(BarState.Auto)
    }.width('100%').height('100%').justifyContent(FlexAlign.Start).backgroundColor(StudioTheme.page)
  }
}
