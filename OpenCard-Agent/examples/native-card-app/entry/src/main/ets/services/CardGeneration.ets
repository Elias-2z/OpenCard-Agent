import http from '@ohos.net.http';
import util from '@ohos.util';
import { apiRequest } from './ApiClient';
import { onSessionInvalidated, sessionEpoch } from './AuthSession';

export interface CardTask { requestId: string; state: string; }
interface TaskReply { task: CardTask; }
interface Delivery { requestId: string; workId: string; }
interface PendingCard { epoch: number; description: string; key: string; requestId: string; }
let pending: PendingCard | null = null;
onSessionInvalidated(() => { pending = null; });

export async function submitCard(description: string): Promise<CardTask> {
  const epoch = sessionEpoch();
  if (pending === null || pending.epoch !== epoch || pending.description !== description) {
    pending = { epoch, description, key: util.generateRandomUUID(), requestId: '' };
  }
  const request = pending;
  if (request.requestId.length === 0) {
    const reply = JSON.parse(await apiRequest('/v1/card-tasks', http.RequestMethod.POST,
      JSON.stringify({ description }), true, request.key)) as TaskReply;
    if (!/^req_[0-9a-f]{32}$/.test(reply.task.requestId)) { throw new Error('任务标识无效。'); }
    if (epoch !== sessionEpoch()) { throw new Error('登录状态已变化。'); }
    request.requestId = reply.task.requestId;
  }
  return cardTask(request.requestId);
}
function path(id: string): string {
  if (!/^req_[0-9a-f]{32}$/.test(id)) { throw new Error('任务标识无效。'); }
  return '/v1/tasks/' + id;
}
export async function cardTask(id: string): Promise<CardTask> {
  const reply = JSON.parse(await apiRequest(path(id), http.RequestMethod.GET)) as TaskReply;
  return reply.task;
}
export async function runCard(id: string): Promise<CardTask> {
  const reply = JSON.parse(await apiRequest(path(id) + '/run', http.RequestMethod.POST, '{}')) as TaskReply;
  return reply.task;
}
export async function cancelCard(id: string): Promise<CardTask> {
  const reply = JSON.parse(await apiRequest(path(id) + '/cancel', http.RequestMethod.POST,
    JSON.stringify({ reason: '用户取消生成' }))) as TaskReply;
  return reply.task;
}
export async function cardWork(id: string): Promise<string> {
  const reply = JSON.parse(await apiRequest(path(id) + '/delivery', http.RequestMethod.GET)) as Delivery;
  if (!/^wrk_[0-9a-f]{32}$/.test(reply.workId)) { throw new Error('作品标识无效。'); }
  return reply.workId;
}
