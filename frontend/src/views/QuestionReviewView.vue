<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { storeToRefs } from 'pinia'
import { useRoute, useRouter } from 'vue-router'
import {
  NAlert, NButton, NDropdown, NInput, NModal, NSelect, NSpace, NSpin, useDialog, useMessage,
  type DropdownOption,
} from 'naive-ui'
import { addWrongItem, listWrongItems } from '@/api/wrong'
import { useDocumentsStore } from '@/stores/documents'
import {
  backfillQuestionTopics,
  deleteQuestion, listQuestionTopics, listQuestionsPaged, updateQuestion,
  type QuestionTopic,
} from '@/api/questions'
import {
  AnswerBlock, EmptyState, QuestionStemBar, StatusIndicator,
} from '@/components'
import { useFocusReturn } from '@/composables/useFocusReturn'
import {
  questionStem, sourceLocator, sourceName,
  type DocumentItem, type QuestionItem, type QuestionType,
} from '@/types/api'

const message = useMessage()
const dialog = useDialog()
const focusReturn = useFocusReturn()
const route = useRoute()
const router = useRouter()

const documentsStore = useDocumentsStore()
const { items: documents } = storeToRefs(documentsStore)
const QUESTION_PAGE_SIZE = 50
const questions = ref<QuestionItem[]>([])
const topics = ref<QuestionTopic[]>([])
const total = ref(0)
const topicTotal = ref(0)
const page = ref(1)
const hasMore = ref(false)
const loadingMore = ref(false)
const loading = ref(false)
const error = ref('')
const keyword = ref('')
const topicKeyword = ref('')

const docId = ref<string | null>(null)
const typeFilter = ref<QuestionType | 'all'>('all')
const masteredFilter = ref<'all' | 'yes' | 'no'>('all')
const selectedTopic = ref<string | null>(null)
const expanded = ref<string[]>([])
const TOPIC_COLLAPSE_KEY = 'fx-topic-collapsed'
const TOPIC_GROUP_KEY = 'fx-topic-groups'
const topicCollapsed = ref((() => {
  try {
    return localStorage.getItem(TOPIC_COLLAPSE_KEY) === '1'
  } catch {
    return false
  }
})())

const sectionGroupOpen = ref(true)
const categoryGroupOpen = ref(true)
;(() => {
  try {
    const raw = localStorage.getItem(TOPIC_GROUP_KEY)
    if (!raw) return
    const parsed = JSON.parse(raw) as { section?: boolean; category?: boolean }
    if (typeof parsed.section === 'boolean') sectionGroupOpen.value = parsed.section
    if (typeof parsed.category === 'boolean') categoryGroupOpen.value = parsed.category
  } catch { /* ignore */ }
})()

function persistTopicGroups() {
  try {
    localStorage.setItem(TOPIC_GROUP_KEY, JSON.stringify({
      section: sectionGroupOpen.value,
      category: categoryGroupOpen.value,
    }))
  } catch { /* ignore */ }
}

function toggleSectionGroup() {
  sectionGroupOpen.value = !sectionGroupOpen.value
  persistTopicGroups()
}

function toggleCategoryGroup() {
  categoryGroupOpen.value = !categoryGroupOpen.value
  persistTopicGroups()
}

function toggleTopicCollapsed() {
  topicCollapsed.value = !topicCollapsed.value
  try {
    localStorage.setItem(TOPIC_COLLAPSE_KEY, topicCollapsed.value ? '1' : '0')
  } catch { /* ignore */ }
}

const editing = ref<QuestionItem | null>(null)
const showEdit = ref(false)
const editStem = ref('')
const editAnswer = ref('')
const editAnalysis = ref('')
const editErrors = ref<{ stem?: string; answer?: string }>({})
const saving = ref(false)

let staggerTimers: ReturnType<typeof setTimeout>[] = []
function clearStagger(): void {
  staggerTimers.forEach(timer => clearTimeout(timer))
  staggerTimers = []
}
onBeforeUnmount(clearStagger)

const typeOptions = [
  { label: '全部题型', value: 'all' },
  { label: '问答', value: 'qa' },
  { label: '填空', value: 'fill_blank' },
  { label: '选择', value: 'choice' },
]
const masteredOptions = [
  { label: '全部掌握状态', value: 'all' },
  { label: '未掌握', value: 'no' },
  { label: '已掌握', value: 'yes' },
]

/** 错题库里已有的 question_id 集合，用于动态显示下拉菜单文案 */
const wrongQuestionIds = ref<Set<string | number>>(new Set())
async function refreshWrongIds(): Promise<void> {
  try {
    const items = await listWrongItems({ page_size: 5000 })
    wrongQuestionIds.value = new Set(items.map(w => w.question_id))
  } catch {
    wrongQuestionIds.value = new Set()
  }
}

function buildMoreOptions(q: QuestionItem): DropdownOption[] {
  const inBook = wrongQuestionIds.value.has(q.id)
  return [
    { key: 'wrong', label: inBook ? '已在错题本' : '加入错题本', disabled: inBook },
    { type: 'divider', key: 'sep' },
    { key: 'edit', label: '编辑题目' },
    { key: 'mastered', label: '切换掌握状态' },
    { key: 'delete', label: '删除题目', props: { style: 'color: var(--danger)' } },
  ]
}

async function addToWrong(q: QuestionItem): Promise<void> {
  if (wrongQuestionIds.value.has(q.id)) {
    message.info('这道题已在错题本里')
    return
  }
  try {
    await addWrongItem(q.id)
    wrongQuestionIds.value.add(q.id)
    message.success('已加入错题本')
  } catch (e) {
    message.error(e instanceof Error ? e.message : '加入错题本失败')
  }
}

function onMore(key: string, q: QuestionItem): void {
  if (key === 'edit') openEdit(q)
  else if (key === 'mastered') void toggleMastered(q)
  else if (key === 'delete') remove(q)
  else if (key === 'wrong') void addToWrong(q)
}

/** 占位解析（「关键点见参考答案」）对复习无帮助，有正文答案时不再重复展示。 */
function reviewExplanation(q: QuestionItem): string {
  const text = String(q.analysis || '').trim()
  if (!text) return ''
  if (/^关键点见参考答案[.。]?$/.test(text)) return ''
  return text
}

const SECTION_NAME_RE = /^(?:第)?[一二三四五六七八九十百零〇两\d]+[、.．节章部]|^(\d+)[.、．]/

function topicKindOf(t: QuestionTopic): 'section' | 'category' | 'uncategorized' {
  if (t.kind === 'section' || t.kind === 'category' || t.kind === 'uncategorized') return t.kind
  if (t.name === '未分类') return 'uncategorized'
  return SECTION_NAME_RE.test(t.name) ? 'section' : 'category'
}

const filteredTopics = computed(() => {
  const q = topicKeyword.value.trim().toLowerCase()
  if (!q) return topics.value
  return topics.value.filter(t => t.name.toLowerCase().includes(q))
})

const sectionTopics = computed(() => filteredTopics.value.filter(t => topicKindOf(t) === 'section'))
const categoryTopics = computed(() =>
  filteredTopics.value.filter(t => topicKindOf(t) !== 'section'),
)

/** keyword 已下推到后端搜索，分页返回的就是当前筛选结果 */
const filteredQuestions = computed(() => questions.value)

const listTitle = computed(() => selectedTopic.value || '全部主题')

const docName = computed(() => {
  if (!docId.value) return '全部文档'
  return documents.value.find(d => String(d.id) === docId.value)?.filename || '文档'
})

const visibleIds = computed(() => filteredQuestions.value.map(q => String(q.id)))

/** 单题展开态：由数组读写，AnswerBlock 通过显式 Props/Emits 接入 */
function isExpanded(id: string): boolean {
  return expanded.value.includes(id)
}
function setExpanded(id: string, value: boolean): void {
  const next = new Set(expanded.value)
  if (value) next.add(id)
  else next.delete(id)
  expanded.value = [...next]
}

const prefersReduced = (): boolean =>
  typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches

/** 逐项错峰 ≤50ms；reduced-motion 直接切换 */
function expandAll(): void {
  clearStagger()
  const ids = visibleIds.value
  if (!ids.length) return
  if (prefersReduced()) {
    expanded.value = [...ids]
    return
  }
  ids.forEach((id, index) => {
    staggerTimers.push(setTimeout(() => setExpanded(id, true), index * 40))
  })
}
function collapseAll(): void {
  clearStagger()
  const ids = [...expanded.value]
  if (prefersReduced()) {
    expanded.value = []
    return
  }
  ids.forEach((id, index) => {
    staggerTimers.push(setTimeout(() => setExpanded(id, false), index * 40))
  })
}

const TOPIC_BACKFILL_KEY = 'fx-questions-topics-backfilled'
let topicsBackfilled = (() => {
  try {
    return localStorage.getItem(TOPIC_BACKFILL_KEY) === '1'
  } catch {
    return false
  }
})()

async function ensureTopicsBackfilled(): Promise<void> {
  if (topicsBackfilled) return
  try {
    await backfillQuestionTopics(true)
    topicsBackfilled = true
    try {
      localStorage.setItem(TOPIC_BACKFILL_KEY, '1')
    } catch { /* ignore */ }
  } catch {
    /* 回填失败不阻断浏览，仍按实时识别展示 */
  }
}

async function refreshTopics(): Promise<void> {
  const result = await listQuestionTopics({
    doc_id: docId.value,
    type: typeFilter.value,
    mastered: masteredFilter.value === 'all' ? undefined : masteredFilter.value === 'yes',
  })
  topics.value = result.items
  topicTotal.value = result.total
  if (selectedTopic.value && !topics.value.some(t => t.name === selectedTopic.value)) {
    selectedTopic.value = null
  }
}

function fetchQuestionPage(pageNumber: number) {
  return listQuestionsPaged({
    type: typeFilter.value,
    doc_id: docId.value || undefined,
    category: selectedTopic.value || undefined,
    mastered: masteredFilter.value === 'all' ? undefined : masteredFilter.value === 'yes',
    keyword: keyword.value.trim() || undefined,
    page: pageNumber,
    page_size: QUESTION_PAGE_SIZE,
  })
}

async function refresh(silent = false): Promise<void> {
  if (!silent) loading.value = true
  error.value = ''
  try {
    await ensureTopicsBackfilled()
    const [, result] = await Promise.all([refreshTopics(), fetchQuestionPage(1)])
    questions.value = result.items
    total.value = result.total
    page.value = 1
    hasMore.value = questions.value.length < total.value
  } catch (e) {
    questions.value = []
    total.value = 0
    topics.value = []
    topicTotal.value = 0
    hasMore.value = false
    page.value = 1
    error.value = e instanceof Error ? e.message : '加载题目失败'
  } finally {
    loading.value = false
  }
}

async function loadMore(): Promise<void> {
  if (loadingMore.value || !hasMore.value) return
  loadingMore.value = true
  try {
    const nextPage = page.value + 1
    const result = await fetchQuestionPage(nextPage)
    questions.value = questions.value.concat(result.items)
    total.value = result.total
    page.value = nextPage
    hasMore.value = questions.value.length < total.value
  } catch (e) {
    message.error(e instanceof Error ? e.message : '加载更多失败')
  } finally {
    loadingMore.value = false
  }
}

function selectTopic(name: string | null): void {
  selectedTopic.value = name
  expanded.value = []
  void refresh(true)
}

function openEdit(q: QuestionItem): void {
  focusReturn.capture()
  editing.value = q
  editStem.value = questionStem(q)
  editAnswer.value = q.answer || q.reference_answer || ''
  editAnalysis.value = q.analysis || ''
  editErrors.value = {}
  showEdit.value = true
}

function closeEdit(): void {
  showEdit.value = false
  editing.value = null
  focusReturn.restore()
}

function validateEdit(): boolean {
  const errors: { stem?: string; answer?: string } = {}
  if (!editStem.value.trim()) errors.stem = '题干不能为空'
  if (!editAnswer.value.trim()) errors.answer = '参考答案不能为空'
  editErrors.value = errors
  return !Object.keys(errors).length
}

async function saveEdit(): Promise<void> {
  if (!editing.value || !validateEdit()) return
  saving.value = true
  try {
    await updateQuestion(editing.value.id, {
      stem: editStem.value,
      answer: editAnswer.value,
      analysis: editAnalysis.value,
    })
    message.success('题目已更新')
    closeEdit()
    await refresh(true)
  } catch (e) {
    message.error(e instanceof Error ? e.message : '保存失败')
  } finally {
    saving.value = false
  }
}

async function toggleMastered(q: QuestionItem): Promise<void> {
  try {
    await updateQuestion(q.id, { mastered: !q.mastered })
    message.success(q.mastered ? '已标为未掌握' : '已标为掌握')
    await refresh(true)
  } catch (e) {
    message.error(e instanceof Error ? e.message : '更新失败')
  }
}

function remove(q: QuestionItem): void {
  dialog.warning({
    title: '删除题目',
    content: `确定删除这道题目？删除后不可恢复。`,
    positiveText: '删除',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        await deleteQuestion(q.id)
        message.success('已删除')
        await refresh(true)
      } catch (e) {
        message.error(e instanceof Error ? e.message : '删除失败')
      }
    },
  })
}

function practiceDoc(): void {
  void router.push({
    name: 'practice',
    query: docId.value ? { doc_id: docId.value } : {},
  })
}

watch([docId, typeFilter, masteredFilter], () => {
  clearStagger()
  void refresh()
})

let keywordTimer: ReturnType<typeof setTimeout> | null = null
watch(keyword, () => {
  if (keywordTimer) clearTimeout(keywordTimer)
  keywordTimer = setTimeout(() => {
    void refresh(true)
  }, 250)
})
onBeforeUnmount(() => {
  if (keywordTimer) clearTimeout(keywordTimer)
})

onMounted(async () => {
  const queryDoc = route.query.doc_id
  if (typeof queryDoc === 'string' && queryDoc) docId.value = queryDoc
  await Promise.all([
    documentsStore.load().catch(() => { /* 加载错误已由 store 记录 */ }),
    refreshWrongIds(),
    refresh(),
  ])
})
</script>

<template>
  <section class="page">
    <header class="page-head">
      <div>
        <h1 class="page-title">题目复习</h1>
        <p class="page-desc">按文档浏览已生成题目，默认只看题干；展开后再看答案、解析和出处</p>
      </div>
      <div class="page-actions">
        <n-button quaternary :disabled="!visibleIds.length" @click="expandAll">全部展开</n-button>
        <n-button quaternary :disabled="!expanded.length" @click="collapseAll">全部收起</n-button>
        <n-button type="primary" secondary @click="practiceDoc">去练习</n-button>
      </div>
    </header>

    <div class="panel filters">
      <n-select
        v-model:value="docId"
        clearable
        class="filter"
        placeholder="按文档筛选"
        :options="documents.map(doc => ({ label: doc.filename, value: String(doc.id) }))"
      />
      <n-select v-model:value="typeFilter" class="filter narrow" :options="typeOptions" />
      <n-select v-model:value="masteredFilter" class="filter narrow" :options="masteredOptions" />
      <n-input v-model:value="keyword" class="filter search" clearable placeholder="搜索题干 / 答案" />
      <span class="hint">{{ docName }} · 显示 {{ questions.length }} / {{ total }} 题</span>
    </div>

    <n-alert v-if="error" type="error" class="alert">{{ error }}</n-alert>

    <n-spin :show="loading">
      <EmptyState
        v-if="!loading && !questions.length && !topics.length"
        title="没有匹配的题目"
        description="换个筛选条件，或先去知识库上传资料。"
        action-label="清空筛选"
        compact
        @action="keyword = ''; docId = null; typeFilter = 'all'; masteredFilter = 'all'; selectedTopic = null; void refresh(true)"
      />

      <div v-else-if="!loading" class="review-layout" :class="{ 'topic-collapsed': topicCollapsed }">
        <aside class="topic-pane" :class="{ collapsed: topicCollapsed }" aria-label="主题目录">
          <div class="topic-toolbar">
            <template v-if="!topicCollapsed">
              <n-input v-model:value="topicKeyword" clearable size="small" placeholder="搜索主题" />
              <div class="topic-toolbar-row">
                <span class="hint">{{ topicTotal }} 题</span>
                <button
                  type="button"
                  class="pane-collapse-btn"
                  aria-label="收起主题栏"
                  title="收起主题栏"
                  @click="toggleTopicCollapsed"
                >
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true">
                    <path d="M15 6l-6 6 6 6" />
                  </svg>
                </button>
              </div>
            </template>
            <button
              v-else
              type="button"
              class="pane-collapse-btn pane-collapse-btn--expand"
              aria-label="展开主题栏"
              title="展开主题栏"
              @click="toggleTopicCollapsed"
            >
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true">
                <path d="M9 6l6 6-6 6" />
              </svg>
              <span>主题</span>
            </button>
          </div>
          <template v-if="!topicCollapsed">
            <button
              type="button"
              class="topic-item"
              :class="{ active: !selectedTopic }"
              @click="selectTopic(null)"
            >
              <span>全部主题</span>
              <span>{{ topicTotal }}</span>
            </button>
            <template v-if="sectionTopics.length">
              <button
                type="button"
                class="topic-group-label"
                :aria-expanded="sectionGroupOpen"
                @click="toggleSectionGroup"
              >
                <span class="topic-group-caret" :class="{ open: sectionGroupOpen }" aria-hidden="true">▸</span>
                <span>试卷章节</span>
                <span class="topic-group-count">{{ sectionTopics.length }}</span>
              </button>
              <template v-if="sectionGroupOpen">
                <button
                  v-for="topic in sectionTopics"
                  :key="`sec-${topic.name}`"
                  type="button"
                  class="topic-item"
                  :class="{ active: selectedTopic === topic.name }"
                  @click="selectTopic(topic.name)"
                >
                  <span>{{ topic.name }}</span>
                  <span>{{ topic.count }}</span>
                </button>
              </template>
            </template>
            <template v-if="categoryTopics.length">
              <button
                type="button"
                class="topic-group-label"
                :aria-expanded="categoryGroupOpen"
                @click="toggleCategoryGroup"
              >
                <span class="topic-group-caret" :class="{ open: categoryGroupOpen }" aria-hidden="true">▸</span>
                <span>知识分类</span>
                <span class="topic-group-count">{{ categoryTopics.length }}</span>
              </button>
              <template v-if="categoryGroupOpen">
                <button
                  v-for="topic in categoryTopics"
                  :key="`cat-${topic.name}`"
                  type="button"
                  class="topic-item"
                  :class="{ active: selectedTopic === topic.name }"
                  @click="selectTopic(topic.name)"
                >
                  <span>{{ topic.name }}</span>
                  <span>{{ topic.count }}</span>
                </button>
              </template>
            </template>
          </template>
        </aside>

        <div class="question-pane">
          <div class="group-head">
            <span class="group-title">{{ listTitle }}</span>
            <span class="hint">{{ questions.length }} 题</span>
            <button
              v-if="topicCollapsed"
              type="button"
              class="pane-collapse-btn pane-collapse-btn--inline"
              aria-label="展开主题栏"
              title="展开主题栏"
              @click="toggleTopicCollapsed"
            >
              主题目录
            </button>
          </div>
          <div class="stem-list">
            <QuestionStemBar
              v-for="q in questions"
              :key="q.id"
              :stem="questionStem(q)"
              :status="q.mastered ? 'mastered' : 'to_review'"
              :expanded="isExpanded(String(q.id))"
              :controls="`answer-${q.id}`"
              @update:expanded="value => setExpanded(String(q.id), value)"
            >
              <template #status>
                <StatusIndicator :status="q.mastered ? 'mastered' : 'to_review'" :label="q.mastered ? '已掌握' : '待复习'" />
              </template>
              <template #actions>
                <n-dropdown trigger="click" :options="buildMoreOptions(q)" @select="key => onMore(String(key), q)">
                  <button type="button" class="more-btn" :aria-label="`更多操作：${questionStem(q)}`">⋯ 更多</button>
                </n-dropdown>
              </template>

              <template #footer>
                <AnswerBlock
                  :id="`answer-${q.id}`"
                  :expanded="isExpanded(String(q.id))"
                  title="答案与解析"
                  reveal-reference
                  :reference-answer="q.answer || q.reference_answer || ''"
                  :explanation="reviewExplanation(q)"
                  :source-name="sourceName(q.source_ref)"
                  :source-chapter="sourceLocator(q.source_ref)"
                  @update:expanded="value => setExpanded(String(q.id), value)"
                >
                  <template #actions>
                    <n-button size="small" secondary @click="openEdit(q)">编辑</n-button>
                    <n-button size="small" quaternary @click="toggleMastered(q)">{{ q.mastered ? '取消掌握' : '标为掌握' }}</n-button>
                    <n-button size="small" quaternary type="error" @click="remove(q)">删除</n-button>
                  </template>
                </AnswerBlock>
              </template>
            </QuestionStemBar>
          </div>
          <div v-if="hasMore || loadingMore" class="load-more">
            <n-button secondary :loading="loadingMore" @click="loadMore">加载更多</n-button>
            <span class="hint">已显示 {{ questions.length }} / {{ total }} 题</span>
          </div>
        </div>
      </div>
    </n-spin>

    <n-modal v-model:show="showEdit" preset="card" title="编辑题目" style="width: min(640px, 92vw)" :mask-closable="false" @close="closeEdit">
      <div class="edit-form">
        <label for="edit-stem">题干</label>
        <n-input id="edit-stem" v-model:value="editStem" type="textarea" :rows="3" :aria-invalid="Boolean(editErrors.stem)" :aria-describedby="editErrors.stem ? 'edit-stem-error' : undefined" />
        <span v-if="editErrors.stem" id="edit-stem-error" class="field-error">{{ editErrors.stem }}</span>

        <label for="edit-answer">参考答案</label>
        <n-input id="edit-answer" v-model:value="editAnswer" type="textarea" :rows="3" :aria-invalid="Boolean(editErrors.answer)" :aria-describedby="editErrors.answer ? 'edit-answer-error' : undefined" />
        <span v-if="editErrors.answer" id="edit-answer-error" class="field-error">{{ editErrors.answer }}</span>

        <label for="edit-analysis">解析</label>
        <n-input id="edit-analysis" v-model:value="editAnalysis" type="textarea" :rows="3" />
      </div>
      <template #footer>
        <NSpace justify="end">
          <n-button @click="closeEdit">取消</n-button>
          <n-button type="primary" :loading="saving" @click="saveEdit">保存</n-button>
        </NSpace>
      </template>
    </n-modal>
  </section>
</template>

<style scoped>
.filters { display: flex; flex-wrap: wrap; gap: var(--space-3); align-items: center; padding: var(--space-4); margin-bottom: var(--space-4); }
.filter { width: 220px; }
.filter.narrow { width: 150px; }
.filter.search { width: 220px; }
.alert { margin-bottom: var(--space-4); }

.review-layout {
  display: grid;
  grid-template-columns: minmax(200px, 260px) minmax(0, 1fr);
  gap: var(--space-4);
  align-items: start;
  min-height: 420px;
}

.review-layout.topic-collapsed {
  grid-template-columns: 44px minmax(0, 1fr);
}

.topic-pane {
  position: sticky;
  top: 12px;
  max-height: calc(100vh - 160px);
  overflow: auto;
  border: 1px solid var(--border-subtle);
  border-radius: 12px;
  background: var(--surface);
  padding: 10px;
}

.topic-pane.collapsed {
  padding: 8px 4px;
  overflow: hidden;
}

.topic-toolbar {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-bottom: 8px;
}

.topic-toolbar-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.pane-collapse-btn {
  flex: none;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  min-width: 28px;
  height: 28px;
  padding: 0 6px;
  border: 0;
  border-radius: 8px;
  background: transparent;
  color: var(--text-tertiary);
  cursor: pointer;
  font-size: 12px;
}

.pane-collapse-btn:hover {
  background: var(--brand-soft);
  color: var(--text-primary);
}

.pane-collapse-btn svg {
  width: 16px;
  height: 16px;
}

.pane-collapse-btn--expand {
  width: 100%;
  height: auto;
  min-height: 64px;
  flex-direction: column;
  padding: 8px 2px;
  writing-mode: horizontal-tb;
}

.pane-collapse-btn--inline {
  margin-left: auto;
  color: var(--brand-text, var(--brand));
  background: var(--brand-soft);
}

.topic-group-label {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 6px;
  margin: 10px 0 4px;
  padding: 4px 6px;
  border: 0;
  border-radius: 6px;
  background: transparent;
  font-size: 11px;
  letter-spacing: 0.04em;
  color: var(--text-tertiary);
  cursor: pointer;
  text-align: left;
}

.topic-group-label:hover {
  background: var(--brand-soft);
  color: var(--text-secondary);
}

.topic-group-caret {
  display: inline-flex;
  width: 12px;
  justify-content: center;
  transition: transform 0.15s ease;
  transform: rotate(0deg);
}

.topic-group-caret.open {
  transform: rotate(90deg);
}

.topic-group-count {
  margin-left: auto;
  font-variant-numeric: tabular-nums;
}

.topic-item {
  width: 100%;
  display: flex;
  justify-content: space-between;
  gap: 8px;
  align-items: center;
  border: 0;
  border-radius: 8px;
  background: transparent;
  color: var(--text-secondary);
  padding: 8px 10px;
  text-align: left;
  cursor: pointer;
  font-size: 13px;
}

.topic-item span:last-child {
  flex-shrink: 0;
  color: var(--text-tertiary);
  font-size: 12px;
}

.topic-item:hover {
  background: var(--brand-soft);
  color: var(--text-primary);
}

.topic-item.active {
  background: var(--brand-soft);
  color: var(--brand-text, var(--brand));
  font-weight: 600;
}

.question-pane { min-width: 0; }
.group-head { display: flex; align-items: baseline; gap: var(--space-3); margin-bottom: var(--space-4); }
.group-title { font-size: var(--fs-h3); line-height: var(--lh-h3); font-weight: var(--fw-h3); color: var(--text-primary); }
.stem-list { display: flex; flex-direction: column; gap: var(--space-4); }
.stem-list > * {
  content-visibility: auto;
  contain-intrinsic-size: auto 180px;
}
.load-more { display: flex; align-items: center; justify-content: center; gap: var(--space-3); padding: var(--space-5) 0; }
.more-btn {
  min-height: 44px;
  padding: 0 var(--space-2);
  border: 0;
  border-radius: var(--radius-control);
  background: transparent;
  color: var(--text-secondary);
  font-size: var(--fs-body-sm);
  cursor: pointer;
  transition: color var(--dur-fast) var(--ease);
}
.more-btn:hover { color: var(--brand-text); }
.more-btn:focus-visible { outline: none; box-shadow: var(--focus-ring); }

.edit-form { display: grid; gap: var(--space-2); }
.edit-form label { margin-top: var(--space-2); font-size: var(--fs-body-sm); color: var(--text-secondary); }
.field-error { font-size: var(--fs-caption); color: var(--danger); }

@media (max-width: 900px) {
  .review-layout,
  .review-layout.topic-collapsed { grid-template-columns: 1fr; }
  .topic-pane { position: static; max-height: 220px; }
  .topic-pane.collapsed { max-height: none; }
}

@media (max-width: 767px) {
  .filter, .filter.narrow, .filter.search { width: 100%; }
}
</style>
