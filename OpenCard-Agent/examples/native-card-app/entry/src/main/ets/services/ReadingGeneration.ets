import http from '@ohos.net.http';
import { ReadingCard } from '../model/ReadingCard';

const PREVIEW_URL: string = 'http://127.0.0.1:8812/v1/reading-preview';

interface PreviewReply {
  card?: ReadingCard;
  message?: string;
}

export async function generateReadingCard(description: string): Promise<ReadingCard> {
  const client = http.createHttp();
  try {
    let response: http.HttpResponse;
    try {
      response = await client.request(PREVIEW_URL, {
        method: http.RequestMethod.POST,
        header: { 'Content-Type': 'application/json' },
        extraData: JSON.stringify({ description }),
        expectDataType: http.HttpDataType.STRING,
        connectTimeout: 5000,
        readTimeout: 155000,
        maxLimit: 16384
      });
    } catch {
      throw new Error('连接生成服务失败或超时，请检查 Mac 端服务。');
    }
    if (typeof response.result !== 'string') {
      throw new Error('生成服务返回了无法读取的结果。');
    }
    const reply = JSON.parse(response.result) as PreviewReply | null;
    if (reply === null || typeof reply !== 'object') {
      throw new Error('生成服务返回了无法读取的结果。');
    }
    if (response.responseCode !== http.ResponseCode.OK) {
      throw new Error(typeof reply.message === 'string' ? reply.message : '生成服务未能完成请求。');
    }
    const card = reply.card;
    if (!card || typeof card.title !== 'string' || card.title.trim().length === 0 ||
      card.title.length > 24 || !Number.isInteger(card.completed) || !Number.isInteger(card.total) ||
      card.completed < 0 || card.total < 1 || card.completed > card.total || card.total > 999999) {
      throw new Error('生成结果缺少有效的书名或页数。');
    }
    return card;
  } finally {
    client.destroy();
  }
}
