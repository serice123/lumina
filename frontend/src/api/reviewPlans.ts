import http, { unwrap } from './http'
import type { ApiEnvelope } from '@/types/api'

export type PlanStatus = 'pending' | 'active' | 'completed' | 'abandoned'
export type PlanItemStatus = 'pending' | 'done' | 'skipped'
export type PlanItemType = 'quiz' | 'wrong_question' | 'term_review'

export interface ReviewPlanItem {
  id: number
  plan_id: number
  item_type: PlanItemType | string
  target_id: number
  title: string
  knowledge_category?: string | null
  estimated_minutes: number
  sort_order: number
  status: PlanItemStatus | string
  doc_id?: number | null
  extra?: string | null
}

export interface ReviewPlan {
  id: number
  plan_date: string
  plan_type: string
  status: PlanStatus | string
  generated_by: string
  strategy_key: string
  title: string
  focus_label: string
  created_at?: string | null
  activated_at?: string | null
  completed_at?: string | null
  item_count: number
  total_minutes: number
  categories: string[]
  progress: {
    done: number
    skipped: number
    pending: number
    total: number
    completion_rate: number
  }
  items: ReviewPlanItem[]
}

export interface TodayPlansPayload {
  active: ReviewPlan | null
  candidates: ReviewPlan[]
  plan_date: string
}

export async function fetchTodayPlans(): Promise<TodayPlansPayload> {
  const { data } = await http.get<ApiEnvelope<TodayPlansPayload>>('/api/review-plans/today')
  return unwrap(data) || { active: null, candidates: [], plan_date: '' }
}

export interface ThemeProgress {
  category: string
  done: number
  total: number
  skipped?: number
}

export interface PlanOverview {
  plan_date: string
  today_completed: ReviewPlan[]
  today_cancelled: ReviewPlan[]
  recent: ReviewPlan[]
  themes: ThemeProgress[]
}

export async function fetchPlanHistory(limit = 14): Promise<ReviewPlan[]> {
  const { data } = await http.get<ApiEnvelope<ReviewPlan[]>>('/api/review-plans/history', { params: { limit } })
  return unwrap(data) || []
}

export async function fetchPlanOverview(limit = 20): Promise<PlanOverview> {
  const { data } = await http.get<ApiEnvelope<PlanOverview>>('/api/review-plans/overview', { params: { limit } })
  return unwrap(data) || {
    plan_date: '',
    today_completed: [],
    today_cancelled: [],
    recent: [],
    themes: [],
  }
}

export async function generateReviewPlans(): Promise<ReviewPlan[]> {
  const { data } = await http.post<ApiEnvelope<ReviewPlan[]>>('/api/review-plans/generate')
  const rows = unwrap(data)
  if (!rows?.length) throw new Error('暂无足够数据生成方案')
  return rows
}

export async function activateReviewPlan(planId: number): Promise<ReviewPlan> {
  const { data } = await http.post<ApiEnvelope<ReviewPlan>>(`/api/review-plans/${planId}/activate`)
  const row = unwrap(data)
  if (!row) throw new Error('激活失败')
  return row
}

export async function cancelReviewPlan(planId: number): Promise<ReviewPlan> {
  const { data } = await http.post<ApiEnvelope<ReviewPlan>>(`/api/review-plans/${planId}/cancel`)
  const row = unwrap(data)
  if (!row) throw new Error('取消失败')
  return row
}

export async function deleteReviewPlan(planId: number): Promise<void> {
  await http.delete(`/api/review-plans/${planId}`)
}

export async function updatePlanItemStatus(itemId: number, status: PlanItemStatus): Promise<ReviewPlan> {
  const { data } = await http.patch<ApiEnvelope<ReviewPlan>>(`/api/review-plans/items/${itemId}`, { status })
  const row = unwrap(data)
  if (!row) throw new Error('更新失败')
  return row
}

export async function removePlanItem(itemId: number): Promise<ReviewPlan> {
  const { data } = await http.delete<ApiEnvelope<ReviewPlan>>(`/api/review-plans/items/${itemId}`)
  const row = unwrap(data)
  if (!row) throw new Error('移除失败')
  return row
}
