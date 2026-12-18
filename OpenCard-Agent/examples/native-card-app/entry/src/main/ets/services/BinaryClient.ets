import http from '@ohos.net.http';
import cryptoFramework from '@ohos.security.cryptoFramework';
import { checkedApiBase } from './ApiConfig';
import { invalidateSession, onSessionInvalidated, session, sessionEpoch } from './AuthSession';

export interface BinaryReply { data: ArrayBuffer; sha256: string; }
export async function sha256(data: ArrayBuffer): Promise<string> {
  const md = cryptoFramework.createMd('SHA256');
  await md.update({ data: new Uint8Array(data) });
  const digest = await md.digest();
  let value = '';
  for (let n = 0; n < digest.data.length; n++) { value += digest.data[n].toString(16).padStart(2, '0'); }
  return value;
}
export async function binaryRequest(path: string, png: boolean, valid: () => boolean, hap: boolean = false): Promise<BinaryReply> {
  const epoch = sessionEpoch();
  const account = session();
  if (account === null || !valid()) { throw new Error('请重新打开作品。'); }
  const client = http.createHttp();
  let destroyed: boolean = false;
  const destroy = (): void => {
    if (!destroyed) { destroyed = true; client.destroy(); }
  };
  const unsubscribe = onSessionInvalidated(destroy);
  const limit = (png ? 5 : 10) * 1024 * 1024;
  try {
    const response = await client.request(checkedApiBase() + path, {
      method: http.RequestMethod.GET, header: { Authorization: 'Bearer ' + account.accessToken },
      expectDataType: http.HttpDataType.ARRAY_BUFFER, maxLimit: limit, usingCache: false,
      connectTimeout: 5000, readTimeout: 30000
    });
    if (epoch !== sessionEpoch() || !valid()) { throw new Error('登录或页面已变化，已丢弃下载。'); }
    if (response.responseCode === 401) { await invalidateSession(); throw new Error('登录已失效。'); }
    if (response.responseCode !== 200) {
      throw new Error(response.responseCode === 413 ? '文件超过下载上限。' : '作品文件不可用，请刷新或稍后重试。');
    }
    const headers = response.header as Record<string, string>;
    const normalized: Record<string, string> = {};
    Object.keys(headers).forEach((key: string) => { normalized[key.toLowerCase()] = String(headers[key]); });
    const raw = response.result;
    if (!(raw instanceof ArrayBuffer) || raw.byteLength === 0 || raw.byteLength > limit ||
      normalized['content-type']?.split(';')[0] !== (png ? 'image/png' : hap ? 'application/octet-stream' : 'application/zip') ||
      Number(normalized['content-length']) !== raw.byteLength ||
      !/^[a-f0-9]{64}$/.test(normalized['x-content-sha256'] ?? '')) {
      throw new Error('文件长度或类型校验失败。');
    }
    const hash = await sha256(raw);
    if (hash !== normalized['x-content-sha256']) { throw new Error('文件完整性校验失败。'); }
    if (epoch !== sessionEpoch() || !valid()) { throw new Error('登录或页面已变化，已丢弃下载。'); }
    return { data: raw, sha256: hash };
  } finally { unsubscribe(); destroy(); }
}
