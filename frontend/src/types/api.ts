export type QuestionType = 'qa' | 'fill_blank' | 'choice'
export type ParseStatus = 'uploaded' | 'parsing' | 'parsed' | 'chunked' | 'embedded' | 'failed' | 'pending_media'
export type GenerationStatus = 'idle' | 'generating' | 'paused' | 'completed' | 'failed'
export type GenerationTaskStatus = 'queued' | 'running' | 'paused' | 'completed' | 'failed' | 'cancelled'
export type ReviewStage = 'stage_1' | 'stage_2' | 'stage_3' | 'mastered'
export type AccuracyGroupBy = 'category' | 'type' | 'doc' | 'term'

export interface ApiEnvelope<T> {
  code: number
  message: string
  data: T | null
}

export interface PageParams {
  page?: number
  page_size?: number
}

export interface SourceRef {
  doc_name?: string | null
  doc_id?: string | number | null
  page?: number | null
  paragraph?: number | string | null
  chunk_index?: string | number | null
  excerpt?: string | null
  category?: string | null
  origin?: string | null
  qa_no?: string | number | null
  section?: string | null
}

export interface DocumentItem {
  id: string | number
  user_id?: number
  filename: string
  format?: string
  file_format?: string
  size_bytes?: number
  file_size?: number
  uploaded_at?: string
  upload_time?: string
  study_time?: string | null
  parse_status: ParseStatus | string
  generation_status: GenerationStatus | string
  generation_mode?: 'qa_extract' | 'llm' | string | null
  chunk_count?: number
  question_count?: number
  error_message?: string | null
  updated_at?: string | null
}

export interface DocumentStatus {
  id?: string | number
  doc_id?: string | number
  parse_status: ParseStatus | string
  generation_status: GenerationStatus | string
  generation_mode?: 'qa_extract' | 'llm' | string | null
  generation_mode_label?: string | null
  progress?: number
  question_count?: number
  error_message?: string | null
  hint?: string | null
  chunk_count?: number
}

export interface GenerationTask {
  id: string | number
  doc_id: string | number
  status: GenerationTaskStatus | string
  progress?: number
  total_chunks?: number
  processed_chunks?: number
  error_message?: string | null
  created_at?: string
  updated_at?: string
}

export interface QuestionItem {
  id: string | number
  user_id?: number
  doc_id: string | number
  chunk_id?: string | null
  type: QuestionType
  question_type?: QuestionType
  stem?: string
  question?: string
  options: string[] | null
  answer?: string | null
  reference_answer?: string | null
  analysis?: string | null
  source_ref?: SourceRef | null
  source_page?: number | null
  source_paragraph?: string | null
  knowledge_category?: string | null
  /** 复习侧栏主题（宝典目录 / 显式分类） */
  topic?: string | null
  mastered?: boolean
  is_active?: boolean
  created_at?: string
}

export type StudyTimePreset =
  | 'all'
  | 'today'
  | 'this_week'
  | 'last_week'
  | 'this_month'
  | 'last_month'
  | 'custom'
  | 'unset'

export interface PracticeSessionPayload {
  study_preset?: StudyTimePreset | string
  study_start?: string
  study_end?: string
  categories?: string[] | string
  doc_ids?: Array<string | number> | string
  types?: QuestionType[] | string
  type?: QuestionType | 'all' | ''
  limit?: number
  mastered?: boolean | null
  is_wrong?: boolean
  preview_only?: boolean
}

export interface PracticeSessionResult {
  total: number
  limit: number
  count?: number
  items: QuestionItem[]
}

export interface AnswerFeedbackDetail {
  correct_points?: string[]
  missing_points?: string[]
  inaccurate_points?: string[]
  suggestions?: string[]
}

export interface PlanProgressHint {
  plan_id?: number
  title?: string
  done?: number
  total?: number
  completion_rate?: number
}

export interface AnswerFeedback {
  answer_id?: string | number
  question_id?: string | number
  score: number
  is_correct?: boolean
  analysis?: string
  suggestions?: string | string[]
  feedback?: AnswerFeedbackDetail
  source_ref?: SourceRef | null
  source_name?: string
  source_locator?: string
  source_excerpt?: string
  wrong_item_id?: string | number | null
  plan_progress?: PlanProgressHint | null
}

export interface SubmitAnswerPayload {
  user_answer: string
  voice_input: boolean
}

export interface WrongItem {
  id: string | number
  user_id?: number
  question_id: string | number
  question?: QuestionItem | null
  wrong_count: number
  stage: ReviewStage | string
  next_review_at: string
  mastered: boolean
  last_wrong_at?: string | null
}

export interface TermCard {
  id: string | number
  user_id?: number
  name: string
  definition?: string
  explanation?: string
  source_ref?: SourceRef | null
  source_name?: string
  source_locator?: string
  created_at?: string
}

export interface WordCard {
  id: string | number
  user_id?: number
  word: string
  phonetic: string
  meaning: string
  explanation?: string
  audio_url?: string
  created_at?: string
}

export interface NewsArticle {
  id: string | number
  external_id?: string
  title: string
  summary?: string | null
  content?: string | null
  source_url: string
  original_url?: string | null
  cover_image_url?: string | null
  category?: string | null
  author?: string | null
  published_at: string
  fetched_at?: string
  is_read: boolean
  is_bookmarked: boolean
}

export interface NewsSyncStatus {
  enabled: boolean
  healthy: boolean
  last_success_at?: string | null
  last_attempt_at?: string | null
  last_error?: string | null
  consecutive_failures: number
  last_new_count: number
  next_run_at?: string | null
  interval_minutes: number
  feed_url?: string
}

export interface NewsListResult {
  items: NewsArticle[]
  total: number
  page: number
  page_size: number
  unread_count: number
  bookmarked_count: number
  sync: NewsSyncStatus
}

export interface NewsSyncResult {
  ok: boolean
  inserted: number
  skipped: number
  total?: number
  fetched_at?: string
  message?: string
}

export interface TtsResponse {
  audio_url: string
  cached?: boolean
}

export interface RetrievalChunk {
  chunk_id?: string | null
  chunk_index?: number | string | null
  doc_id?: string | number | null
  doc_name?: string | null
  page?: number | null
  paragraph?: number | string | null
  qa_no?: number | string | null
  stem?: string | null
  section?: string | null
  content: string
  highlight?: boolean
}

export interface RetrievalContext {
  doc_id: string | number
  doc_name?: string | null
  query?: string | null
  mode?: string | null
  section?: string | null
  qa_no?: number | string | null
  stem?: string | null
  chunks: RetrievalChunk[]
  content?: string | null
  target?: RetrievalChunk | null
  source_ref?: SourceRef | null
}

export interface AccuracyGroup {
  key: string
  total: number
  correct: number
  accuracy: number
}

export type StatsByDoc = AccuracyGroup
export type StatsByType = AccuracyGroup
export type StatsByTerm = AccuracyGroup

export interface AccuracyStats {
  groups: AccuracyGroup[]
}

export interface WeakPoint {
  key: string
  name?: string
  wrong_count: number
  total?: number
  accuracy?: number
}

export function questionStem(q: QuestionItem): string {
  return q.stem || q.question || ''
}

export function questionType(q: QuestionItem): QuestionType {
  return q.type || q.question_type || 'qa'
}

export function sourceName(ref: SourceRef | null | undefined, fallback = ''): string {
  return ref?.doc_name || fallback
}

export function sourceLocator(ref: SourceRef | null | undefined, fallback = ''): string {
  if (!ref) return fallback
  const parts: string[] = []
  if (ref.qa_no != null && String(ref.qa_no) !== '') parts.push('第 ' + ref.qa_no + ' 题')
  if (ref.section) parts.push(String(ref.section))
  // Handbook extracts are not paged; ignore legacy fake page/paragraph=1.
  if (ref.origin !== 'qa_extract') {
    if (ref.page != null) parts.push('第 ' + ref.page + ' 页')
    if (ref.paragraph != null) parts.push('第 ' + ref.paragraph + ' 段')
  }
  return parts.join(' / ') || fallback
}
