import http, { unwrap } from './http'
import type { ApiEnvelope, NewsArticle, NewsListResult, NewsSyncResult, NewsSyncStatus } from '@/types/api'

export interface NewsListParams {
  filter?: 'all' | 'unread' | 'bookmarked'
  keyword?: string
  page?: number
  page_size?: number
}

export async function listNews(params: NewsListParams = {}): Promise<NewsListResult> {
  const { data } = await http.get<ApiEnvelope<NewsListResult>>('/api/news', { params })
  const result = unwrap(data)
  return result ?? { items: [], total: 0, page: 1, page_size: 20, unread_count: 0, bookmarked_count: 0, sync: defaultSync() }
}

export async function getNews(id: string | number): Promise<NewsArticle | null> {
  const { data } = await http.get<ApiEnvelope<NewsArticle>>('/api/news/' + id)
  return unwrap(data)
}

export async function updateNews(
  id: string | number,
  payload: { is_read?: boolean; is_bookmarked?: boolean },
): Promise<NewsArticle | null> {
  const { data } = await http.patch<ApiEnvelope<NewsArticle>>('/api/news/' + id, payload)
  return unwrap(data)
}

export async function syncNews(): Promise<NewsSyncResult | null> {
  const { data } = await http.post<ApiEnvelope<NewsSyncResult>>('/api/news/sync')
  return unwrap(data)
}

export async function getNewsSyncStatus(): Promise<NewsSyncStatus> {
  const { data } = await http.get<ApiEnvelope<NewsSyncStatus>>('/api/news/sync/status')
  return unwrap(data) ?? defaultSync()
}

function defaultSync(): NewsSyncStatus {
  return {
    enabled: true,
    healthy: true,
    consecutive_failures: 0,
    last_new_count: 0,
    interval_minutes: 30,
  }
}
