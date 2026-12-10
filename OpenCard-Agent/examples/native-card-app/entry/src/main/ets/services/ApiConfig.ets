// Debug transport uses HDC rport tcp:8812 tcp:8812. Before a release build set
// RELEASE_BUILD=true and API_BASE_URL to the deployed HTTPS service.
export const RELEASE_BUILD: boolean = false;
export const API_BASE_URL: string = 'http://127.0.0.1:8812';

export function checkedApiBase(): string {
  if (RELEASE_BUILD && (!API_BASE_URL.startsWith('https://') ||
    /localhost|127\.0\.0\.1|\[::1\]/.test(API_BASE_URL))) {
    throw new Error('发布版本需要配置 HTTPS 服务地址。');
  }
  if (!API_BASE_URL.startsWith('https://') && API_BASE_URL !== 'http://127.0.0.1:8812') {
    throw new Error('调试 HTTP 仅允许使用本机转发地址。');
  }
  return API_BASE_URL;
}
