import http from '@ohos.net.http';
import router from '@ohos.router';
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
        try { await apiRequest('/v1/auth/logout', http.RequestMethod.POST); }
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
    Scroll() {
      Column({ space: 18 }) {
        Text('我的空间').fontSize(30).fontWeight(FontWeight.Bold).fontColor('#241B3E')
        Text(this.username).fontSize(20).fontColor('#5127D9')
        Button('我的作品').width('100%').enabled(!this.busy)
          .onClick(() => { if (session() !== null) { router.pushUrl({ url: 'pages/WorksList' }); } })
        Button('继续创作').width('100%').backgroundColor('#5127D9').enabled(!this.busy && this.creatorReady)
          .onClick(() => { router.pushUrl({ url: 'pages/Index' }); })
        if (this.cleanupStatus.length > 0) { Text(this.cleanupStatus).fontSize(14).fontColor('#625976') }
        if (!this.creatorReady) {
          Button('重试桌面清理').enabled(!this.busy).onClick(() => { retryWidgetCleanup(); this.refreshCleanup(); })
        }
        Text('最近生成任务').fontSize(18).fontWeight(FontWeight.Medium)
        if (this.tasks.length === 0) { Text('暂无任务，开始创作第一张卡片。').fontColor('#625976') }
        ForEach(this.tasks, (item: TaskSummary) => {
          Column({ space: 6 }) {
            Text(this.stateLabel(item.state)).fontWeight(FontWeight.Medium).fontColor('#5127D9')
            Text(item.requestId).fontSize(12).fontColor('#625976')
            Text(item.updatedAt).fontSize(12).fontColor('#625976')
          }.width('100%').padding(14).borderRadius(14).backgroundColor(Color.White)
        }, (item: TaskSummary) => item.requestId)
        if (this.problem.length > 0) { Text(this.problem).fontSize(14).fontColor('#973A2B') }
        Button('刷新任务').enabled(!this.busy).onClick(() => { this.refresh(); })
        Button(this.busy ? '正在退出与清理…' : '退出登录').enabled(!this.busy)
          .onClick(() => { this.logout(false); })
        if (this.offlineLogout) {
          Button('仅退出本机 / 重试清理').enabled(!this.busy).onClick(() => { this.logout(true); })
        }
      }.width('100%').constraintSize({ maxWidth: 540 }).padding(24)
    }.width('100%').height('100%').backgroundColor('#F5F3FC')
  }
}
