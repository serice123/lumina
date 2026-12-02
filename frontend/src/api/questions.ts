import http, { unwrap } from './http'
import type {
  ApiEnvelope,
  AnswerFeedback,
  PracticeSessionPayload,
  PracticeSessionResult,
  QuestionItem,
  QuestionType,
  SubmitAnswerPayload,
  PageParams,
} from '@/types/api'

export interface QuestionListParams extends PageParams {
  type?: QuestionType | 'all' | ''
  doc_ids?: string
  doc_id?: string | number
  categories?: string
  category?: string
  mastered?: boolean | null
  study_preset?: string
  study_start?: string
  study_end?: string
  difficulty?: string | number
  is_wrong?: boolean
  keyword?: string
  limit?: number
}

export interface QuestionListResult {
  items: QuestionItem[]
  total: number
}

function pickList(payload: QuestionItem[] | { items?: QuestionItem[]; total?: number } | null): QuestionListResult {
  if (Array.isArray(payload)) return { items: payload, total: payload.length }
  return { items: payload?.items ?? [], total: payload?.total ?? payload?.items?.length ?? 0 }
}

export async function listQuestions(params: QuestionListParams = {}): Promise<QuestionItem[]> {
  const result = await listQuestionsPaged(params)
  return result.items
}

export async function listQuestionsPaged(params: QuestionListParams = {}): Promise<QuestionListResult> {
  const { data } = await http.get<ApiEnvelope<QuestionItem[] | { items?: QuestionItem[]; total?: number }>>(
    '/api/questions',
    { params },
  )
  return pickList(unwrap(data))
}

export async function listKnowledgeCategories(): Promise<string[]> {
  const { data } = await http.get<ApiEnvelope<{ items?: string[]; used?: string[] }>>('/api/knowledge-categories')
  const payload = unwrap(data)
  return payload?.items ?? payload?.used ?? []
}

export interface QuestionTopic {
  name: string
  count: number
  /** section=试卷章节；category=知识分类；uncategorized=未分类 */
  kind?: 'section' | 'category' | 'uncategorized'
}

export async function listQuestionTopics(params: {
  doc_id?: string | number | null
  type?: QuestionType | 'all' | ''
  mastered?: boolean | null
} = {}): Promise<{ items: QuestionTopic[]; total: number }> {
  const { data } = await http.get<ApiEnvelope<{ items?: QuestionTopic[]; total?: number }>>(
    '/api/questions/topics',
    {
      params: {
        doc_id: params.doc_id || undefined,
        type: params.type && params.type !== 'all' ? params.type : undefined,
        mastered: params.mastered ?? undefined,
      },
    },
  )
  const payload = unwrap(data)
  return { items: payload?.items ?? [], total: payload?.total ?? 0 }
}

export async function backfillQuestionTopics(onlyEmpty = true): Promise<{ updated: number; skipped: number; total: number }> {
  const { data } = await http.post<ApiEnvelope<{ updated?: number; skipped?: number; total?: number }>>(
    '/api/questions/topics/backfill',
    null,
    { params: { only_empty: onlyEmpty } },
  )
  const payload = unwrap(data)
  return {
    updated: payload?.updated ?? 0,
    skipped: payload?.skipped ?? 0,
    total: payload?.total ?? 0,
  }
}

export async function createPracticeSession(payload: PracticeSessionPayload): Promise<PracticeSessionResult> {
  const { data } = await http.post<ApiEnvelope<PracticeSessionResult>>('/api/practice/session', payload)
  const result = unwrap(data)
  if (!result) throw new Error('抽题结果为空')
  return result
}

export async function getQuestion(id: string | number): Promise<QuestionItem | null> {
  const { data } = await http.get<ApiEnvelope<QuestionItem>>('/api/questions/' + id)
  return unwrap(data)
}

export async function createQuestion(payload: Partial<QuestionItem>): Promise<QuestionItem | null> {
  const { data } = await http.post<ApiEnvelope<QuestionItem>>('/api/questions', payload)
  return unwrap(data)
}

export async function updateQuestion(id: string | number, payload: Partial<QuestionItem>): Promise<QuestionItem | null> {
  const { data } = await http.put<ApiEnvelope<QuestionItem>>('/api/questions/' + id, payload)
  return unwrap(data)
}

export async function deleteQuestion(id: string | number): Promise<void> {
  await http.delete('/api/questions/' + id)
}

export async function submitAnswer(id: string | number, payload: SubmitAnswerPayload): Promise<AnswerFeedback> {
  const { data } = await http.post<ApiEnvelope<AnswerFeedback>>('/api/questions/' + id + '/answer', payload)
  const feedback = unwrap(data)
  if (!feedback) throw new Error('评分结果为空')
  return feedback
}
