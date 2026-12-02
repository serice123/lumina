<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch, type ComponentPublicInstance } from 'vue'
import { storeToRefs } from 'pinia'
import { useRoute, useRouter } from 'vue-router'
import {
  NAlert, NButton, NCheckbox, NCheckboxGroup, NDatePicker, NInput,
  NInputNumber, NRadio, NRadioGroup, NSelect, NSpace, NSpin, useMessage,
} from 'naive-ui'
import { addWrongItem } from '@/api/wrong'
import { usePracticeStore } from '@/stores/practice'
import { useDocumentsStore } from '@/stores/documents'
import {
  EmptyState, PracticeFeedback, QuestionStemBar, SourceDock, StatusIndicator,
  type SourceChunk,
} from '@/components'
import {
  questionStem, questionType, sourceLocator, sourceName,
  type DocumentItem, type QuestionType, type RetrievalChunk, type StudyTimePreset,
} from '@/types/api'

interface SpeechResultEvent {
  results: ArrayLike<ArrayLike<{ transcript: string }>>
}
interface SpeechRecognitionLike {
  lang: string
  continuous: boolean
  interimResults: boolean
  onresult: ((event: SpeechResultEvent) => void) | null
  onerror: (() => void) | null
  onend: (() => void) | null
  start: () => void
  stop: () => void
}
type SpeechRecognitionCtor = new () => SpeechRecognitionLike

const message = useMessage()
const route = useRoute()
const router = useRouter()
const store = usePracticeStore()
const documentsStore = useDocumentsStore()
const { items: documents } = storeToRefs(documentsStore)
const phase = ref<'setup' | 'practice'>('setup')

const studyPreset = ref<StudyTimePreset>('all')
const customRange = ref<[number, number] | null>(null)
const selectedDocIds = ref<string[]>([])
const selectedTypes = ref<QuestionType[]>(['qa', 'fill_blank', 'choice'])
const wrongOnly = ref(false)
const limit = ref(10)
const previewTotal = ref(0)
const previewing = ref(false)
const previewLive = ref('')

const listening = ref(false)
const Recognition = (window as unknown as { webkitSpeechRecognition?: SpeechRecognitionCtor; SpeechRecognition?: SpeechRecognitionCtor }).webkitSpeechRecognition
  || (window as unknown as { SpeechRecognition?: SpeechRecognitionCtor }).SpeechRecognition
const speechSupported = typeof Recognition !== 'undefined'
let recognition: SpeechRecognitionLike | null = null

const question = computed(() => store.current())
const typeLabel = computed(() => question.value ? ({ qa: '问答', fill_blank: '填空', choice: '选择' }[questionType(question.value)] || '问答') : '问答')
const sourceRef = computed(() => store.feedback?.source_ref ?? question.value?.source_ref ?? null)
const contextChunks = computed<RetrievalChunk[]>(() => store.context?.chunks ?? [])
const showContext = computed({
  get: () => Boolean(store.context),
  set: (value: boolean) => { if (!value) store.closeSource() },
})

const studyOptions = [
  { label: '不限时间', value: 'all' },
  { label: '今天', value: 'today' },
  { label: '本周', value: 'this_week' },
  { label: '上周', value: 'last_week' },
  { label: '本月', value: 'this_month' },
  { label: '上月', value: 'last_month' },
  { label: '自定义日期', value: 'custom' },
  { label: '未归类学习时间', value: 'unset' },
]

/** 反馈字段映射：全部在 computed 中完成，模板不写判断 */
const feedbackProps = computed(() => {
  const f = store.feedback
  if (!f) return null
  const q = question.value
  const ref = sourceRef.value
  const top = Array.isArray(f.suggestions) ? f.suggestions : (f.suggestions ? [f.suggestions] : [])
  const nested = f.feedback?.suggestions ?? []
  return {
    score: f.score,
    passed: f.is_correct ?? (f.score >= 60),
    explanation: f.analysis || '',
    referenceAnswer: (q?.answer || q?.reference_answer || '').trim(),
    suggestions: [...top, ...nested],
    advice: {
      correct: f.feedback?.correct_points,
      missed: f.feedback?.missing_points,
      inaccurate: f.feedback?.inaccurate_points,
    },
    source: {
      name: sourceName(ref) || f.source_name || '',
      chapter: sourceLocator(ref) || f.source_locator || '',
      excerpt: f.source_excerpt || '',
    },
    loading: store.loading,
    error: store.error,
  }
})

/** RetrievalChunk → SourceChunk，id 优先 chunk_id */
const dockChunks = computed<SourceChunk[]>(() => contextChunks.value.map((chunk, index) => ({
  id: String(chunk.chunk_id ?? chunk.qa_no ?? chunk.chunk_index ?? index),
  text: chunk.content,
  docName: chunk.doc_name || store.context?.doc_name || undefined,
  chapter: chunk.section || (chunk.page != null ? `第 ${chunk.page} 页` : undefined),
  highlight: chunk.highlight !== false && (chunk.highlight || contextChunks.value.length === 1),
})))

const activeChunkId = ref('')
function onDockJump(id: string): void {
  activeChunkId.value = id
}

const navButtons = ref<HTMLButtonElement[]>([])
function setNavRef(el: Element | ComponentPublicInstance | null, index: number): void {
  if (el instanceof HTMLButtonElement) navButtons.value[index] = el
}

/** ←→ roving tabindex 切题号 */
function selectQuestion(index: number, focus = false): void {
  if (index < 0 || index >= store.questions.length) return
  store.select(index)
  if (focus) void nextTick(() => navButtons.value[index]?.focus())
}
function onNavKeydown(event: KeyboardEvent, index: number): void {
  if (event.key === 'ArrowRight') {
    event.preventDefault()
    selectQuestion(index + 1, true)
  } else if (event.key === 'ArrowLeft') {
    event.preventDefault()
    selectQuestion(index - 1, true)
  }
}

function toDateText(ms: number): string {
  const d = new Date(ms)
  const y = d.getFullYear()
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${y}-${m}-${day}`
}

function buildPayload(previewOnly = false) {
  return {
    study_preset: studyPreset.value,
    study_start: studyPreset.value === 'custom' && customRange.value ? toDateText(customRange.value[0]) : undefined,
    study_end: studyPreset.value === 'custom' && customRange.value ? toDateText(customRange.value[1]) : undefined,
    doc_ids: selectedDocIds.value,
    types: selectedTypes.value,
    limit: limit.value,
    is_wrong: wrongOnly.value || undefined,
    preview_only: previewOnly,
  }
}

async function refreshPreview(): Promise<void> {
  previewing.value = true
  try {
    previewTotal.value = await store.previewSession(buildPayload(true))
    previewLive.value = `本次将练习 ${Math.min(limit.value, previewTotal.value)} 题，匹配 ${previewTotal.value} 题`
  } catch (e) {
    previewTotal.value = 0
    previewLive.value = '预估题量失败'
    message.error(e instanceof Error ? e.message : '预估题量失败')
  } finally {
    previewing.value = false
  }
}

async function startPractice(): Promise<void> {
  if (!selectedTypes.value.length) {
    message.warning('请至少选择题型')
    return
  }
  await store.loadSession(buildPayload(false))
  if (store.questions.length) {
    phase.value = 'practice'
    navButtons.value = []
  } else {
    message.warning(store.error || '没有符合条件的题目')
  }
}

function backToSetup(): void {
  phase.value = 'setup'
  store.questions = []
  void refreshPreview()
}

function startVoice(): void {
  if (!Recognition || listening.value) return
  recognition = new Recognition()
  recognition.lang = 'zh-CN'
  recognition.continuous = false
  recognition.interimResults = false
  recognition.onresult = event => {
    const transcript = event.results[0]?.[0]?.transcript
    if (transcript) {
      store.answer = transcript
      store.voiceInput = true
    }
  }
  recognition.onerror = () => { listening.value = false; message.error('语音识别失败') }
  recognition.onend = () => { listening.value = false }
  listening.value = true
  recognition.start()
}

function stopVoice(): void {
  recognition?.stop()
  listening.value = false
}

function setAnswer(value: string): void {
  store.answer = value
  store.voiceInput = false
}

async function removeQuestion(): Promise<void> {
  const q = question.value
  if (!q) return
  if (!window.confirm('确定删除这道题目吗？删除后不可恢复。')) return
  await store.remove(q.id)
  if (!store.error) message.success('题目已删除')
}

const manualAddedIds = ref<Set<string | number>>(new Set())
function isInWrongBook(): boolean {
  const q = question.value
  if (!q) return false
  if (manualAddedIds.value.has(q.id)) return true
  const wid = store.feedback?.wrong_item_id
  return wid != null && wid !== 0
}
async function handleAddWrong(): Promise<void> {
  const q = question.value
  if (!q) return
  if (isInWrongBook()) {
    message.info('这道题已在错题本里')
    return
  }
  try {
    await addWrongItem(q.id)
    manualAddedIds.value.add(q.id)
    message.success('已加入错题本')
  } catch (e) {
    message.error(e instanceof Error ? e.message : '加入错题本失败')
  }
}

function goNext(): void {
  if (store.currentIndex < store.questions.length - 1) {
    selectQuestion(store.currentIndex + 1)
  } else {
    message.success('本轮练习已完成')
    backToSetup()
  }
}

async function onSubmitAnswer(): Promise<void> {
  const result = await store.submit()
  const progress = result?.plan_progress
  if (progress && progress.total) {
    message.success(`计划进度 ${progress.done}/${progress.total}（已自动勾完成）`)
  }
}

function retryScore(): void {
  void onSubmitAnswer()
}

function viewFullSource(): void {
  const id = store.context?.doc_id
  void router.push({ name: 'review', query: id ? { doc_id: String(id) } : {} })
}

/** 字段变化即预估，debounce 300ms 防读屏刷屏 */
let previewTimer: ReturnType<typeof setTimeout> | null = null
watch([studyPreset, customRange, selectedDocIds, selectedTypes, limit, wrongOnly], () => {
  if (phase.value !== 'setup') return
  if (previewTimer) clearTimeout(previewTimer)
  previewTimer = setTimeout(() => { void refreshPreview() }, 300)
})

onMounted(async () => {
  try {
    await documentsStore.load()
    const queryDoc = route.query.doc_id
    if (typeof queryDoc === 'string' && queryDoc) selectedDocIds.value = [queryDoc]
    if (route.query.wrong_only === '1' || route.query.wrong_only === 'true') wrongOnly.value = true
  } catch {
    // 加载错误已由 store 记录
  }
  await refreshPreview()
})
onBeforeUnmount(() => {
  if (listening.value) stopVoice()
  if (previewTimer) clearTimeout(previewTimer)
})
</script>

<template>
  <section class="page">
    <header class="page-head">
      <div>
        <h1 class="page-title">练习</h1>
        <p class="page-desc">先选择时间、文档与题量，再开始作答；提交后即时评分，可跳回原文</p>
      </div>
      <div v-if="phase === 'practice' && store.progress.total" class="page-actions">
        <span class="progress-tag">第 {{ store.progress.current }} / {{ store.progress.total }} 题</span>
        <n-button size="small" quaternary @click="backToSetup">重新选题</n-button>
      </div>
    </header>

    <!-- setup：同屏三段分组 + ①②③ + 一次确认，不分页 -->
    <div v-if="phase === 'setup'" class="setup-card">
      <div class="steps" role="group" aria-label="配置步骤">
        <span class="step is-current"><i aria-hidden="true" />① 选范围</span>
        <span class="step"><i aria-hidden="true" />② 题型与题量</span>
        <span class="step"><i aria-hidden="true" />③ 确认</span>
      </div>

      <section class="setup-section">
        <h2 class="section-overline">① 选范围</h2>
        <div class="setup-grid">
          <div class="field">
            <span class="field-label" id="label-study-preset">按学习时间</span>
            <n-select v-model:value="studyPreset" :options="studyOptions" aria-labelledby="label-study-preset" />
            <Transition name="range">
              <n-date-picker
                v-if="studyPreset === 'custom'"
                v-model:value="customRange"
                class="field-range"
                type="daterange"
                clearable
              />
            </Transition>
          </div>
          <div class="field">
            <span class="field-label" id="label-documents">按文档</span>
            <n-select
              v-model:value="selectedDocIds"
              multiple
              clearable
              filterable
              placeholder="可多选，不选则不限"
              aria-labelledby="label-documents"
              :options="documents.map(doc => ({ label: doc.filename, value: String(doc.id) }))"
            />
          </div>
          <div class="field">
            <span class="field-label">范围</span>
            <n-checkbox v-model:checked="wrongOnly" aria-label="只练错题本未掌握题">只练错题本未掌握题</n-checkbox>
          </div>
        </div>
      </section>

      <section class="setup-section">
        <h2 class="section-overline">② 题型与题量</h2>
        <div class="setup-grid">
          <div class="field">
            <span class="field-label" id="label-question-types">题型</span>
            <n-checkbox-group v-model:value="selectedTypes" aria-labelledby="label-question-types">
              <n-space :size="12">
                <n-checkbox value="qa" label="问答" />
                <n-checkbox value="fill_blank" label="填空" />
                <n-checkbox value="choice" label="选择" />
              </n-space>
            </n-checkbox-group>
          </div>
          <div class="field">
            <span class="field-label" id="label-limit">题量</span>
            <n-input-number v-model:value="limit" :min="1" :max="100" aria-labelledby="label-limit" />
          </div>
        </div>
      </section>

      <section class="setup-section setup-foot">
        <h2 class="section-overline">③ 确认</h2>
        <div class="setup-foot-row">
          <span class="estimate">
            本次将练习 <b class="num">{{ Math.min(limit, previewTotal) }}</b> 题（匹配 <b class="num">{{ previewTotal }}</b> 题）{{ wrongOnly ? ' · 错题模式' : '' }}
          </span>
          <div class="foot-actions">
            <button v-if="previewTotal === 0" type="button" class="text-action" @click="studyPreset = 'all'; selectedDocIds = []; wrongOnly = false">放宽范围</button>
            <n-button type="primary" :disabled="previewTotal === 0" :loading="store.loading || previewing" @click="startPractice">确认开始</n-button>
          </div>
        </div>
      </section>
      <span class="sr-only" role="status" aria-live="polite">{{ previewLive }}</span>
    </div>

    <!-- practice：题目列 + 桌面右侧停靠栏 -->
    <div v-else class="practice-layout" :class="{ 'has-dock': showContext }">
      <div class="practice-main">
        <n-alert v-if="store.error" type="error" class="alert">{{ store.error }}</n-alert>

        <nav v-if="store.questions.length > 1" class="question-nav" aria-label="题号导航">
          <button
            v-for="(item, index) in store.questions"
            :key="item.id"
            :ref="el => setNavRef(el, index)"
            type="button"
            class="q-btn num"
            :class="{ 'is-current': index === store.currentIndex, 'is-answered': Boolean(store.feedback && index < store.currentIndex) }"
            :tabindex="index === store.currentIndex ? 0 : -1"
            :aria-label="`第 ${index + 1} 题`"
            :aria-current="index === store.currentIndex ? 'step' : undefined"
            @click="selectQuestion(index)"
            @keydown="onNavKeydown($event, index)"
          >{{ index + 1 }}</button>
        </nav>

        <n-spin :show="store.loading">
          <QuestionStemBar
            v-if="question"
            size="h1"
            :stem="questionStem(question)"
            :meta="`${typeLabel}${sourceName(sourceRef) ? ' · ' + sourceName(sourceRef) : ''}`"
          >
            <template #status>
              <StatusIndicator status="not_generated" :label="typeLabel" />
            </template>
            <template #actions>
              <n-button
                size="small"
                quaternary
                :disabled="store.loading || isInWrongBook()"
                @click="handleAddWrong"
              >{{ isInWrongBook() ? '已在错题本' : '加入错题本' }}</n-button>
              <n-button size="small" quaternary type="error" :disabled="store.loading" @click="removeQuestion">删除题目</n-button>
            </template>
            <template #footer>
              <div class="answer-area" :aria-busy="store.loading">
                <n-radio-group v-if="questionType(question) === 'choice' && question.options?.length" :value="store.answer" class="options" @update:value="setAnswer">
                  <n-radio v-for="(option, i) in question.options" :key="i" :value="option">{{ option }}</n-radio>
                </n-radio-group>
                <n-input
                  v-else
                  :value="store.answer"
                  type="textarea"
                  :rows="5"
                  :placeholder="questionType(question) === 'fill_blank' ? '填写空白处' : '输入你的答案，也可以点语音输入'"
                  @update:value="setAnswer"
                  @keydown.ctrl.enter.prevent="onSubmitAnswer"
                />

                <div class="answer-actions">
                  <n-button v-if="speechSupported && !listening" :disabled="store.loading" quaternary @click="startVoice">语音输入</n-button>
                  <n-button v-if="speechSupported && listening" type="warning" quaternary @click="stopVoice">停止识别</n-button>
                  <n-button v-if="store.voiceInput" size="small" quaternary @click="store.voiceInput = false">语音答案，点击改文字</n-button>
                  <n-button type="primary" :disabled="store.loading || !store.answer.trim()" @click="onSubmitAnswer">提交评分</n-button>
                </div>
              </div>

              <PracticeFeedback
                v-if="feedbackProps"
                v-bind="feedbackProps"
                @retry="retryScore"
                @jump-to-source="store.openSource"
              >
                <template #actions>
                  <n-button v-if="store.error" @click="goNext">跳过</n-button>
                  <n-button type="primary" @click="goNext">
                    {{ store.currentIndex < store.questions.length - 1 ? '下一题' : '完成本轮' }}
                  </n-button>
                </template>
              </PracticeFeedback>
            </template>
          </QuestionStemBar>

          <EmptyState
            v-else
            compact
            title="没有可练习的题目"
            description="放宽筛选范围，或先去知识库上传资料。"
            action-label="重新选题"
            @action="backToSetup"
          />
        </n-spin>
      </div>

      <SourceDock
        v-if="phase === 'practice'"
        v-model:open="showContext"
        :chunks="dockChunks"
        :active-chunk-id="activeChunkId"
        :loading="store.contextLoading"
        @jump="onDockJump"
        @view-full="viewFullSource"
        @retry="store.openSource"
      />
    </div>
  </section>
</template>

<style scoped>
.setup-card {
  max-width: var(--reading-max);
  margin: 0 auto;
  padding: var(--space-6);
  border: 1px solid var(--border);
  border-radius: var(--radius-card);
  background: var(--surface);
  box-shadow: var(--shadow-1);
}
.steps { display: flex; gap: var(--space-4); margin-bottom: var(--space-6); }
.step { display: inline-flex; align-items: center; gap: var(--space-2); font-size: var(--fs-caption); color: var(--text-tertiary); }
.step i { width: 6px; height: 6px; border-radius: var(--radius-pill); background: var(--border-strong); }
.step.is-current { color: var(--brand-text); font-weight: var(--fw-caption); }
.step.is-current i { background: var(--brand); }
.setup-section + .setup-section { margin-top: var(--space-6); }
.section-overline { margin: 0 0 var(--space-3); font-size: var(--fs-overline); line-height: var(--lh-overline); font-weight: var(--fw-overline); letter-spacing: var(--ls-overline); color: var(--text-tertiary); }
.setup-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: var(--space-3); }
.field { min-width: 0; }
.field-label { display: block; margin-bottom: var(--space-2); font-size: var(--fs-body-sm); color: var(--text-secondary); }
.field-range { width: 100%; margin-top: var(--space-3); }
.setup-foot { padding: var(--space-4); border-radius: var(--radius-control); background: var(--surface-sunken); }
.setup-foot .section-overline { margin-bottom: var(--space-2); }
.setup-foot-row { display: flex; align-items: center; justify-content: space-between; gap: var(--space-3); flex-wrap: wrap; }
.estimate { font-size: var(--fs-body); color: var(--text-secondary); }
.foot-actions { display: flex; align-items: center; gap: var(--space-3); }
.text-action { min-height: 44px; padding: 0 var(--space-2); border: 0; background: transparent; color: var(--brand-text); font-size: var(--fs-body-sm); cursor: pointer; }
.text-action:focus-visible { outline: none; box-shadow: var(--focus-ring); }

.range-enter-active, .range-leave-active { transition: opacity var(--dur-base) var(--ease-out), transform var(--dur-base) var(--ease-out); }
.range-enter-from, .range-leave-to { opacity: 0; transform: translateY(4px); }

/* lg+ 预留 560 停靠栏列；md 及以下单列 */
.practice-layout { display: block; }
@media (min-width: 1200px) {
  .practice-layout.has-dock { display: grid; grid-template-columns: minmax(0, 720px) 560px; gap: var(--space-6); align-items: start; }
}
.practice-main { min-width: 0; }
.alert { margin-bottom: var(--space-4); }

.question-nav { display: flex; align-items: center; gap: var(--space-2); flex-wrap: wrap; margin-bottom: var(--space-4); }
.q-btn { position: relative; width: 32px; height: 32px; padding: 0; border: 1px solid var(--border-control); border-radius: var(--radius-control); background: var(--surface); color: var(--text-secondary); font-size: var(--fs-caption); cursor: pointer; transition: background-color var(--dur-fast) var(--ease), border-color var(--dur-fast) var(--ease); }
.q-btn::before { content: ''; position: absolute; inset: -6px; }
.q-btn:hover { background: var(--surface-hover); }
.q-btn:focus-visible { outline: none; box-shadow: var(--focus-ring); }
.q-btn.is-current { padding-left: 6px; border-left: 2px solid var(--brand); background: var(--brand-soft); color: var(--text-primary); }
.q-btn.is-answered::after { content: ''; position: absolute; right: 2px; top: 2px; width: 6px; height: 6px; border-radius: var(--radius-pill); background: var(--success); }

.progress-tag { font-variant-numeric: tabular-nums lining-nums; font-family: var(--font-mono); font-size: var(--fs-caption); color: var(--text-secondary); }
.answer-area { margin-top: var(--space-4); padding: var(--space-4); border-radius: var(--radius-control); background: var(--surface-sunken); }
.options { display: flex; flex-direction: column; gap: var(--space-3); margin-bottom: var(--space-3); }
.answer-actions { display: flex; align-items: center; gap: var(--space-2); flex-wrap: wrap; margin-top: var(--space-3); }

.num { font-family: var(--font-mono); font-variant-numeric: tabular-nums lining-nums; }
.sr-only { position: absolute; width: 1px; height: 1px; padding: 0; overflow: hidden; clip: rect(0, 0, 0, 0); white-space: nowrap; border: 0; }
@media (max-width: 1199px) { .setup-grid { grid-template-columns: 1fr; } }
</style>
