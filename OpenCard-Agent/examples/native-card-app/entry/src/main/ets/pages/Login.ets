import http from '@ohos.net.http';
import router from '@ohos.router';
import { StudioBanner, StudioNotice } from '../components/StudioChrome';
import { StudioTheme } from '../model/StudioTheme';
import { apiRequest } from '../services/ApiClient';
import { acceptSession, LoginReply, session } from '../services/AuthSession';

interface LoginParams { registeredUsername?: string; }

@Entry
@Component
struct Login {
  @State private username: string = '';
  @State private password: string = '';
  @State private problem: string = '';
  @State private busy: boolean = false;

  aboutToAppear(): void {
    if (session() !== null) { router.replaceUrl({ url: 'pages/MySpace' }); }
  }

  onPageShow(): void {
    if (session() !== null) { router.replaceUrl({ url: 'pages/MySpace' }); return; }
    const params = router.getParams() as LoginParams;
    if (params && typeof params.registeredUsername === 'string') {
      this.username = params.registeredUsername;
    }
  }

  onPageHide(): void { this.password = ''; }

  private async login(): Promise<void> {
    if (this.busy) { return; }
    this.busy = true;
    this.problem = '';
    try {
      const raw = await apiRequest('/v1/auth/login', http.RequestMethod.POST,
        JSON.stringify({ username: this.username, password: this.password }), false);
      await acceptSession(JSON.parse(raw) as LoginReply);
      this.password = '';
      await router.replaceUrl({ url: 'pages/MySpace' });
      router.clear();
    } catch (error) {
      this.problem = error instanceof Error ? error.message : '登录未完成，请检查服务连接。';
      this.password = '';
    } finally { this.busy = false; }
  }

  build() {
    Scroll() {
      Column({ space: 18 }) {
        StudioBanner({ title: '欢迎回来', subtitle: '登录后，继续你的卡片创作。' })
        Column({ space: 12 }) {
          Text('账号登录').fontSize(20).fontWeight(FontWeight.Bold).fontColor(StudioTheme.ink).margin({ bottom: 4 })
          Text('用户名').fontSize(14).fontWeight(FontWeight.Medium).fontColor(StudioTheme.ink)
          TextInput({ text: this.username, placeholder: '输入用户名' }).maxLength(32)
            .height(52).fontSize(16).fontColor(StudioTheme.ink).placeholderColor(StudioTheme.secondary)
            .backgroundColor(StudioTheme.input).border({ width: 1, color: StudioTheme.border }).borderRadius(13)
            .enabled(!this.busy).onChange((value: string) => { this.username = value; })
          Text('密码').fontSize(14).fontWeight(FontWeight.Medium).fontColor(StudioTheme.ink).margin({ top: 4 })
          TextInput({ text: this.password, placeholder: '输入密码，至少 12 位' }).type(InputType.Password).maxLength(128)
            .height(52).fontSize(16).fontColor(StudioTheme.ink).placeholderColor(StudioTheme.secondary)
            .backgroundColor(StudioTheme.input).border({ width: 1, color: StudioTheme.border }).borderRadius(13)
            .enabled(!this.busy).onChange((value: string) => { this.password = value; })
          if (this.problem.length > 0) { StudioNotice({ message: this.problem, kind: 'error' }) }
          Button(this.busy ? '正在登录…' : '登录并进入空间').width('100%').height(StudioTheme.actionHeight)
            .fontSize(16).fontWeight(FontWeight.Medium).fontColor(Color.White).backgroundColor(StudioTheme.accent)
            .borderRadius(14).margin({ top: 8 }).enabled(!this.busy && this.username.trim().length >= 4 && this.password.length >= 12)
            .onClick(() => { this.login(); })
          Row({ space: 4 }) {
            Text('还没有账号？').fontSize(14).fontColor(StudioTheme.secondary)
            Button('创建新账号').height(44).padding({ left: 10, right: 10 }).fontSize(14)
              .backgroundColor(Color.Transparent).fontColor(StudioTheme.accent).borderRadius(12)
              .enabled(!this.busy).onClick(() => { this.password = ''; router.pushUrl({ url: 'pages/Register' }); })
          }.width('100%').justifyContent(FlexAlign.Center)
        }.width('100%').padding(20).borderRadius(22).alignItems(HorizontalAlign.Start)
          .backgroundColor(Color.White).border({ width: 1, color: StudioTheme.border })
        Text('密码不会保存在本机，App 重启后需重新登录。').fontSize(13).lineHeight(21)
          .fontColor(StudioTheme.secondary).textAlign(TextAlign.Center).width('100%').padding({ left: 12, right: 12 })
      }.width('100%').constraintSize({ maxWidth: StudioTheme.contentWidth })
        .padding({ left: 16, right: 16, top: 24, bottom: 28 }).alignItems(HorizontalAlign.Start)
    }.width('100%').height('100%').align(Alignment.Top).scrollBar(BarState.Auto).backgroundColor(StudioTheme.page)
  }
}
