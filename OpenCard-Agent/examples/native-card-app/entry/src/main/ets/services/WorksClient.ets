import http from '@ohos.net.http';
import { apiRequest } from './ApiClient';
import { ReadingCard } from '../model/ReadingCard';
import { TrendCard } from '../model/TrendCard';
import { MobileFace } from '../model/MobileFace';

export interface WorkSummary {
  workId: string; title: string; descriptionSummary: string; createdAt: string;
  sizes: string[]; buildStatus: string; previewKind: string;
}
export interface WorkPage {
  items: WorkSummary[]; nextCursor: string | null; hasNewWorks: boolean;
  syncStatus: WorkSync;
}
export interface WorkSync { state: string; pending: number; errors: number; }
export interface SourceBundle { status: string; bytes?: number; sha256?: string; code?: string; }
export interface WorkDetail {
  workId: string; title: string; description: string | null; descriptionSource: string;
  createdAt: string; sizes: string[]; buildStatus: string; sourceBundle: SourceBundle; hapBundle?: SourceBundle;
}
export interface CaptureInfo {
  previewId: string; widthVp: number; heightVp: number; renderStatus: string; visualStatus: string;
}
export interface WorkPreviewData {
  kind: string; size: string; resourceStatus: string; card?: ReadingCard; trend?: TrendCard; face?: MobileFace; items?: CaptureInfo[];
}
export function workTime(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}
export function workPath(workId: string): string {
  if (!/^wrk_[0-9a-f]{32}$/.test(workId)) { throw new Error('作品地址无效。'); }
  return '/v1/works/' + workId;
}
export async function worksPage(query: string, cursor: string | null): Promise<WorkPage> {
  const path = '/v1/me/works?limit=20&q=' + encodeURIComponent(query.trim()) +
    (cursor === null ? '' : '&cursor=' + encodeURIComponent(cursor));
  return JSON.parse(await apiRequest(path, http.RequestMethod.GET)) as WorkPage;
}
export async function workDetail(workId: string): Promise<WorkDetail> {
  return JSON.parse(await apiRequest(workPath(workId), http.RequestMethod.GET)) as WorkDetail;
}
export async function workPreview(workId: string, size: string): Promise<WorkPreviewData> {
  return JSON.parse(await apiRequest(workPath(workId) + '/previews?size=' + encodeURIComponent(size),
    http.RequestMethod.GET)) as WorkPreviewData;
}

// Waiting requests do not touch the network after their page/session becomes stale.
let previewActive: number = 0;
let previewWaiters: (() => void)[] = [];
export async function previewSlot(valid: () => boolean): Promise<() => void> {
  if (previewActive >= 2) { await new Promise<void>((resolve) => { previewWaiters.push(resolve); }); }
  else { previewActive++; }
  if (!valid()) { releasePreview(); throw new Error('预览请求已过期。'); }
  let released: boolean = false;
  return () => { if (!released) { released = true; releasePreview(); } };
}
function releasePreview(): void {
  const next = previewWaiters.shift();
  if (next !== undefined) { next(); } else { previewActive--; }
}
