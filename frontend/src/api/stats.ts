import http, { unwrap } from './http'
import type { AccuracyGroupBy, AccuracyStats, ApiEnvelope, WeakPoint } from '@/types/api'

export interface AccuracyQuery {
  group_by: AccuracyGroupBy
  doc_id?: string | number
  start_date?: string
  end_date?: string
}

export interface OverviewStats {
  total_answers: number
  average_score: number
  accuracy: number
}

function pickGroups(payload: AccuracyStats | { groups?: AccuracyStats['groups'] } | null): AccuracyStats {
  if (Array.isArray(payload?.groups)) return payload as AccuracyStats
  if (payload && 'groups' in payload && Array.isArray(payload.groups)) return { groups: payload.groups }
  return { groups: [] }
}

export async function getAccuracy(params: AccuracyQuery): Promise<AccuracyStats> {
  const { data } = await http.get<ApiEnvelope<AccuracyStats | { groups?: AccuracyStats['groups'] }>>('/api/stats/accuracy', { params })
  return pickGroups(unwrap(data))
}

export async function getWeakPoints(topN = 10): Promise<WeakPoint[]> {
  const { data } = await http.get<ApiEnvelope<WeakPoint[] | { items?: WeakPoint[] }>>('/api/stats/weak-points', {
    params: { top_n: topN },
  })
  const payload = unwrap(data)
  if (Array.isArray(payload)) return payload
  return payload?.items ?? []
}

export async function getOverview(): Promise<OverviewStats | null> {
  const stats = await getAccuracy({ group_by: 'type' })
  const total = stats.groups.reduce((sum, group) => sum + group.total, 0)
  const correct = stats.groups.reduce((sum, group) => sum + group.correct, 0)
  return {
    total_answers: total,
    average_score: total ? Math.round((correct * 100) / total) : 0,
    accuracy: total ? correct / total : 0,
  }
}
