import http from '@ohos.net.http';
import { checkedApiBase } from './ApiConfig';
import { invalidateSession, session, sessionEpoch } from './AuthSession';

interface FailureDetail { code?: string; message?: string; }
interface FailureReply { error?: FailureDetail; }

export async function apiRequest(
  path: string, method: http.RequestMethod, data: string = '',
  authenticated: boolean = true, idempotencyKey: string = ''
): Promise<string> {
  const start = sessionEpoch();
  const account = session();
  if (authenticated && account === null) { throw new Error('请先登录。'); }
  const headers: Record<string, string> = { 'Content-Type': 'application/json' };
  if (authenticated && account !== null) { headers['Authorization'] = 'Bearer ' + account.accessToken; }
  if (idempotencyKey.length > 0) { headers['Idempotency-Key'] = idempotencyKey; }
  const client = http.createHttp();
  try {
    const response = await client.request(checkedApiBase() + path, {
      method, header: headers, extraData: data,
      expectDataType: http.HttpDataType.STRING, connectTimeout: 5000,
      readTimeout: path.endsWith('/run') ? 155000 : 15000, maxLimit: 262144
    });
    if (start !== sessionEpoch()) { throw new Error('登录状态已变化，已忽略旧请求。'); }
    if (response.responseCode === 401 && authenticated) {
      await invalidateSession();
      throw new Error('登录已失效，请重新登录。');
    }
    const text = typeof response.result === 'string' ? response.result : '';
    if (response.responseCode < 200 || response.responseCode >= 300) {
      const failure = JSON.parse(text) as FailureReply;
      throw new Error(failure.error?.message ?? '请求未完成，请稍后重试。');
    }
    return text;
  } finally { client.destroy(); }
}
