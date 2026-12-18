import http from '@ohos.net.http';
import util from '@ohos.util';
import { apiRequest } from './ApiClient';
import { onSessionInvalidated, sessionEpoch } from './AuthSession';

export interface CardTask { requestId: string; state: string; }
export interface CardDraft { description: string; requestId: string; }
interface TaskReply { task: CardTask; }
interface Delivery { requestId: string; workId: string; }
interface PendingCard { epoch: number; description: string; key: string; requestId: string; }
let pending: PendingCard | null = null;
onSessionInvalidated(() => { pending = null; });

// Session-memory only. Restoring a page never submits or advances a paid task.
export function cardDraft(): CardDraft | null {
  if (pending === null || pending.epoch !== sessionEpoch()) { return null; }
  return { description: pending.description, requestId: pending.requestId };
}

function checkedTask(reply: TaskReply, expected: string = ''): CardTask {
  if (!reply.task || !/^req_[0-9a-f]{32}$/.test(reply.task.requestId) ||
    (expected.length > 0 && reply.task.requestId !== expected) || typeof reply.task.state !== 'string') {
    throw new Error('任务响应无效，请查询原任务。');
  }
  return reply.task;
}

export async function submitCard(description: string): Promise<CardTask> {
  const epoch = sessionEpoch();
  if (pending === null || pending.epoch !== epoch || pending.description !== description) {
    pending = { epoch, description, key: util.generateRandomUUID(), requestId: '' };
  }
  const request = pending;
  if (request.requestId.length === 0) {
    const reply = JSON.parse(await apiRequest('/v1/card-tasks', http.RequestMethod.POST,
      JSON.stringify({ description }), true, request.key)) as TaskReply;
    const task = checkedTask(reply);
    if (epoch !== sessionEpoch()) { throw new Error('登录状态已变化。'); }
    request.requestId = task.requestId;
  }
  return cardTask(request.requestId);
}
function path(id: string): string {
  if (!/^req_[0-9a-f]{32}$/.test(id)) { throw new Error('任务标识无效。'); }
  return '/v1/tasks/' + id;
}
export async function cardTask(id: string): Promise<CardTask> {
  const reply = JSON.parse(await apiRequest(path(id), http.RequestMethod.GET)) as TaskReply;
  return checkedTask(reply, id);
}
export async function runCard(id: string): Promise<CardTask> {
  const reply = JSON.parse(await apiRequest(path(id) + '/run', http.RequestMethod.POST, '{}')) as TaskReply;
  return checkedTask(reply, id);
}
export async function cancelCard(id: string): Promise<CardTask> {
  const reply = JSON.parse(await apiRequest(path(id) + '/cancel', http.RequestMethod.POST,
    JSON.stringify({ reason: '用户取消生成' }))) as TaskReply;
  return checkedTask(reply, id);
}
export async function cardWork(id: string): Promise<string> {
  const reply = JSON.parse(await apiRequest(path(id) + '/delivery', http.RequestMethod.GET)) as Delivery;
  if (reply.requestId !== id || !/^wrk_[0-9a-f]{32}$/.test(reply.workId)) { throw new Error('作品标识无效。'); }
  return reply.workId;
}
