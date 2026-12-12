import http from '@ohos.net.http';
import util from '@ohos.util';
import { ReadingCard } from '../model/ReadingCard';
import { apiRequest } from './ApiClient';
import { onSessionInvalidated, sessionEpoch } from './AuthSession';

interface TaskStatus { requestId: string; state: string; }
interface TaskReply { ownerUserId: string; task: TaskStatus; }
interface PreviewReply { requestId: string; card: ReadingCard; }
interface PendingRequest { epoch: number; description: string; key: string; requestId: string; }
let pending: PendingRequest | null = null;
onSessionInvalidated(() => { pending = null; });

export async function generateReadingCard(description: string): Promise<ReadingCard> {
  const epoch = sessionEpoch();
  if (pending === null || pending.epoch !== epoch || pending.description !== description) {
    pending = { epoch, description, key: util.generateRandomUUID(), requestId: '' };
  }
  const request = pending;
  if (request.requestId.length === 0) {
    const raw = await apiRequest('/v1/tasks', http.RequestMethod.POST,
      JSON.stringify({ description }), true, request.key);
    request.requestId = (JSON.parse(raw) as TaskReply).task.requestId;
    if (!/^req_[0-9a-f]{32}$/.test(request.requestId)) { throw new Error('任务标识不正确。'); }
  }
  const path = '/v1/tasks/' + request.requestId;
  const run = JSON.parse(await apiRequest(path + '/run', http.RequestMethod.POST, '{}')) as TaskReply;
  if (run.task.state !== 'COMPLETED') {
    throw new Error('任务尚未完成。再次点击会读取原任务；如需重新生成，请修改需求。');
  }
  const reply = JSON.parse(await apiRequest(path + '/reading-preview', http.RequestMethod.GET)) as PreviewReply;
  const card = reply.card;
  if (!card || typeof card.title !== 'string' || card.title.trim().length === 0 ||
    card.title.length > 24 || !Number.isInteger(card.completed) || !Number.isInteger(card.total) ||
    card.completed < 0 || card.total < 1 || card.completed > card.total || card.total > 999999) {
    throw new Error('生成结果缺少有效的书名或页数。');
  }
  if (epoch !== sessionEpoch()) { throw new Error('登录状态已变化。'); }
  pending = null;
  return card;
}
