import http from '@ohos.net.http';
import { apiRequest } from './ApiClient';
import { workPath } from './WorksClient';

export interface Revision {
  workId: string | null; requestId: string; parent: string | null; version: number;
  description: string; state: string; updatedAt: string;
}
export interface HistoryPage { current: string; items: Revision[]; next: number | null; }
export interface Comparison {
  before: string | null; after: string | null; layoutChanges: string[]; sourceChanged: boolean;
}
export interface ReportItem { category: string; description: string; size: string; }
export interface Reports { items: ReportItem[]; total: number; }
interface Created { requestId: string; }
interface Result { task: RunState; }
interface RunState { state: string; }

export async function versions(id: string, cursor: number | null): Promise<HistoryPage> {
  const path = workPath(id) + '/versions' + (cursor === null ? '' : '?before=' + cursor);
  return JSON.parse(await apiRequest(path, http.RequestMethod.GET)) as HistoryPage;
}
export async function compare(id: string, other: string): Promise<Comparison> {
  workPath(other);
  return JSON.parse(await apiRequest(workPath(id) + '/compare/' + other, http.RequestMethod.GET)) as Comparison;
}
export async function modify(id: string, description: string, key: string): Promise<string> {
  const reply = await apiRequest(workPath(id) + '/versions', http.RequestMethod.POST,
    JSON.stringify({ description }), true, key);
  return (JSON.parse(reply) as Created).requestId;
}
export async function runVersion(requestId: string): Promise<string> {
  if (!/^req_[0-9a-f]{32}$/.test(requestId)) { throw new Error('版本标识无效。'); }
  const raw = await apiRequest('/v1/tasks/' + requestId + '/run', http.RequestMethod.POST, '{}');
  return (JSON.parse(raw) as Result).task.state;
}
export async function feedbackList(id: string): Promise<Reports> {
  return JSON.parse(await apiRequest(workPath(id) + '/feedback', http.RequestMethod.GET)) as Reports;
}
export async function sendFeedback(id: string, item: ReportItem): Promise<void> {
  await apiRequest(workPath(id) + '/feedback', http.RequestMethod.POST, JSON.stringify(item));
}
