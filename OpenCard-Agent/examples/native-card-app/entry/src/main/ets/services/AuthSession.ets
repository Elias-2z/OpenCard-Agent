import common from '@ohos.app.ability.common';
import { clearReadingWidgets } from './ReadingWidget';

export interface AccountUser { id: string; username: string; createdAt: string; }
export interface LoginReply {
  accessToken: string;
  tokenType: string;
  expiresAt: string;
  user: AccountUser;
}

let active: LoginReply | null = null;
let epoch: number = 0;
let context: common.UIAbilityContext | null = null;
let cleanup: Promise<void> = Promise.resolve();
let cleanupProblem: string = '';
const invalidationHandlers: Array<() => void> = [];

export function onSessionInvalidated(handler: () => void): void {
  invalidationHandlers.push(handler);
}

export function bindAuthContext(value: common.UIAbilityContext): void { context = value; }
export function session(): LoginReply | null { return active; }
export function sessionEpoch(): number { return epoch; }
export function cleanupMessage(): string { return cleanupProblem; }

export async function invalidateSession(): Promise<void> {
  active = null;
  epoch++;
  for (const handler of invalidationHandlers) { handler(); }
  const host = context;
  if (host !== null) {
    cleanup = clearReadingWidgets(host).then((failed: number) => {
      cleanupProblem = failed > 0 ? '部分桌面卡片未刷新，请检查并移除旧卡片。' : '';
    }).catch(() => {
      cleanupProblem = '本地卡片清理未完成，请重试后再使用桌面卡片。';
      throw new Error(cleanupProblem);
    });
  }
  await cleanup;
}

export async function acceptSession(value: LoginReply): Promise<void> {
  if (!value.accessToken || value.tokenType !== 'Bearer' || !value.user.id ||
    !value.user.username || !Number.isFinite(Date.parse(value.expiresAt))) {
    throw new Error('登录服务返回格式不正确。');
  }
  // Also discard pre-account prototype snapshots before the first login.
  await invalidateSession();
  active = value;
  epoch++;
}
