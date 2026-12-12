import http from '@ohos.net.http';
import util from '@ohos.util';
import { TrendCard, validTrend } from '../model/TrendCard';
import { apiRequest } from './ApiClient';
import { onSessionInvalidated, sessionEpoch } from './AuthSession';

interface TrendTask { requestId: string; state: string; }
interface TrendTaskReply { task: TrendTask; }
interface TrendReply { card: TrendCard; }
interface TrendPending { epoch: number; description: string; key: string; requestId: string; }
let pending: TrendPending | null = null;
onSessionInvalidated(() => { pending = null; });

export async function generateTrend(description: string): Promise<TrendCard> {
  const epoch = sessionEpoch();
  if (pending === null || pending.epoch !== epoch || pending.description !== description) {
    pending = { epoch, description, key: util.generateRandomUUID(), requestId: '' };
  }
  const request = pending;
  if (request.requestId.length === 0) {
    const submitted = JSON.parse(await apiRequest('/v1/trend-tasks', http.RequestMethod.POST,
      JSON.stringify({ description }), true, request.key)) as TrendTaskReply;
    if (!/^req_[0-9a-f]{32}$/.test(submitted.task.requestId)) { throw new Error('任务标识不正确。'); }
    request.requestId = submitted.task.requestId;
  }
  const path = '/v1/tasks/' + request.requestId;
  const result = JSON.parse(await apiRequest(path + '/run', http.RequestMethod.POST, '{}')) as TrendTaskReply;
  if (result.task.state !== 'COMPLETED') {
    throw new Error('生成任务状态：' + result.task.state + '。可在我的空间查看；再次点击不会重复创建任务。');
  }
  const reply = JSON.parse(await apiRequest(path + '/trend-preview', http.RequestMethod.GET)) as TrendReply;
  if (!validTrend(reply.card)) { throw new Error('生成结果暂不适合当前折线卡，原任务已保留。'); }
  if (epoch !== sessionEpoch()) { throw new Error('登录状态已变化。'); }
  pending = null;
  return reply.card;
}
