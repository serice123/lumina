<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { storeToRefs } from 'pinia'
import { useRouter } from 'vue-router'
import {
  NAlert, NButton, NDatePicker, NDropdown, NProgress, useDialog, useMessage,
  type DropdownOption,
} from 'naive-ui'
import {
  batchUpdateDocumentStudyTime, deleteDocument, getDocumentStatus,
  pauseDocument, retryDocument, updateDocumentStudyTime, uploadDocument,
} from '@/api/documents'
import { useDocumentsStore } from '@/stores/documents'
import {
  EmptyState, StatusIndicator, StudyTable, UploadZone,
  type StatusKind, type StudyTableRow,
} from '@/components'
import { usePolling } from '@/composables/usePolling'
import type { DocumentItem, DocumentStatus } from '@/types/api'

const message = useMessage()
const dialog = useDialog()
const router = useRouter()

const documentsStore = useDocumentsStore()
const { items: documents } = storeToRefs(documentsStore)
const uploading = ref(false)
const uploadPercent = ref(0)
const uploadStudyTime = ref<number | null>(Date.now())
const error = ref('')
const loading = ref(true)
const actionLoading = ref<Record<string, boolean>>({})
const statuses = ref<Record<string, DocumentStatus>>({})
const checkedKeys = ref<string[]>([])
const batchStudyTime = ref<number | null>(null)
const listRef = ref<HTMLElement | null>(null)
const filePicker = ref<HTMLInputElement | null>(null)
const terminalNotice = ref('')
const errorOpen = ref<Set<string>>(new Set())
let hadRunning = false

function toggleError(id: string): void {
  const next = new Set(errorOpen.value)
  if (next.has(id)) next.delete(id)
  else next.add(id)
  errorOpen.value = next
}

const ACCEPT = '.md,.pdf,.docx,.png,.jpg,.jpeg,.mp4,.txt'

const summary = computed(() => {
  const docs = documents.value
  const totalQ = docs.reduce((sum, d) => sum + Number(d.question_count || 0), 0)
  const generating = docs.filter(d => d.generation_status === 'generating' || d.parse_status === 'parsing').length
  const ready = docs.filter(d => d.generation_status === 'completed').length
  return { docs: docs.length, totalQ, generating, ready }
})

/** 内部枚举 → 用户态。解析列终态是已解析；仅 parsing/pending 算处理中。 */
const VISIBLE_STATUS: Record<string, StatusKind> = {
  uploaded: 'pending_parse',
  parsing: 'processing',
  pending: 'processing',
  parsed: 'completed',
  chunked: 'completed',
  embedded: 'completed',
  pending_media: 'pending_media',
  idle: 'not_generated',
  generating: 'generating',
  completed: 'completed',
  failed: 'failed',
  paused: 'paused',
}

const PARSE_DONE = new Set(['parsed', 'chunked', 'embedded'])

const parseKind = (status: string): StatusKind => VISIBLE_STATUS[status] ?? 'pending_parse'
const generateKind = (status: string): StatusKind => VISIBLE_STATUS[status] ?? 'not_generated'
const parseLabel = (status: string): string | undefined =>
  PARSE_DONE.has(status) ? '已解析' : undefined

function formatStudyTime(value?: string | null): string {
  if (!value) return '未设置'
  return String(value).slice(0, 10)
}

function toDateText(ms: number | null): string | null {
  if (ms == null) return null
  const d = new Date(ms)
  const y = d.getFullYear()
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${y}-${m}-${day}`
}

/** 行数据预映射：模板只做展示，不做状态判断 */
const rows = computed<StudyTableRow[]>(() => documents.value.map(doc => {
  const st = statuses.value[String(doc.id)]
  return {
    id: String(doc.id),
    doc,
    filename: doc.filename,
    fileMeta: `${(doc.format || doc.file_format || 'file').toUpperCase()} · ${formatStudyTime(doc.study_time)}`,
    parseKind: parseKind(doc.parse_status),
    parseLabel: parseLabel(doc.parse_status),
    generateKind: generateKind(doc.generation_status),
    mode: st?.generation_mode_label || (
      doc.generation_mode === 'qa_extract' ? '原文抽取'
        : doc.generation_mode === 'llm' ? '模型出题' : ''
    ),
    questionCount: st?.question_count ?? doc.question_count ?? 0,
    progress: (doc.generation_status === 'generating' || doc.parse_status === 'parsing') ? (st?.progress ?? 0) : -1,
    errorText: st?.error_message || doc.error_message || '',
    hint: st?.hint || '',
  }
}))

function docOf(row: StudyTableRow): DocumentItem {
  return row.doc as DocumentItem
}
function kindOf(row: StudyTableRow, key: 'parseKind' | 'generateKind'): StatusKind {
  return row[key] as StatusKind ?? 'not_generated'
}
function textOf(row: StudyTableRow, key: string): string {
  return String(row[key] ?? '')
}
function progressOf(row: StudyTableRow): number {
  return Number(row.progress ?? 0)
}

const columns = [
  { key: 'filename', title: '文件名', width: 240 },
  { key: 'parse', title: '解析', width: 110 },
  { key: 'generate', title: '生成', width: 200 },
]

const moreOptions: DropdownOption[] = [
  { key: 'review', label: '复习题目' },
  { key: 'practice', label: '去练习' },
  { key: 'time', label: '设置学习时间' },
  { key: 'delete', label: '删除文档', props: { style: 'color: var(--danger)' } },
]

function primaryLabel(row: StudyTableRow): string {
  const status = docOf(row).generation_status
  if (status === 'generating') return '暂停'
  if (status === 'completed') return '练习'
  if (status === 'failed') return '重跑'
  if (status === 'paused') return '继续'
  return '生成题目'
}

function primaryDisabled(row: StudyTableRow): boolean {
  const doc = docOf(row)
  return Boolean(actionLoading.value[`pause-${doc.id}`] || actionLoading.value[`retry-${doc.id}`])
    || (doc.parse_status !== 'completed' && doc.parse_status !== 'parsed' && doc.parse_status !== 'chunked' && doc.parse_status !== 'embedded')
}

function primaryAction(row: StudyTableRow): void {
  const doc = docOf(row)
  if (doc.generation_status === 'generating') void pause(String(doc.id))
  else if (doc.generation_status === 'completed') void router.push({ name: 'practice', query: { doc_id: String(doc.id) } })
  else void retry(String(doc.id))
}

function onMore(key: string, row: StudyTableRow): void {
  const doc = docOf(row)
  if (key === 'review') void router.push({ name: 'review', query: { doc_id: String(doc.id) } })
  else if (key === 'practice') void router.push({ name: 'practice', query: { doc_id: String(doc.id) } })
  else if (key === 'time') void editStudyTime(doc)
  else if (key === 'delete') remove(String(doc.id), doc.filename)
}

async function refresh(silent = false): Promise<void> {
  try {
    await documentsStore.load(true)
    if (!silent) error.value = ''
  } catch (e) {
    if (!silent) error.value = e instanceof Error ? e.message : '加载失败'
  } finally {
    loading.value = false
  }
}

interface PollResult { stillRunning: boolean }

/** 单次拉取：原 pollStatuses 的一次迭代，终态判断交给 usePolling */
async function pollOnce(): Promise<PollResult> {
  await refresh(true)
  await Promise.all(documents.value.map(async doc => {
    if (!['uploaded', 'parsing'].includes(doc.parse_status) && doc.generation_status !== 'generating') return
    try {
      const st = await getDocumentStatus(doc.id)
      statuses.value[String(doc.id)] = st
      if (st?.generation_status || st?.parse_status) {
        const idx = documents.value.findIndex(d => String(d.id) === String(doc.id))
        const current = idx >= 0 ? documents.value[idx] : null
        if (current) {
          documents.value[idx] = {
            ...current,
            generation_status: st.generation_status ?? current.generation_status,
            parse_status: st.parse_status ?? current.parse_status,
            generation_mode: st.generation_mode ?? current.generation_mode,
            question_count: st.question_count ?? current.question_count,
            error_message: st.error_message ?? current.error_message,
          }
        }
      }
    } catch {
      // 单次失败由 usePolling 的退避逻辑接管
    }
  }))
  const stillRunning = documents.value.some(doc =>
    ['uploaded', 'parsing'].includes(doc.parse_status) || doc.generation_status === 'generating',
  )
  if (stillRunning) hadRunning = true
  return { stillRunning }
}

const polling = usePolling<PollResult>({
  task: pollOnce,
  target: listRef,
  intervalMs: 2000,
  isTerminal: result => !result.stillRunning,
  onTerminal: () => {
    void refresh(true)
    if (hadRunning) {
      terminalNotice.value = '所有解析与生成任务已结束'
      hadRunning = false
    }
  },
})

async function uploadFile(file: File): Promise<void> {
  uploading.value = true
  uploadPercent.value = 0
  error.value = ''
  try {
    await uploadDocument(file, percent => { uploadPercent.value = percent }, toDateText(uploadStudyTime.value))
    message.success('上传成功：' + file.name)
    await refresh(true)
    polling.refresh()
  } catch (e) {
    const detail = e instanceof Error ? e.message : '未知错误'
    error.value = '上传失败：' + detail
    message.error(error.value)
  } finally {
    uploading.value = false
    uploadPercent.value = 0
  }
}

function onSelect(files: File[]): void {
  if (files[0]) void uploadFile(files[0])
}

function handleUpload(event: Event): void {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (file) void uploadFile(file)
  input.value = ''
}

function pickUpload(): void {
  if (!uploading.value) filePicker.value?.click()
}

async function editStudyTime(row: DocumentItem): Promise<void> {
  const current = row.study_time ? String(row.study_time).slice(0, 10) : ''
  const input = window.prompt('设置学习时间（YYYY-MM-DD，清空则未归类）', current)
  if (input === null) return
  actionLoading.value[`study-${row.id}`] = true
  try {
    await updateDocumentStudyTime(row.id, input.trim() || null)
    message.success('学习时间已更新')
    await refresh(true)
  } catch (e) {
    message.error(e instanceof Error ? e.message : '更新失败')
  } finally {
    actionLoading.value[`study-${row.id}`] = false
  }
}

async function applyBatchStudyTime(): Promise<void> {
  if (!checkedKeys.value.length) {
    message.warning('请先勾选文档')
    return
  }
  try {
    await batchUpdateDocumentStudyTime(checkedKeys.value, toDateText(batchStudyTime.value))
    message.success('已批量更新学习时间')
    checkedKeys.value = []
    await refresh(true)
  } catch (e) {
    message.error(e instanceof Error ? e.message : '批量更新失败')
  }
}

function clearBatchStudyTime(): void {
  batchStudyTime.value = null
  void applyBatchStudyTime()
}

async function pause(id: string): Promise<void> {
  actionLoading.value[`pause-${id}`] = true
  try {
    await pauseDocument(id)
    message.success('已暂停生成')
    await refresh(true)
  } catch (e) {
    message.error(e instanceof Error ? e.message : '暂停失败')
  } finally {
    actionLoading.value[`pause-${id}`] = false
  }
}

async function retry(id: string): Promise<void> {
  actionLoading.value[`retry-${id}`] = true
  const before = documents.value.find(item => String(item.id) === id)?.generation_status
  try {
    await retryDocument(id)
    message.success(before === 'idle' || !before ? '已开始生成' : '已重新排队')
    await refresh(true)
    polling.refresh()
  } catch (e) {
    message.error(e instanceof Error ? e.message : '生成失败')
  } finally {
    actionLoading.value[`retry-${id}`] = false
  }
}

function remove(id: string, filename?: string): void {
  dialog.warning({
    title: '删除文档',
    content: `确定删除「${filename || id}」？将同时删除相关题目与答题记录，不可恢复。`,
    positiveText: '删除',
    negativeText: '取消',
    onPositiveClick: async () => {
      actionLoading.value[`delete-${id}`] = true
      try {
        await deleteDocument(id)
        message.success('文档已删除')
        await refresh(true)
      } catch (e) {
        message.error(e instanceof Error ? e.message : '删除失败')
      } finally {
        actionLoading.value[`delete-${id}`] = false
      }
    },
  })
}

onMounted(async () => {
  await refresh()
  polling.refresh()
})
</script>

<template>
  <section class="page">
    <header class="page-head">
      <div>
        <h1 class="page-title">知识库</h1>
        <p class="page-desc">上传资料后自动解析并生成题目；问答手册会整份抽取，普通文档由模型出题</p>
      </div>
    </header>

    <n-alert v-if="error" type="error" class="alert">{{ error }}</n-alert>
    <span class="sr-only" role="status" aria-live="polite">{{ terminalNotice }}</span>

    <div class="stat-row">
      <div class="stat-card">
        <div class="stat-label">资料</div>
        <div class="stat-value num">{{ summary.docs }}</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">题目总数</div>
        <div class="stat-value num">{{ summary.totalQ }}</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">已完成</div>
        <div class="stat-value num">{{ summary.ready }}</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">处理中</div>
        <div class="stat-value num">{{ summary.generating }}</div>
        <div v-if="summary.generating" class="stat-note">解析或出题进行中</div>
      </div>
    </div>

    <UploadZone
      class="upload-panel"
      :accept="ACCEPT"
      :uploading="uploading"
      :progress="uploadPercent"
      :error="error"
      @select="onSelect"
    >
      <template #actions>
        <n-date-picker v-model:value="uploadStudyTime" type="date" clearable placeholder="学习时间" class="study-picker" />
        <n-button type="primary" :loading="uploading" @click="pickUpload">{{ uploading ? '上传中' : '选择文件' }}</n-button>
      </template>
    </UploadZone>

    <div class="panel">
      <div class="panel-head">
        <span class="panel-title">资料列表</span>
        <span class="panel-subtitle">共 {{ documents.length }} 份<span class="scroll-hint"> · 左右滑动查看</span></span>
      </div>
      <div ref="listRef" class="panel-body flush">
        <StudyTable
          :columns="columns"
          :rows="rows"
          selectable
          v-model:selected-keys="checkedKeys"
          :loading="loading"
          :scroll-x="980"
          :height="560"
          empty-text="还没有资料"
        >
          <template #batch>
            <div v-if="checkedKeys.length" class="batch-bar">
              <span class="batch-count">已选 {{ checkedKeys.length }} 份</span>
              <n-date-picker v-model:value="batchStudyTime" type="date" clearable placeholder="批量设置学习时间" class="study-picker" />
              <n-button size="small" secondary @click="applyBatchStudyTime">应用到勾选</n-button>
              <n-button size="small" quaternary @click="clearBatchStudyTime">清空勾选学习时间</n-button>
              <n-button size="small" quaternary @click="checkedKeys = []">取消选择</n-button>
            </div>
          </template>

          <template #cell-filename="{ row }">
            <div class="file-cell">
              <div class="file-name">{{ textOf(row, 'filename') }}</div>
              <div class="file-meta">{{ textOf(row, 'fileMeta') }}</div>
            </div>
          </template>

          <template #cell-parse="{ row }">
            <StatusIndicator
              :status="kindOf(row, 'parseKind')"
              :label="textOf(row, 'parseLabel') || undefined"
            />
          </template>

          <template #cell-generate="{ row }">
            <div class="gen-cell">
              <StatusIndicator :status="kindOf(row, 'generateKind')" :label="kindOf(row, 'generateKind') === 'generating' ? `生成中 ${textOf(row, 'questionCount')} 题` : undefined" />
              <span v-if="textOf(row, 'mode')" class="meta-line">{{ textOf(row, 'mode') }}</span>
              <span v-if="Number(row.questionCount) > 0 && kindOf(row, 'generateKind') !== 'generating'" class="meta-line">{{ row.questionCount }} 题</span>
              <n-progress
                v-if="progressOf(row) >= 0"
                type="line"
                :percentage="progressOf(row)"
                :height="2"
                :show-indicator="false"
                class="gen-progress"
              />
              <span v-if="kindOf(row, 'generateKind') === 'generating' && textOf(row, 'hint')" class="meta-line">{{ textOf(row, 'hint') }}</span>
              <span v-if="textOf(row, 'errorText')" class="error-reason">
                <button
                  type="button"
                  class="reason-btn"
                  :aria-expanded="errorOpen.has(String(row.id))"
                  :aria-controls="`error-${row.id}`"
                  @click="toggleError(String(row.id))"
                >查看原因</button>
                <span v-if="errorOpen.has(String(row.id))" :id="`error-${row.id}`" class="err-line" :title="textOf(row, 'errorText')">
                  {{ textOf(row, 'errorText') }}
                </span>
              </span>
            </div>
          </template>

          <template #row-actions="{ row }">
            <n-button
              size="small"
              :type="kindOf(row, 'generateKind') === 'completed' ? 'primary' : 'default'"
              :disabled="primaryDisabled(row)"
              @click="primaryAction(row)"
            >
              {{ primaryLabel(row) }}
            </n-button>
            <n-dropdown trigger="click" :options="moreOptions" @select="key => onMore(String(key), row)">
              <button type="button" class="more-btn" :aria-label="`更多操作：${textOf(row, 'filename')}`">⋯ 更多</button>
            </n-dropdown>
          </template>

          <template #empty>
            <EmptyState
              title="还没有资料"
              description="上传一份文档，即可自动解析并生成复习题目。"
              action-label="选择文件"
              compact
              @action="pickUpload"
            />
          </template>
        </StudyTable>
      </div>
    </div>

    <input
      ref="filePicker"
      class="sr-only"
      type="file"
      :accept="ACCEPT"
      @change="handleUpload"
    >
  </section>
</template>

<style scoped>
.alert { margin-bottom: var(--space-4); }
.upload-panel { margin-bottom: var(--space-8); }
.study-picker { width: 160px; }

.batch-bar {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  flex-wrap: wrap;
  padding: var(--space-3) var(--space-4);
  margin-bottom: var(--space-3);
  border-left: 2px solid var(--brand);
  border-radius: var(--radius-control);
  background: var(--brand-soft);
}

.batch-count {
  font-size: var(--fs-caption);
  font-weight: var(--fw-caption);
  color: var(--text-primary);
}

.file-cell { min-width: 0; }
.file-name { font-weight: var(--fw-h3); line-height: 1.4; color: var(--text-primary); }
.file-meta {
  margin-top: var(--space-1);
  font-size: var(--fs-caption);
  color: var(--text-tertiary);
}

.gen-cell { display: flex; flex-direction: column; gap: var(--space-1); min-width: 0; }
.meta-line,
.err-line {
  display: block;
  max-width: 180px;
  font-size: var(--fs-caption);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.meta-line { color: var(--text-tertiary); }
.err-line { color: var(--danger); white-space: normal; }
.reason-btn {
  min-height: 44px;
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--danger);
  font-size: var(--fs-caption);
  cursor: pointer;
}
.reason-btn:focus-visible { outline: none; box-shadow: var(--focus-ring); }
.gen-progress { width: 140px; }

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

.sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  white-space: nowrap;
  border: 0;
}
</style>
