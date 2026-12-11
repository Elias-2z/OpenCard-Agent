import common from '@ohos.app.ability.common';
import router from '@ohos.router';
import { WorkPreview } from '../components/WorkPreview';
import { onSessionInvalidated, session, sessionEpoch } from '../services/AuthSession';
import { workDetail, workTime, WorkDetail as WorkData } from '../services/WorksClient';
import { saveWorkSource } from '../services/SourceExport';

interface WorkParams { workId?: string; }
@Entry
@Component
struct WorkDetail {
  @State private data: WorkData | null = null;
  @State private size: string = '2x2';
  @State private problem: string = '';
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
    this.sequence++; this.data = null; this.problem = ''; this.busy = false; this.saving = false; this.epoch = -1;
  }
  private valid(seq: number): boolean { return this.active && seq === this.sequence && this.epoch === sessionEpoch() && session() !== null; }
  private async load(): Promise<void> {
    const seq = ++this.sequence; this.busy = true; this.problem = '';
    try {
      const data = await workDetail(this.workId);
      if (this.valid(seq)) { this.data = data; this.size = data.sizes[0]; }
    } catch (error) {
      if (this.valid(seq)) { this.problem = error instanceof Error ? error.message : '作品暂不可用。'; }
      if (this.active && session() === null) { router.replaceUrl({ url: 'pages/Login' }); }
    } finally { if (this.valid(seq)) { this.busy = false; } }
  }
  private async download(): Promise<void> {
    const seq = this.sequence; const data = this.data;
    if (this.saving || data === null || data.sourceBundle.status !== 'AVAILABLE' || !this.valid(seq)) { return; }
    this.saving = true; this.problem = '';
    try {
      const saved = await saveWorkSource(this.getUIContext().getHostContext() as common.UIAbilityContext,
        data.workId, data.sourceBundle, () => this.valid(seq));
      if (this.valid(seq)) { this.problem = saved ? '源码 ZIP 已保存。' : '已取消保存。'; }
    } catch (error) {
      if (this.valid(seq)) { this.problem = error instanceof Error ? error.message : '源码保存失败，请重试。'; }
    } finally { if (this.valid(seq)) { this.saving = false; } }
  }
  private sourceProblem(): string {
    return this.data?.sourceBundle.code === 'RESOURCE_TOO_LARGE' ?
      '源码包超过 10 MiB 下载上限。' : '源码缺失或完整性校验失败，请刷新或稍后重试。';
  }
  build() {
    Scroll() {
      Column({ space: 16 }) {
        Row() {
          Button('返回').onClick(() => { router.back(); })
          Text('作品详情').fontSize(28).fontWeight(FontWeight.Bold).layoutWeight(1)
        }.width('100%')
        if (this.busy) { Text('正在读取作品…') }
        if (this.data !== null) {
          Text(this.data.title).fontSize(24).fontWeight(FontWeight.Medium).fontColor('#241B3E')
          Text(workTime(this.data.createdAt)).fontSize(13).fontColor('#625976')
          Text('构建通过 · 视觉效果以预览证据为准').fontSize(14).fontColor('#625976')
          Text(this.data.descriptionSource === 'CAPTURED' ? '原始需求' : '需求记录').fontSize(18).fontWeight(FontWeight.Medium)
          Text(this.data.description ?? '历史任务未保存可确认的原始需求。').fontSize(16)
          if (this.data.descriptionSource === 'LEGACY_NORMALIZED') { Text('历史任务：已去除系统提示，原始空白可能已丢失。').fontSize(12).fontColor('#625976') }
          Row({ space: 8 }) {
            ForEach(this.data.sizes, (size: string) => {
              Button(size.replace('x', '×')).backgroundColor(size === this.size ? '#5127D9' : '#81768E')
                .onClick(() => { this.size = size; })
            })
          }
          WorkPreview({ workId: this.data.workId, size: this.size, enabled: this.active })
          Button(this.saving ? '正在下载与保存…' : '下载源码 ZIP').width('100%').backgroundColor('#5127D9')
            .enabled(!this.saving && this.data.sourceBundle.status === 'AVAILABLE').onClick(() => { this.download(); })
          if (this.data.sourceBundle.status !== 'AVAILABLE') { Text(this.sourceProblem()).fontColor('#973A2B') }
        }
        if (this.problem.length > 0) { Text(this.problem).fontColor('#973A2B') }
        Button('重新读取').enabled(!this.busy && !this.saving).onClick(() => { this.load(); })
      }.width('100%').padding(24)
    }.width('100%').height('100%').backgroundColor('#F5F3FC')
  }
}
