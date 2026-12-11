import http from '@ohos.net.http';
import router from '@ohos.router';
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
      router.back({ params: { registeredUsername: this.username.trim() } });
    } catch (error) {
      this.problem = error instanceof Error ? error.message : '注册未完成，请重试。';
    } finally { this.busy = false; }
  }

  build() {
    Scroll() {
      Column({ space: 18 }) {
        Text('创建账号').fontSize(30).fontWeight(FontWeight.Bold).fontColor('#241B3E')
        Text('用户名不区分大小写；密码为 12～128 位。').fontSize(14).fontColor('#625976')
        TextInput({ text: this.username, placeholder: '用户名' }).maxLength(32).enabled(!this.busy)
          .onChange((value: string) => { this.username = value; })
        TextInput({ text: this.password, placeholder: '密码' }).type(InputType.Password)
          .maxLength(128).enabled(!this.busy).onChange((value: string) => { this.password = value; })
        TextInput({ text: this.confirmation, placeholder: '确认密码' }).type(InputType.Password)
          .maxLength(128).enabled(!this.busy).onChange((value: string) => { this.confirmation = value; })
        if (this.problem.length > 0) { Text(this.problem).fontSize(14).fontColor('#973A2B') }
        Button(this.busy ? '注册中…' : '注册').width('100%').backgroundColor('#5127D9')
          .enabled(!this.busy).onClick(() => { this.register(); })
        Button('返回登录').backgroundColor(Color.Transparent).fontColor('#5127D9')
          .enabled(!this.busy).onClick(() => { router.back(); })
      }.width('100%').constraintSize({ maxWidth: 440 }).padding(28)
    }.width('100%').height('100%').backgroundColor('#F5F3FC')
  }
}
