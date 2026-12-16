import common from '@ohos.app.ability.common';
import router from '@ohos.router';
import { WorkPreview } from '../components/WorkPreview';
import { StudioEmpty, StudioNav, StudioNotice } from '../components/StudioChrome';
import { StudioTheme } from '../model/StudioTheme';
import { onSessionInvalidated, session, sessionEpoch } from '../services/AuthSession';
import { workDetail, workTime, WorkDetail as WorkData } from '../services/WorksClient';
import { saveWorkSource } from '../services/SourceExport';

interface WorkParams { workId?: string; }
@Entry
@Component
struct WorkDetail {
  @State private data: WorkData | null = null;
  @State private cardSize: string = '2x2';
  @State private problem: string = '';
  @State private notice: string = '';
  @State private busy: boolean = false;
  @State private saving: boolean = false;
  private workId: string = '';
  private epoch: number = -1;
  private sequence: number = 0;
  @State private active: boolean = false;
  private unsubscribe: (() => void) | null = null;
  aboutToAppear(): void {
    this.workId = (router.getParams() as WorkParams).workId ?? '';
    this.unsubscribe = onSessionInvalidated(() => this.clear());
  }
  onPageShow(): void {
    this.active = true;
    if (session() === null) { this.clear(); router.replaceUrl({ url: 'pages/Login' }); return; }
    this.clear(); this.epoch = sessionEpoch(); this.load();
  }
  onPageHide(): void { this.active = false; this.sequence++; }
  aboutToBeDeleted(): void { this.onPageHide(); this.clear(); if (this.unsubscribe !== null) { this.unsubscribe(); } }
  private clear(): void {
    this.sequence++; this.data = null; this.problem = ''; this.notice = ''; this.busy = false; this.saving = false; this.epoch = -1;
  }
  private valid(seq: number): boolean { return this.active && seq === this.sequence && this.epoch === sessionEpoch() && session() !== null; }
  private async load(): Promise<void> {
    const seq = ++this.sequence; this.busy = true; this.problem = ''; this.notice = '';
    try {
      const data = await workDetail(this.workId);
      if (this.valid(seq)) { this.data = data; this.cardSize = data.sizes[0]; }
    } catch (error) {
      if (this.valid(seq)) { this.problem = error instanceof Error ? error.message : '作品暂不可用。'; }
      if (this.active && session() === null) { router.replaceUrl({ url: 'pages/Login' }); }
    } finally { if (this.valid(seq)) { this.busy = false; } }
  }
  private async download(hap: boolean = false): Promise<void> {
    const seq = this.sequence; const data = this.data;
    const bundle = hap ? data?.hapBundle : data?.sourceBundle;
    if (this.saving || data === null || bundle === undefined || bundle.status !== 'AVAILABLE' || !this.valid(seq)) { return; }
    this.saving = true; this.problem = ''; this.notice = '';
    try {
      const saved = await saveWorkSource(this.getUIContext().getHostContext() as common.UIAbilityContext,
        data.workId, bundle, () => this.valid(seq), hap);
      if (this.valid(seq)) { this.notice = saved ? hap ? 'HAP 已保存。' : '源码 ZIP 已保存。' : '已取消保存。'; }
    } catch (error) {
      if (this.valid(seq)) { this.problem = error instanceof Error ? error.message : '源码保存失败，请重试。'; }
    } finally { if (this.valid(seq)) { this.saving = false; } }
  }
  private sourceProblem(): string {
    return this.data?.sourceBundle.code === 'RESOURCE_TOO_LARGE' ?
      '源码包超过 10 MiB 下载上限。' : '源码缺失或完整性校验失败，请刷新或稍后重试。';
  }
  private sourceSize(): string {
    const bytes = this.data?.sourceBundle.bytes;
    if (typeof bytes !== 'number') { return 'ZIP 工程文件'; }
    return bytes < 1024 * 1024 ? Math.max(1, Math.ceil(bytes / 1024)).toString() + ' KB · ZIP' :
      (bytes / (1024 * 1024)).toFixed(1) + ' MB · ZIP';
  }
  private openTools(tab: number): void {
    if (!this.valid(this.sequence) || !this.data || this.saving || this.busy) { return; }
    router.pushUrl({ url: 'pages/WorkActions', params: {
      workId: this.data.workId, cardSize: this.cardSize, tab: tab
    } });
  }

  build() {
    Column() {
      StudioNav({ title: '作品详情', onBack: () => { router.back(); } })
      Scroll() {
        Column({ space: 16 }) {
          if (this.busy && this.data === null) {
            StudioEmpty({ title: '正在打开作品', message: '读取需求、预览与源码信息。', loading: true })
          }
          if (this.data !== null) {
            Column({ space: 12 }) {
              Row() {
                Text('已完成构建').fontSize(12).fontWeight(FontWeight.Medium).fontColor(StudioTheme.success)
                  .padding({ left: 9, right: 9, top: 5, bottom: 5 }).borderRadius(8).backgroundColor(StudioTheme.successSoft)
                Text('我的作品').fontSize(12).fontColor(StudioTheme.secondary).layoutWeight(1).textAlign(TextAlign.End)
              }.width('100%')
              Text(this.data.title).width('100%').fontSize(25).fontWeight(FontWeight.Bold).fontColor(StudioTheme.ink)
              Text(workTime(this.data.createdAt)).fontSize(13).fontColor(StudioTheme.secondary)
              Row({ space: 6 }) {
                ForEach(['继续编辑', '历史版本', '问题反馈'], (label: string, index: number) => {
                  Button(label).layoutWeight(1).height(44).borderRadius(12).fontSize(14)
                    .padding({ left: 2, right: 2 })
                    .fontColor(index === 0 ? Color.White : StudioTheme.accent)
                    .backgroundColor(index === 0 ? StudioTheme.accent : StudioTheme.accentSoft)
                    .onClick(() => this.openTools(index))
                })
              }.width('100%')
            }.width('100%').padding(18).alignItems(HorizontalAlign.Start).borderRadius(22)
              .backgroundColor(Color.White).border({ width: 1, color: StudioTheme.border })

            Column({ space: 14 }) {
              Row() {
                Text('卡片预览').fontSize(18).fontWeight(FontWeight.Bold).fontColor(StudioTheme.ink).layoutWeight(1)
                Text(this.cardSize.replace('x', '×')).fontSize(13).fontColor(StudioTheme.secondary)
              }.width('100%')
              Row({ space: 4 }) {
                ForEach(this.data.sizes, (size: string) => {
                  Button(size.replace('x', '×')).layoutWeight(1).height(44).borderRadius(10).fontSize(14)
                    .fontWeight(FontWeight.Medium).fontColor(size === this.cardSize ? StudioTheme.accent : StudioTheme.secondary)
                    .backgroundColor(size === this.cardSize ? Color.White : Color.Transparent)
                    .accessibilityText('预览尺寸 ' + size.replace('x', '×')).accessibilitySelected(size === this.cardSize)
                    .onClick(() => { this.cardSize = size; })
                }, (size: string) => size)
              }.width('100%').padding(4).borderRadius(14).backgroundColor(StudioTheme.accentSoft)
              WorkPreview({ workId: this.data.workId, cardSize: this.cardSize, previewEnabled: this.active })
            }.width('100%').padding(16).alignItems(HorizontalAlign.Start).borderRadius(22)
              .backgroundColor(Color.White).border({ width: 1, color: StudioTheme.border })

            Column({ space: 12 }) {
              Text(this.data.descriptionSource === 'CAPTURED' ? '原始需求' : '需求记录')
                .fontSize(18).fontWeight(FontWeight.Bold).fontColor(StudioTheme.ink)
              Text(this.data.description ?? '历史任务未保存可确认的原始需求。').width('100%')
                .fontSize(15).lineHeight(24).fontColor(StudioTheme.secondary)
              if (this.data.descriptionSource === 'LEGACY_NORMALIZED') {
                Text('历史记录已去除系统提示，原始空白可能已丢失。').fontSize(12).lineHeight(19).fontColor(StudioTheme.secondary)
              }
            }.width('100%').padding(18).alignItems(HorizontalAlign.Start).borderRadius(22)
              .backgroundColor(Color.White).border({ width: 1, color: StudioTheme.border })

            Column({ space: 12 }) {
              Row({ space: 12 }) {
                Column() { Image($r('app.media.studio_download')).width(24).height(24) }
                  .width(48).height(48).borderRadius(14).backgroundColor(StudioTheme.accentSoft).justifyContent(FlexAlign.Center)
                Column({ space: 5 }) {
                  Text('工程源码').fontSize(17).fontWeight(FontWeight.Bold).fontColor(StudioTheme.ink)
                  Text(this.sourceSize()).fontSize(13).fontColor(StudioTheme.secondary)
                }.layoutWeight(1).alignItems(HorizontalAlign.Start)
                Text(this.data.sourceBundle.status === 'AVAILABLE' ? '可下载' : '暂不可用').fontSize(12)
                  .fontColor(this.data.sourceBundle.status === 'AVAILABLE' ? StudioTheme.accent : StudioTheme.error)
              }.width('100%')
              if (this.data.sourceBundle.status !== 'AVAILABLE') { StudioNotice({ message: this.sourceProblem(), kind: 'error' }) }
            }.width('100%').padding(18).alignItems(HorizontalAlign.Start).borderRadius(22)
              .backgroundColor(Color.White).border({ width: 1, color: StudioTheme.border })
          }
          if (this.problem.length > 0) { StudioNotice({ message: this.problem, kind: 'error' }) }
          if (this.notice.length > 0) { StudioNotice({ message: this.notice }) }
        }.width('100%').constraintSize({ maxWidth: StudioTheme.contentWidth })
          .padding({ left: 16, right: 16, top: 8, bottom: 24 }).alignItems(HorizontalAlign.Start)
      }.width('100%').layoutWeight(1).align(Alignment.Top).scrollBar(BarState.Auto)
      Row({ space: 10 }) {
        Button('重新读取').layoutWeight(1).height(StudioTheme.actionHeight).borderRadius(14).fontSize(14)
          .padding({ left: 8, right: 8 })
          .fontColor(StudioTheme.accent).backgroundColor(StudioTheme.accentSoft).enabled(!this.busy && !this.saving)
          .onClick(() => { this.load(); })
        Button('下载 HAP').height(StudioTheme.actionHeight).fontColor(StudioTheme.accent)
          .enabled(!this.saving && this.data?.hapBundle?.status === 'AVAILABLE')
          .onClick(() => { this.download(true); })
        Button(this.saving ? '正在保存…' : '下载源码 ZIP').layoutWeight(2).height(StudioTheme.actionHeight)
          .padding({ left: 8, right: 8 })
          .borderRadius(14).fontSize(15).fontWeight(FontWeight.Medium).fontColor(Color.White)
          .backgroundColor(StudioTheme.accent).enabled(!this.busy && !this.saving && this.data?.sourceBundle.status === 'AVAILABLE')
          .onClick(() => { this.download(); })
      }.width('100%').constraintSize({ maxWidth: StudioTheme.contentWidth })
        .padding({ left: 16, right: 16, top: 12, bottom: 16 })
    }.width('100%').height('100%').justifyContent(FlexAlign.Start).backgroundColor(StudioTheme.page)
  }
}
