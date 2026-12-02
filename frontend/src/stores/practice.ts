import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { createPracticeSession, deleteQuestion, listQuestions, submitAnswer } from '@/api/practice'
import { getRetrievalContext, type RetrievalQuery } from '@/api/retrieval'
import {
  type PracticeSessionPayload,
  type RetrievalContext,
  type AnswerFeedback,
  type QuestionItem,
  type QuestionType,
} from '@/types/api'

export const usePracticeStore = defineStore('practice', () => {
  const questions = ref<QuestionItem[]>([])
  const currentIndex = ref(0)
  const answer = ref('')
  const voiceInput = ref(false)
  const feedback = ref<AnswerFeedback | null>(null)
  const loading = ref(false)
  const error = ref('')
  const context = ref<RetrievalContext | null>(null)
  const contextLoading = ref(false)
  const matchedTotal = ref(0)

  const current = (): QuestionItem | null => questions.value[currentIndex.value] ?? null
  const progress = computed(() => ({
    current: questions.value.length ? currentIndex.value + 1 : 0,
    total: questions.value.length,
  }))

  async function load(docIds: string, type: QuestionType | '', limit = 10) {
    loading.value = true
    error.value = ''
    try {
      questions.value = await listQuestions({ doc_ids: docIds, type, page_size: limit })
      matchedTotal.value = questions.value.length
      currentIndex.value = 0
      resetAnswer()
    } catch (e) {
      questions.value = []
      matchedTotal.value = 0
      error.value = e instanceof Error ? e.message : '加载题目失败'
    } finally {
      loading.value = false
    }
  }

  async function loadSession(payload: PracticeSessionPayload) {
    loading.value = true
    error.value = ''
    try {
      const result = await createPracticeSession(payload)
      questions.value = result.items || []
      matchedTotal.value = result.total
      currentIndex.value = 0
      resetAnswer()
      if (!questions.value.length) error.value = '没有符合条件的题目'
    } catch (e) {
      questions.value = []
      matchedTotal.value = 0
      error.value = e instanceof Error ? e.message : '抽题失败'
    } finally {
      loading.value = false
    }
  }

  async function previewSession(payload: PracticeSessionPayload): Promise<number> {
    const result = await createPracticeSession({ ...payload, preview_only: true })
    matchedTotal.value = result.total
    return result.total
  }

  function resetAnswer() {
    answer.value = ''
    voiceInput.value = false
    feedback.value = null
    context.value = null
  }

  function select(index: number) {
    if (index < 0 || index >= questions.value.length) return
    currentIndex.value = index
    resetAnswer()
  }

  async function submit() {
    const q = current()
    if (!q || !answer.value.trim()) return null
    loading.value = true
    error.value = ''
    try {
      feedback.value = await submitAnswer(q.id, {
        user_answer: answer.value.trim(),
        voice_input: voiceInput.value,
      })
      return feedback.value
    } catch (e) {
      error.value = e instanceof Error ? e.message : '提交失败'
      return null
    } finally {
      loading.value = false
    }
  }

  async function remove(id: string | number) {
    loading.value = true
    error.value = ''
    try {
      await deleteQuestion(id)
      const index = questions.value.findIndex(item => item.id === id)
      if (index >= 0) questions.value.splice(index, 1)
      if (!questions.value.length) {
        currentIndex.value = 0
        resetAnswer()
      } else if (currentIndex.value >= questions.value.length) {
        currentIndex.value = questions.value.length - 1
        resetAnswer()
      }
    } catch (e) {
      error.value = e instanceof Error ? e.message : '删除题目失败'
    } finally {
      loading.value = false
    }
  }

  async function openSource(params: RetrievalQuery = {}) {
    const q = current()
    if (!q) return
    contextLoading.value = true
    error.value = ''
    try {
      const ref = feedback.value?.source_ref ?? q.source_ref ?? null
      const stem = (params.stem || q.stem || q.question || '').trim()
      const qaNo = params.qa_no ?? ref?.qa_no
      const isHandbook = ref?.origin === 'qa_extract' || qaNo != null
      // Always locate by stem/qa_no for handbook Q&A; never send stale chunk row ids.
      const query: RetrievalQuery = {
        stem: stem || undefined,
        qa_no: qaNo ?? undefined,
        excerpt: params.excerpt ?? ref?.excerpt ?? (stem || undefined),
        context_radius: params.context_radius ?? 1,
      }
      if (!isHandbook) {
        query.page = params.page ?? ref?.page ?? undefined
        query.paragraph = params.paragraph ?? ref?.paragraph ?? undefined
        query.chunk_index = params.chunk_index ?? ref?.chunk_index ?? undefined
      }
      const remote = await getRetrievalContext(q.doc_id, query)
      const answer = (q.answer || q.reference_answer || feedback.value?.source_excerpt || '').trim()
      // Guarantee the drawer always shows the Q&A body, even if locate falls back.
      if (remote?.chunks?.length && remote.mode === 'qa') {
        context.value = remote
      } else if (stem || answer) {
        context.value = {
          doc_id: q.doc_id,
          doc_name: ref?.doc_name || remote?.doc_name || undefined,
          mode: 'qa_local',
          section: ref?.section || remote?.section || undefined,
          qa_no: qaNo ?? remote?.qa_no ?? undefined,
          stem,
          chunks: [
            {
              qa_no: qaNo ?? undefined,
              section: ref?.section || undefined,
              stem,
              highlight: true,
              doc_name: ref?.doc_name || undefined,
              content: [
                qaNo != null ? `**${qaNo}. ${stem}**` : `**${stem}**`,
                answer ? `答：${answer}` : '',
              ].filter(Boolean).join('\n'),
            },
            ...(remote?.chunks || []).filter(c => !c.highlight).slice(0, 2),
          ],
          content: answer,
        }
      } else {
        context.value = remote
      }
    } catch (e) {
      error.value = e instanceof Error ? e.message : '原文加载失败'
    } finally {
      contextLoading.value = false
    }
  }

  function closeSource() {
    context.value = null
  }

  return {
    questions,
    currentIndex,
    answer,
    voiceInput,
    feedback,
    loading,
    error,
    context,
    contextLoading,
    matchedTotal,
    progress,
    current,
    load,
    loadSession,
    previewSession,
    select,
    submit,
    remove,
    openSource,
    closeSource,
  }
})
