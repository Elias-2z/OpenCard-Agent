import http from '@ohos.net.http';
import router from '@ohos.router';
import { StudioBanner, StudioNav, StudioNotice } from '../components/StudioChrome';
import { StudioTheme } from '../model/StudioTheme';
import { apiRequest } from '../services/ApiClient';

@Entry
@Component
struct Register {
  @State private username: string = '';
  @State private password: string = '';
  @State private confirmation: string = '';
  @State private problem: string = '';
  @State private busy: boolean = false;

  onPageHide(): void { this.password = ''; this.confirmation = ''; }

  private async register(): Promise<void> {
    if (this.busy) { return; }
    if (!/^[a-zA-Z0-9_]{4,32}$/.test(this.username.trim())) {
      this.problem = '用户名需为 4～32 位字母、数字或下划线。'; return;
    }
    if (this.password.length < 12 || this.password !== this.confirmation) {
      this.problem = '密码至少 12 位，且两次输入需一致。'; return;
    }
    this.busy = true;
    this.problem = '';
    try {
      await apiRequest('/v1/auth/register', http.RequestMethod.POST,
        JSON.stringify({ username: this.username, password: this.password }), false);
      this.password = ''; this.confirmation = '';
      this.getUIContext().getPromptAction().showToast({ message: '注册成功，请登录' });
      router.back({ url: 'pages/Login', params: { registeredUsername: this.username.trim() } });
    } catch (error) {
      this.problem = error instanceof Error ? error.message : '注册未完成，请重试。';
    } finally { this.busy = false; }
  }

  build() {
    Column() {
      StudioNav({ title: '注册账号', onBack: () => { router.back(); } })
      Scroll() {
        Column({ space: 18 }) {
          StudioBanner({ title: '创建账号', subtitle: '开启你的专属卡片创作空间。' })
          Column({ space: 12 }) {
            Text('填写账号信息').fontSize(20).fontWeight(FontWeight.Bold).fontColor(StudioTheme.ink).margin({ bottom: 4 })
            Text('用户名').fontSize(14).fontWeight(FontWeight.Medium).fontColor(StudioTheme.ink)
            TextInput({ text: this.username, placeholder: '设置用户名' }).maxLength(32)
              .height(52).fontSize(15).fontColor(StudioTheme.ink).placeholderColor(StudioTheme.secondary)
              .backgroundColor(StudioTheme.input).border({ width: 1, color: StudioTheme.border }).borderRadius(13)
              .enabled(!this.busy).onChange((value: string) => { this.username = value; })
            Text('4～32 位字母、数字或下划线。').fontSize(12).lineHeight(19).fontColor(StudioTheme.secondary)
            Text('密码').fontSize(14).fontWeight(FontWeight.Medium).fontColor(StudioTheme.ink).margin({ top: 4 })
            TextInput({ text: this.password, placeholder: '设置密码，12～128 位' }).type(InputType.Password).maxLength(128)
              .height(52).fontSize(16).fontColor(StudioTheme.ink).placeholderColor(StudioTheme.secondary)
              .backgroundColor(StudioTheme.input).border({ width: 1, color: StudioTheme.border }).borderRadius(13)
              .enabled(!this.busy).onChange((value: string) => { this.password = value; })
            Text('确认密码').fontSize(14).fontWeight(FontWeight.Medium).fontColor(StudioTheme.ink).margin({ top: 4 })
            TextInput({ text: this.confirmation, placeholder: '再次输入密码' }).type(InputType.Password).maxLength(128)
              .height(52).fontSize(16).fontColor(StudioTheme.ink).placeholderColor(StudioTheme.secondary)
              .backgroundColor(StudioTheme.input).border({ width: 1, color: StudioTheme.border }).borderRadius(13)
              .enabled(!this.busy).onChange((value: string) => { this.confirmation = value; })
            Text('用户名不区分大小写。').fontSize(12).fontColor(StudioTheme.secondary)
            if (this.problem.length > 0) { StudioNotice({ message: this.problem, kind: 'error' }) }
            Button(this.busy ? '正在注册…' : '创建账号').width('100%').height(StudioTheme.actionHeight)
              .fontSize(16).fontWeight(FontWeight.Medium).fontColor(Color.White).backgroundColor(StudioTheme.accent)
              .borderRadius(14).margin({ top: 8 }).enabled(!this.busy).onClick(() => { this.register(); })
            Row({ space: 4 }) {
              Text('已经有账号？').fontSize(14).fontColor(StudioTheme.secondary)
              Button('返回登录').height(44).padding({ left: 10, right: 10 }).fontSize(14)
                .backgroundColor(Color.Transparent).fontColor(StudioTheme.accent).borderRadius(12)
                .enabled(!this.busy).onClick(() => { router.back(); })
            }.width('100%').justifyContent(FlexAlign.Center)
          }.width('100%').padding(20).borderRadius(22).alignItems(HorizontalAlign.Start)
            .backgroundColor(Color.White).border({ width: 1, color: StudioTheme.border })
        }.width('100%').constraintSize({ maxWidth: StudioTheme.contentWidth })
          .padding({ left: 16, right: 16, top: 8, bottom: 28 }).alignItems(HorizontalAlign.Start)
      }.width('100%').layoutWeight(1).align(Alignment.Top).scrollBar(BarState.Auto)
    }.width('100%').height('100%').justifyContent(FlexAlign.Start).backgroundColor(StudioTheme.page)
  }
}
