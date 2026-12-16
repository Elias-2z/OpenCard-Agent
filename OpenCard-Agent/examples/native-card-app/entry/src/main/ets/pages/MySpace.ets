import http from '@ohos.net.http';
import router from '@ohos.router';
import { StudioBanner, StudioEmpty, StudioNav, StudioNotice } from '../components/StudioChrome';
import { StudioTheme } from '../model/StudioTheme';
import { workTime } from '../services/WorksClient';
import { apiRequest } from '../services/ApiClient';
import { cleanupMessage, cleanupPending, cleanupReady, invalidateSession, onSessionInvalidated,
  retryWidgetCleanup, session, sessionEpoch } from '../services/AuthSession';

interface TaskSummary { requestId: string; state: string; updatedAt: string; }
interface TaskPage { items: TaskSummary[]; nextCursor: number | null; }

@Entry
@Component
struct MySpace {
  @State private username: string = '';
  @State private tasks: TaskSummary[] = [];
  @State private problem: string = '';
  @State private busy: boolean = false;
  @State private offlineLogout: boolean = false;
  @State private cleanupStatus: string = '';
  @State private creatorReady: boolean = false;
  private pageEpoch: number = -1;
  private releaseInvalidation: (() => void) | null = null;
  private cleanupTimer: number = -1;

  aboutToAppear(): void {
    this.releaseInvalidation = onSessionInvalidated(() => this.clearPrivateState());
  }

  onPageShow(): void { this.refresh(); this.refreshCleanup(); }
  onPageHide(): void { this.stopCleanupTimer(); }
  aboutToBeDeleted(): void {
    this.stopCleanupTimer();
    if (this.releaseInvalidation !== null) { this.releaseInvalidation(); }
  }

  private clearPrivateState(): void {
    this.stopCleanupTimer();
    this.tasks = []; this.username = ''; this.problem = ''; this.pageEpoch = -1;
    this.creatorReady = false;
  }

  private stopCleanupTimer(): void {
    if (this.cleanupTimer >= 0) { clearTimeout(this.cleanupTimer); this.cleanupTimer = -1; }
  }

  private refreshCleanup(): void {
    this.stopCleanupTimer();
    this.cleanupStatus = cleanupMessage(); this.creatorReady = cleanupReady();
    if (cleanupPending() && session() !== null) {
      this.cleanupTimer = setTimeout(() => this.refreshCleanup(), 500);
    }
  }

  private stateLabel(state: string): string {
    switch (state) {
      case 'RECEIVED': return '已提交';
      case 'SPECIFYING': return '整理需求';
      case 'PLANNING': return '规划布局';
      case 'GENERATING': return '生成中';
      case 'VALIDATING': return '验证中';
      case 'PREVIEWING': return '准备预览';
      case 'WAITING_INPUT': return '等待补充需求';
      case 'BLOCKED_ENVIRONMENT': return '生成暂时受阻';
      case 'FAILED': return '生成失败';
      case 'CANCELLED': return '已取消';
      case 'COMPLETED': return '已完成';
      default: return '读取状态中';
    }
  }

  private async refresh(): Promise<void> {
    const account = session();
    if (account === null) { this.clearPrivateState(); router.replaceUrl({ url: 'pages/Login' }); return; }
    const epoch = sessionEpoch();
    if (this.pageEpoch !== epoch) { this.clearPrivateState(); this.pageEpoch = epoch; }
    this.username = account.user.username;
    this.problem = '';
    try {
      const raw = await apiRequest('/v1/me/tasks', http.RequestMethod.GET);
      if (epoch === sessionEpoch()) { this.tasks = (JSON.parse(raw) as TaskPage).items; }
    } catch (error) {
      if (epoch !== sessionEpoch()) {
        if (session() === null) { this.tasks = []; router.replaceUrl({ url: 'pages/Login' }); }
        return;
      }
      this.problem = error instanceof Error ? error.message : '暂时无法读取任务。';
      if (session() === null) { router.replaceUrl({ url: 'pages/Login' }); }
    }
  }

  private async logout(localOnly: boolean): Promise<void> {
    if (this.busy) { return; }
    this.busy = true;
    try {
      if (!localOnly) {
        try { await apiRequest('/v1/auth/logout', http.RequestMethod.POST, '{}'); }
        catch (error) {
          if (session() !== null) {
            this.offlineLogout = true;
            this.problem = '无法撤销服务端会话。可重试，或仅退出本机；服务端会话最迟 24 小时后失效。';
            return;
          }
        }
      }
      await invalidateSession();
      this.tasks = []; this.username = '';
      const warning = cleanupMessage();
      if (warning.length > 0) { this.getUIContext().getPromptAction().showToast({ message: warning }); }
      await router.replaceUrl({ url: 'pages/Login' });
      router.clear();
    } catch {
      this.problem = '本机已退出，但桌面清理尚未完成，请重试清理。';
      this.offlineLogout = true;
    } finally { this.busy = false; }
  }

  build() {
    Column() {
      StudioNav({ title: '个人中心', showBack: false, showRefresh: true, busy: this.busy,
        onRefresh: () => { this.refresh(); } })
      Scroll() {
        Column({ space: 16 }) {
          StudioBanner({ title: '我的空间', subtitle: '从这里继续创作，回看你的卡片。' })
          Column({ space: 18 }) {
            Row({ space: 12 }) {
              Column() { Image($r('app.media.studio_user')).width(28).height(28) }
                .width(52).height(52).borderRadius(17).backgroundColor(StudioTheme.accentSoft).justifyContent(FlexAlign.Center)
              Column({ space: 5 }) {
                Text(this.username.length > 0 ? this.username : '正在读取账号').fontSize(19).fontWeight(FontWeight.Bold)
                  .fontColor(StudioTheme.ink).maxLines(1).textOverflow({ overflow: TextOverflow.Ellipsis })
                Text('你的专属创作空间').fontSize(13).fontColor(StudioTheme.secondary)
              }.layoutWeight(1).alignItems(HorizontalAlign.Start)
            }.width('100%')
            Row({ space: 10 }) {
              Button('我的作品').layoutWeight(1).height(StudioTheme.actionHeight).fontSize(15).fontColor(Color.White)
                .backgroundColor(StudioTheme.accent).borderRadius(14).enabled(!this.busy)
                .onClick(() => { if (session() !== null) { router.pushUrl({ url: 'pages/WorksList' }); } })
              Button('继续创作').layoutWeight(1).height(StudioTheme.actionHeight).fontSize(15).fontColor(StudioTheme.accent)
                .backgroundColor(StudioTheme.accentSoft).borderRadius(14).enabled(!this.busy && this.creatorReady)
                .onClick(() => { router.pushUrl({ url: 'pages/CardCreator' }); })
            }.width('100%')
          }.width('100%').padding(18).alignItems(HorizontalAlign.Start).borderRadius(22)
            .backgroundColor(Color.White).border({ width: 1, color: StudioTheme.border })
          if (this.cleanupStatus.length > 0) { StudioNotice({ message: this.cleanupStatus }) }
          if (!this.creatorReady) {
            Button('重试桌面清理').width('100%').height(StudioTheme.actionHeight).fontSize(14)
              .fontColor(StudioTheme.accent).backgroundColor(StudioTheme.accentSoft).borderRadius(14)
              .enabled(!this.busy).onClick(() => { retryWidgetCleanup(); this.refreshCleanup(); })
          }
          Row() {
            Text('最近生成任务').fontSize(18).fontWeight(FontWeight.Bold).fontColor(StudioTheme.ink).layoutWeight(1)
            Text(this.tasks.length.toString() + ' 条记录').fontSize(13).fontColor(StudioTheme.secondary)
          }.width('100%').margin({ top: 6 })
          if (this.tasks.length === 0) {
            StudioEmpty({ title: '从第一张卡片开始', message: '点击“继续创作”，把想法变成一张卡片。' })
          }
          ForEach(this.tasks, (item: TaskSummary) => {
            Row({ space: 12 }) {
              Column() { Image($r('app.media.studio_cards')).width(26).height(26) }
                .width(44).height(44).borderRadius(13).backgroundColor(StudioTheme.accentSoft).justifyContent(FlexAlign.Center)
              Column({ space: 7 }) {
                Row({ space: 8 }) {
                  Text(this.stateLabel(item.state)).fontSize(16).fontWeight(FontWeight.Medium).layoutWeight(1)
                    .fontColor(item.state === 'COMPLETED' ? StudioTheme.success : StudioTheme.ink)
                  Text(item.requestId.slice(-6)).fontSize(12).fontColor(StudioTheme.secondary)
                    .accessibilityText('任务编号 ' + item.requestId)
                }.width('100%')
                Text(workTime(item.updatedAt)).fontSize(12).fontColor(StudioTheme.secondary)
              }.layoutWeight(1).alignItems(HorizontalAlign.Start)
            }.width('100%').padding(16).borderRadius(18).backgroundColor(Color.White)
              .border({ width: 1, color: StudioTheme.border })
          }, (item: TaskSummary) => item.requestId)
          Column({ space: 12 }) {
            Text('账号与安全').fontSize(18).fontWeight(FontWeight.Bold).fontColor(StudioTheme.ink)
            Text('退出后将清除本机登录状态。').fontSize(13).fontColor(StudioTheme.secondary)
            if (this.problem.length > 0) { StudioNotice({ message: this.problem, kind: 'error' }) }
            Button(this.busy ? '正在退出…' : '退出登录').width('100%').height(StudioTheme.actionHeight).fontSize(15)
              .fontColor(StudioTheme.accent).backgroundColor(Color.White).borderRadius(14)
              .border({ width: 1, color: StudioTheme.border }).enabled(!this.busy).onClick(() => { this.logout(false); })
            if (this.offlineLogout) {
              Button('仅退出本机 / 重试清理').width('100%').height(StudioTheme.actionHeight).fontSize(14)
                .fontColor(StudioTheme.accent).backgroundColor(StudioTheme.accentSoft).borderRadius(14)
                .enabled(!this.busy).onClick(() => { this.logout(true); })
            }
          }.width('100%').padding(18).alignItems(HorizontalAlign.Start).borderRadius(22)
            .backgroundColor(Color.White).border({ width: 1, color: StudioTheme.border })
        }.width('100%').constraintSize({ maxWidth: StudioTheme.contentWidth })
          .padding({ left: 16, right: 16, top: 8, bottom: 28 }).alignItems(HorizontalAlign.Start)
      }.width('100%').layoutWeight(1).align(Alignment.Top).scrollBar(BarState.Auto)
    }.width('100%').height('100%').justifyContent(FlexAlign.Start).backgroundColor(StudioTheme.page)
  }
}
