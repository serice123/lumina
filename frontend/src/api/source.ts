import http, { downloadUrl, unwrap } from './http'
import type { ApiEnvelope, RetrievalContext } from '@/types/api'

export interface RetrievalQuery {
  page?: number
  paragraph?: number | string
  chunk_index?: string | number
  context_radius?: number
  stem?: string
  qa_no?: string | number
  excerpt?: string
  q?: string
}

export async function getRetrievalContext(docId: string | number, params: RetrievalQuery = {}): Promise<RetrievalContext | null> {
  const cleaned: Record<string, string | number> = {}
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === '') continue
    cleaned[key] = value as string | number
  }
  const { data } = await http.get<ApiEnvelope<RetrievalContext>>('/api/source/' + docId, { params: cleaned })
  return unwrap(data)
}

export function retrievalUrl(docId: string | number, params: RetrievalQuery = {}): string {
  return downloadUrl('/api/source/' + docId + (Object.keys(params).length ? '?' + new URLSearchParams(params as Record<string, string>).toString() : ''))
}
