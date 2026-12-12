import router from '@ohos.router';
import util from '@ohos.util';
import { StudioNav, StudioNotice } from '../components/StudioChrome';
import { WorkPreview } from '../components/WorkPreview';
import { StudioTheme as T } from '../model/StudioTheme';
import { session, sessionEpoch, onSessionInvalidated } from '../services/AuthSession';
import { workDetail, workTime, WorkDetail } from '../services/WorksClient';
import { Revision, Comparison, ReportItem, versions, compare, modify, runVersion,
  sendFeedback, feedbackList } from '../services/VersionsClient';

interface Params { workId: string; cardSize: string; tab: number; }
const titles: string[] = ['继续编辑', '历史版本', '问题反馈'];
const codes: string[] = ['text_truncated', 'wrong_component', 'layout_density', 'missing_required', 'other'];
const labels: string[] = ['文字截断', '组件选错', '布局异常', '内容缺失', '其他'];
function issue(code: string): string { return labels[codes.indexOf(code)] ?? '其他'; }
function tag(r: Revision): string { return 'V' + r.version + ' · ' + r.requestId.slice(-6); }

@Entry
@Component
struct WorkActions {
  @State private tab: number = 0;
  @State private data: WorkDetail | null = null;
  @State private cardSize: string = '2x2';
  @State private draft: string = '';
  @State private category: number = 0;
  @State private records: ReportItem[] = [];
  @State private count: number = 0;
  @State private historyItems: Revision[] = [];
  @State private current: string = '';
  @State private nextPage: number | null = null;
  @State private target: Revision | null = null;
  @State private diff: Comparison | null = null;
  @State private problem: string = '';
  @State private notice: string = '';
  @State private busy: boolean = false;
  @State private visiblePage: boolean = false;
  private workId: string = '';
  private epoch: number = -1;
  private seq: number = 0;
  private submissionKey: string = '';
  private submitted: string = '';
  private unsubscribe: (() => void) | null = null;
  private scrollControl: Scroller = new Scroller();

  aboutToAppear(): void {
    const params = router.getParams() as Params;
    this.workId = params.workId; this.cardSize = params.cardSize; this.tab = params.tab;
    this.epoch = sessionEpoch();
    this.unsubscribe = onSessionInvalidated(() => {
      this.seq++; this.data = null; this.historyItems = []; this.records = [];
      this.draft = ''; this.submitted = ''; this.target = null; this.diff = null;
      if (this.visiblePage) { router.replaceUrl({ url: 'pages/Login' }); }
    });
  }
  onPageShow(): void {
    this.visiblePage = true;
    if (session() === null || this.epoch !== sessionEpoch()) {
      router.replaceUrl({ url: 'pages/Login' }); return;
    }
    this.perform('load');
  }
  onPageHide(): void { this.visiblePage = false; this.seq++; this.busy = false; }
  aboutToBeDeleted(): void { this.onPageHide(); if (this.unsubscribe) { this.unsubscribe(); } }
  private valid(n: number): boolean {
    return this.visiblePage && n === this.seq && this.epoch === sessionEpoch() && session() !== null;
  }
  private open(id: string): void {
    router.pushUrl({ url: 'pages/WorkDetail', params: { workId: id } });
  }
  private back(): void {
    if (this.diff !== null) { this.diff = null; this.target = null; return; }
    router.back();
  }
  onBackPress(): boolean {
    if (this.diff === null) { return false; }
    this.back(); return true;
  }
  private async perform(action: string, row?: Revision): Promise<void> {
    if (this.busy || !this.valid(this.seq)) { return; }
    const n = ++this.seq;
    this.busy = true; this.problem = ''; this.notice = '';
    try {
      if (this.data === null) {
        const info = await workDetail(this.workId);
        if (!this.valid(n)) { return; }
        this.data = info;
        if (this.tab === 0) { this.draft = info.description ?? ''; }
      }
      if (action === 'compare' && row && row.workId) {
        const result = await compare(this.workId, row.workId);
        if (!this.valid(n)) { return; }
        this.diff = result; this.target = row;
        this.scrollControl.scrollEdge(Edge.Top);
        return;
      }
      if (action === 'send') {
        await sendFeedback(this.workId, { size: this.cardSize, description: this.draft.trim(), category: codes[this.category] });
        if (!this.valid(n)) { return; }
        this.draft = ''; this.scrollControl.scrollEdge(Edge.Top);
        this.notice = '反馈已保存，已关联此版本的 ' + this.cardSize.replace('x', '×') + ' 布局。';
      }
      if (action === 'generate' || action === 'resume') {
        let requestId: string;
        if (row) {
          requestId = row.requestId;
        } else {
          if (this.submitted !== this.draft || !this.submissionKey) {
            this.submissionKey = util.generateRandomUUID(); this.submitted = this.draft;
          }
          requestId = await modify(this.workId, this.draft, this.submissionKey);
          if (!this.valid(n)) { return; }
        }
        const state = await runVersion(requestId);
        if (!this.valid(n)) { return; }
        this.tab = 1;
        this.notice = state === 'COMPLETED' ? '新版本已生成，原版仍保留。' : '当前任务状态为 ' + state + '，原版仍保留。';
        this.scrollControl.scrollEdge(Edge.Top);
      }
      if (this.tab === 1) {
        const page = await versions(this.workId, action === 'more' ? this.nextPage : null);
        if (!this.valid(n)) { return; }
        this.current = page.current; this.nextPage = page.next;
        this.historyItems = action === 'more' ? this.historyItems.concat(page.items) : page.items;
      } else if (this.tab === 2) {
        const page = await feedbackList(this.workId);
        if (!this.valid(n)) { return; }
        this.records = page.items; this.count = page.total;
      }
    } catch (error) {
      if (this.valid(n)) {
        this.problem = error instanceof Error ? error.message : '操作未完成，请刷新后重试。';
      }
    } finally {
      if (this.valid(n)) { this.busy = false; }
    }
  }

  @Builder
  sizes() {
    Row({ space: 4 }) {
      ForEach(this.data?.sizes ?? [], (s: string) => {
        Button(s.replace('x', '×')).layoutWeight(1).height(44).fontSize(14).borderRadius(10)
          .fontColor(this.cardSize === s ? T.accent : T.secondary)
          .backgroundColor(this.cardSize === s ? Color.White : Color.Transparent)
          .accessibilitySelected(this.cardSize === s).enabled(!this.busy)
          .onClick(() => { this.cardSize = s; this.notice = ''; })
      })
    }.width('100%').padding(4).backgroundColor(T.accentSoft).borderRadius(14)
  }

  @Builder
  form() {
    Column({ space: 14 }) {
      Text(this.data?.title ?? '').fontSize(21).fontWeight(FontWeight.Bold).fontColor(T.ink)
      if (this.tab === 2) {
        this.sizes()
        WorkPreview({ workId: this.workId, cardSize: this.cardSize, compact: true, previewEnabled: this.visiblePage })
        Text('问题类型').fontSize(16).fontWeight(FontWeight.Medium).fontColor(T.ink)
        Flex({ wrap: FlexWrap.Wrap }) {
          ForEach(labels, (label: string, i: number) => {
            Button(label).fontSize(13).height(40).borderRadius(12).margin({ right: 6, bottom: 6 })
              .fontColor(i === this.category ? Color.White : T.secondary)
              .backgroundColor(i === this.category ? T.accent : T.input)
              .accessibilitySelected(i === this.category).enabled(!this.busy)
              .onClick(() => { this.category = i; })
          })
        }.width('100%')
      } else {
        Text('修改下方需求，生成新版本。原作品和历史版本会保留。').fontSize(14).lineHeight(22).fontColor(T.secondary)
        Text('卡片需求').fontSize(16).fontWeight(FontWeight.Medium).fontColor(T.ink)
      }
      TextArea({ text: this.draft, placeholder: this.tab === 0 ? '输入完整的新需求' : '描述问题，例如书名最后两个字被截断' })
        .height(this.tab === 0 ? 144 : 92).width('100%').fontSize(15).fontColor(T.ink)
        .backgroundColor(T.input).borderRadius(14).padding(12).enabled(!this.busy)
        .maxLength(this.tab === 0 ? 160 : 2000).onChange((value: string) => { this.draft = value; if (value.length > 0) { this.notice = ''; } })
      Text(this.tab === 0 ? this.draft.length + ' / 160 字' : '提交时自动关联当前作品、生成请求和所选尺寸的布局。')
        .fontSize(12).fontColor(T.secondary)
      Button(this.busy ? '处理中…' : this.tab === 0 ? '生成新版本' : '提交反馈')
        .height(48).width('100%').borderRadius(14).backgroundColor(T.accent).fontSize(16)
        .enabled(!this.busy && this.draft.trim().length > 0 &&
          (this.tab !== 0 || (this.draft.length <= 160 && this.draft.trim() !== this.data?.description?.trim())))
        .onClick(() => { this.perform(this.tab === 0 ? 'generate' : 'send'); })
    }.width('100%').padding(16).alignItems(HorizontalAlign.Start).backgroundColor(Color.White).borderRadius(22)
    if (this.tab === 2 && this.count > 0) {
      Text('最近反馈 · 共 ' + this.count + ' 条').fontSize(16).fontWeight(FontWeight.Bold).fontColor(T.ink)
      ForEach(this.records, (r: ReportItem) => {
        Column({ space: 8 }) {
          Text(issue(r.category) + '  ·  ' + r.size.replace('x', '×')).fontSize(14).fontColor(T.accent)
          Text(r.description).fontSize(15).lineHeight(22).fontColor(T.ink)
        }.width('100%').alignItems(HorizontalAlign.Start).padding(16).backgroundColor(Color.White).borderRadius(16)
      })
    }
  }

  @Builder
  historyView() {
    Text('选择一个版本，与当前作品对比。').fontSize(14).fontColor(T.secondary)
    ForEach(this.historyItems, (r: Revision) => {
      Column({ space: 10 }) {
        Row() {
          Text(tag(r)).fontSize(17).fontWeight(FontWeight.Bold).fontColor(T.ink).layoutWeight(1)
          Text(r.requestId === this.current ? '当前版本' : r.workId ? '已保存' : r.state)
            .fontColor(T.accent).fontSize(12).padding(6).borderRadius(8).backgroundColor(T.accentSoft)
        }.width('100%')
        Text(workTime(r.updatedAt) + (r.parent ? '  ·  基于 ' + r.parent.slice(-6) : '  ·  初始版本'))
          .fontSize(12).fontColor(T.secondary)
        Text(r.description || '历史需求不可用').fontSize(15).lineHeight(22).fontColor(T.ink)
        if (r.workId && r.requestId !== this.current) {
          Row({ space: 10 }) {
            Button('打开此版').layoutWeight(1).borderRadius(12).height(44).fontSize(14)
              .fontColor(T.accent).backgroundColor(T.accentSoft).enabled(!this.busy)
              .onClick(() => { if (r.workId) { this.open(r.workId); } })
            Button('对比版本').layoutWeight(1).borderRadius(12).height(44).fontSize(14)
              .backgroundColor(T.accent).enabled(!this.busy).onClick(() => { this.perform('compare', r); })
          }.width('100%')
        } else if (r.state === 'RECEIVED') {
          Button('继续生成').backgroundColor(T.accent).enabled(!this.busy)
            .onClick(() => { this.perform('resume', r); })
        }
      }.width('100%').alignItems(HorizontalAlign.Start).padding(16).backgroundColor(Color.White)
        .borderRadius(18).border({ width: 1, color: r.requestId === this.current ? T.accent : T.border })
    }, (r: Revision) => r.requestId + r.state + r.workId)
    if (this.nextPage !== null) {
      Button('更多版本').enabled(!this.busy).backgroundColor(T.accentSoft).fontColor(T.accent)
        .onClick(() => { this.perform('more'); })
    }
  }

  @Builder
  snapshotCard(id: string, name: string, text: string) {
    Column({ space: 10 }) {
      Text(name).fontSize(16).fontWeight(FontWeight.Bold).fontColor(T.accent)
      Text(text).fontSize(14).lineHeight(21).fontColor(T.ink)
      WorkPreview({ workId: id, cardSize: this.cardSize, previewEnabled: this.visiblePage })
    }.width('100%').alignItems(HorizontalAlign.Start).padding(14).backgroundColor(Color.White).borderRadius(18)
  }

  build() {
    Column() {
      StudioNav({ title: this.diff ? '版本对比' : titles[this.tab], onBack: () => this.back(),
        showRefresh: this.diff === null, busy: this.busy, onRefresh: () => { this.perform('load'); } })
      Scroll(this.scrollControl) {
        Column({ space: 14 }) {
          if (this.problem) { StudioNotice({ message: this.problem, kind: 'error' }) }
          if (this.notice) { StudioNotice({ message: this.notice, kind: 'success' }) }
          if (this.busy) { LoadingProgress().width(28).height(28).color(T.accent) }
          if (this.data !== null) {
            if (this.diff !== null && this.target !== null && this.target.workId) {
              this.sizes()
              Text((this.diff.layoutChanges.indexOf(this.cardSize) >= 0 ? '当前尺寸布局有变化' : '当前尺寸布局相同') +
                (this.diff.sourceChanged ? '  ·  源码包有变化' : '  ·  源码包相同')).fontColor(T.secondary).fontSize(14)
              this.snapshotCard(this.workId, '当前版本 · ' + this.current.slice(-6), this.diff.before ?? '无需求记录')
              this.snapshotCard(this.target.workId, tag(this.target), this.diff.after ?? '无需求记录')
            } else if (this.tab === 1) {
              this.historyView()
            } else {
              this.form()
            }
          }
        }.width('100%').constraintSize({ maxWidth: T.contentWidth }).alignItems(HorizontalAlign.Start)
          .padding({ left: 16, right: 16, top: 8, bottom: 30 })
      }.width('100%').layoutWeight(1).align(Alignment.Top)
    }.width('100%').height('100%').backgroundColor(T.page)
  }
}
