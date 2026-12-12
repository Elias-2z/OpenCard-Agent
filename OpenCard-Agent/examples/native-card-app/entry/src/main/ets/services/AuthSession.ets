import common from '@ohos.app.ability.common';
import { clearReadingWidgets } from './ReadingWidget';
import { clearTrendWidgets } from './TrendWidget';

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
let cleanupProblem: string = '';
let pendingCleanup: boolean = false;
let failedCleanup: boolean = false;
let cleanupRevision: number = 0;
const invalidationHandlers: Array<() => void> = [];

export function onSessionInvalidated(handler: () => void): () => void {
  invalidationHandlers.push(handler);
  return () => {
    const index = invalidationHandlers.indexOf(handler);
    if (index >= 0) { invalidationHandlers.splice(index, 1); }
  };
}

export function bindAuthContext(value: common.UIAbilityContext): void { context = value; }
export function session(): LoginReply | null { return active; }
export function sessionEpoch(): number { return epoch; }
export function cleanupReady(): boolean { return !pendingCleanup && !failedCleanup; }
export function cleanupPending(): boolean { return pendingCleanup; }
export function cleanupMessage(): string {
  return pendingCleanup ? '桌面卡片正在清理，可继续查看账号；清理完成后可以继续创作。' : cleanupProblem;
}

export function retryWidgetCleanup(): void {
  if (pendingCleanup) { return; }
  const host = context;
  if (host === null) { return; }
  const revision = ++cleanupRevision;
  pendingCleanup = true;
  failedCleanup = false;
  Promise.all([clearReadingWidgets(host), clearTrendWidgets(host)]).then((counts: number[]) => {
    const failed = counts[0] + counts[1];
    if (revision !== cleanupRevision) { return; }
    pendingCleanup = false;
    cleanupProblem = failed > 0 ? '部分桌面卡片未刷新，请检查并移除旧卡片。' : '';
  }).catch(() => {
    if (revision !== cleanupRevision) { return; }
    pendingCleanup = false;
    failedCleanup = true;
    cleanupProblem = '本地卡片清理未完成，请重试清理后再继续创作。';
  });
}

export async function invalidateSession(): Promise<void> {
  active = null;
  epoch++;
  for (const handler of invalidationHandlers.slice()) { handler(); }
  // Account navigation must not wait for a possibly stuck system updateForm.
  // The creator/desktop still waits for cleanupReady(), preserving the barrier.
  retryWidgetCleanup();
}

export async function acceptSession(value: LoginReply): Promise<void> {
  if (!value.accessToken || value.tokenType !== 'Bearer' || !value.user.id ||
    !value.user.username || !Number.isFinite(Date.parse(value.expiresAt))) {
    throw new Error('登录服务返回格式不正确。');
  }
  // Also discard pre-account prototype snapshots before the first login.
  const expectedEpoch = epoch + 1;
  await invalidateSession();
  if (epoch !== expectedEpoch) { throw new Error('登录状态已变化，请重新登录。'); }
  active = value;
  epoch++;
}
