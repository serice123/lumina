import http, { unwrap } from './http'
import type { ApiEnvelope, PageParams, WrongItem } from '@/types/api'

export interface WrongListParams extends PageParams {
  mastered?: boolean
  due_only?: boolean
}

function pickList(payload: WrongItem[] | { items?: WrongItem[] } | null): WrongItem[] {
  if (Array.isArray(payload)) return payload
  return payload?.items ?? []
}

export async function addWrongItem(questionId: string | number): Promise<WrongItem | null> {
  const { data } = await http.post<ApiEnvelope<WrongItem>>('/api/wrong', { question_id: questionId })
  return unwrap(data)
}

export async function listWrongItems(params: WrongListParams = {}): Promise<WrongItem[]> {
  const { data } = await http.get<ApiEnvelope<WrongItem[] | { items?: WrongItem[] }>>('/api/wrong', { params })
  return pickList(unwrap(data))
}

export async function getWrongItem(id: string | number): Promise<WrongItem | null> {
  const { data } = await http.get<ApiEnvelope<WrongItem>>('/api/wrong/' + id)
  return unwrap(data)
}

export async function markMastered(id: string | number): Promise<WrongItem | null> {
  const { data } = await http.post<ApiEnvelope<WrongItem>>('/api/wrong/' + id + '/master')
  return unwrap(data)
}

export async function removeWrongItem(id: string | number): Promise<void> {
  await http.delete('/api/wrong/' + id)
}
