import http from '@ohos.net.http';
import router from '@ohos.router';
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
        Text('OpenCard Studio').fontSize(30).fontWeight(FontWeight.Bold).fontColor('#5127D9')
        Text('登录，进入你的创作空间').fontSize(18).fontColor('#625976')
        TextInput({ text: this.username, placeholder: '用户名' }).maxLength(32)
          .enabled(!this.busy).onChange((value: string) => { this.username = value; })
        TextInput({ text: this.password, placeholder: '密码' }).type(InputType.Password).maxLength(128)
          .enabled(!this.busy).onChange((value: string) => { this.password = value; })
        if (this.problem.length > 0) { Text(this.problem).fontSize(14).fontColor('#973A2B') }
        Button(this.busy ? '登录中…' : '登录').width('100%').backgroundColor('#5127D9')
          .enabled(!this.busy && this.username.trim().length >= 4 && this.password.length >= 12)
          .onClick(() => { this.login(); })
        Button('创建新账号').backgroundColor(Color.Transparent).fontColor('#5127D9')
          .enabled(!this.busy).onClick(() => { this.password = ''; router.pushUrl({ url: 'pages/Register' }); })
        Text('本版不保存密码；App 进程重启后需要重新登录。').fontSize(13).fontColor('#625976')
      }.width('100%').constraintSize({ maxWidth: 440 }).padding(28)
    }.width('100%').height('100%').backgroundColor('#F5F3FC')
  }
}
