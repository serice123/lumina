<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { NAlert, NButton, useDialog, useMessage } from 'naive-ui'
import {
  EmptyState,
  StatusIndicator,
  StudyTable,
  type StudyTableColumn,
  type StudyTableRow,
} from '@/components'
import { useFocusReturn } from '@/composables/useFocusReturn'
import { listWrongItems, markMastered as markMasteredApi, removeWrongItem } from '@/api/wrong'
import { questionStem, questionType } from '@/types/api'
import type { WrongItem } from '@/types/api'

const message = useMessage()
const dialog = useDialog()
const router = useRouter()
const focusReturn = useFocusReturn()
const listBody = ref<HTMLElement | null>(null)

const items = ref<WrongItem[]>([])
const dueOnly = ref(false)
const error = ref('')
const loading = ref(true)

const openCount = computed(() => items.value.filter(i => !i.mastered).length)

const typeLabel: Record<string, string> = { qa: '问答', fill_blank: '填空', choice: '选择' }

/** 内部复习阶段枚举收敛为用户可读文案，禁止把 stage_1 暴露给界面。 */
const STAGE_LABEL: Record<string, string> = {
  stage_1: '初学',
  stage_2: '巩固',
  stage_3: '临近掌握',
  mastered: '已掌握',
}

function stageLabel(item: WrongItem): string {
  if (item.mastered) return STAGE_LABEL['mastered'] ?? '已掌握'
  return STAGE_LABEL[String(item.stage)] ?? '待复习'
}

interface WrongRow {
  [key: string]: unknown
  id: string
  stem: string
  meta: string
  wrong_count: number
  stage: string
  next_review_at: string
  mastered: boolean
}

function asWrongRow(row: StudyTableRow): WrongRow {
  return row as WrongRow
}

function formatDate(value: string): string {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })
}

const rows = computed<WrongRow[]>(() => items.value.map(item => ({
  id: String(item.id),
  stem: item.question ? questionStem(item.question) : String(item.question_id),
  meta: item.question
    ? (typeLabel[questionType(item.question)] || questionType(item.question))
    : '题目',
  wrong_count: item.wrong_count,
  stage: stageLabel(item),
  next_review_at: formatDate(item.next_review_at),
  mastered: item.mastered,
})))

const queueRows = computed(() => rows.value.filter(row => !row.mastered))

const columns: StudyTableColumn[] = [
  { key: 'stem', title: '题目', width: 280 },
  { key: 'stage', title: '阶段', width: 120 },
  { key: 'next_review_at', title: '下次复习', width: 160 },
]

function failureText(e: unknown, fallback: string): string {
  return e instanceof Error ? e.message : fallback
}

async function refresh() {
  loading.value = true
  try {
    items.value = await listWrongItems({ due_only: dueOnly.value, page_size: 100 })
    error.value = ''
  } catch (e) {
    error.value = failureText(e, '加载错题失败')
  } finally {
    loading.value = false
  }
}

function toggleDue() {
  dueOnly.value = !dueOnly.value
  void refresh()
}

/** 乐观更新：失败后恢复原状态点与阶段，并给出可重试的 Toast。 */
async function markMastered(row: WrongRow) {
  const item = items.value.find(i => String(i.id) === row.id)
  if (!item || item.mastered) return
  const previousMastered = item.mastered
  const previousStage = item.stage
  item.mastered = true
  item.stage = 'mastered'
  try {
    await markMasteredApi(item.id)
    message.success('已标记掌握')
  } catch (e) {
    item.mastered = previousMastered
    item.stage = previousStage
    message.error(`标记失败：${failureText(e, '操作失败')}，状态已恢复，可重试`)
  }
}

function remove(row: WrongRow) {
  const item = items.value.find(i => String(i.id) === row.id)
  if (!item) return
  focusReturn.capture()
  const shortStem = row.stem.length > 32 ? `${row.stem.slice(0, 32)}…` : row.stem
  dialog.warning({
    title: '移除错题',
    content: `确定移除「${shortStem}」吗？此操作不可撤销。`,
    positiveText: '移除',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        await removeWrongItem(item.id)
        const removedIndex = items.value.findIndex(i => i.id === item.id)
        items.value = items.value.filter(i => i.id !== item.id)
        message.success('错题已移除')
        // 触发按钮已卸载：先清掉旧的焦点引用，再把焦点移到删除位置下一行。
        focusReturn.restore()
        await nextTick()
        const container = listBody.value
        if (!container) return true
        const actions = Array.from(container.querySelectorAll<HTMLButtonElement>('.text-action.danger'))
        if (!actions.length) {
          container.focus()
          return true
        }
        const targetIndex = removedIndex >= 0 ? Math.min(removedIndex, actions.length - 1) : 0
        actions[targetIndex]?.focus()
        return true
      } catch (e) {
        // 失败时保留弹窗与输入焦点，用户可直接重试；关闭时由 onClose 归还焦点。
        message.error(`移除失败：${failureText(e, '操作失败')}，可重试`)
        return false
      }
    },
    onNegativeClick: () => { focusReturn.restore() },
    onClose: () => { focusReturn.restore() },
  })
}

function goPractice() {
  void router.push({ name: 'practice', query: { wrong_only: '1' } })
}

onMounted(refresh)
</script>

<template>
  <section class="page">
    <header class="page-head">
      <div>
        <h1 class="page-title">错题本</h1>
        <p class="page-desc">按复习阶段回顾做错的题，掌握了就标记归档</p>
      </div>
      <div class="page-actions">
        <n-button size="small" :type="dueOnly ? 'primary' : 'default'" @click="toggleDue">
          {{ dueOnly ? '只看待复习' : '全部错题' }}
        </n-button>
        <n-button size="small" type="primary" secondary :disabled="!openCount" @click="goPractice">
          去练错题
        </n-button>
      </div>
    </header>

    <div class="stat-row compact">
      <div class="stat-card">
        <div class="stat-label">当前列表</div>
        <div class="stat-value">{{ items.length }}</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">未掌握</div>
        <div class="stat-value">{{ openCount }}</div>
      </div>
    </div>

    <n-alert v-if="error" type="error" class="alert" role="alert">
      {{ error }}
      <n-button size="small" quaternary @click="refresh">重试</n-button>
    </n-alert>

    <div class="wrong-layout">
      <div class="panel">
        <div class="panel-head">
          <span class="panel-title">{{ dueOnly ? '待复习错题' : '全部错题' }}</span>
          <span class="panel-subtitle">共 {{ items.length }} 题<span class="scroll-hint"> · 左右滑动查看</span></span>
        </div>
        <div ref="listBody" class="panel-body flush" tabindex="-1" aria-label="错题列表">
          <StudyTable
            :columns="columns"
            :rows="rows"
            row-key="id"
            :loading="loading"
            :scroll-x="860"
            empty-text="错题本是空的"
          >
            <template #cell-stem="{ row }">
              <span class="q-cell">
                <span class="q-stem" :title="asWrongRow(row).stem">{{ asWrongRow(row).stem }}</span>
                <span class="q-meta">{{ asWrongRow(row).meta }}</span>
              </span>
            </template>
            <template #cell-stage="{ row }">
              <StatusIndicator
                :status="asWrongRow(row).mastered ? 'mastered' : 'to_review'"
                :label="asWrongRow(row).stage"
              />
            </template>
            <template #cell-next_review_at="{ value }">
              <span class="num date">{{ value }}</span>
            </template>
            <template #row-actions="{ row }">
              <button
                type="button"
                class="text-action"
                :disabled="asWrongRow(row).mastered"
                :aria-label="`标记已掌握：${asWrongRow(row).stem}`"
                @click="markMastered(asWrongRow(row))"
              >标记已掌握</button>
              <button
                type="button"
                class="text-action danger"
                :aria-label="`移除错题：${asWrongRow(row).stem}`"
                @click="remove(asWrongRow(row))"
              >移除</button>
            </template>
            <template #empty>
              <EmptyState
                title="错题本是空的"
                description="答错的题会自动进来，也可以去练习页主动练错题"
                action-label="去练习"
                @action="goPractice"
              />
            </template>
          </StudyTable>
        </div>
      </div>

      <aside class="panel queue-panel" aria-label="复习队列">
        <div class="panel-head">
          <span class="panel-title">复习队列</span>
          <span class="panel-subtitle">{{ queueRows.length }} 题待复习</span>
        </div>
        <p v-if="loading" class="queue-placeholder" aria-busy="true">复习队列加载中…</p>
        <EmptyState
          v-else-if="!queueRows.length"
          compact
          title="本轮已复习完"
          description="当前没有待复习的错题"
        />
        <ol v-else class="queue-list">
          <li
            v-for="(row, index) in queueRows"
            :key="row.id"
            class="queue-row"
            :aria-label="`第 ${index + 1} 题：${row.stem}`"
          >
            <span class="q-no" aria-hidden="true">{{ index + 1 }}</span>
            <span class="queue-stem" :title="row.stem">{{ row.stem }}</span>
            <StatusIndicator status="to_review" :label="row.stage || '待复习'" />
          </li>
        </ol>
      </aside>
    </div>
  </section>
</template>

<style scoped>
.stat-row.compact {
  grid-template-columns: repeat(2, minmax(0, 1fr));
}
.alert { margin-bottom: var(--space-4); }

/* xl/lg 主列表 + 320 辅队列；md 以下上下堆叠 */
.wrong-layout {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 320px;
  gap: var(--space-4);
  align-items: start;
}
@media (max-width: 1199px) {
  .wrong-layout { grid-template-columns: minmax(0, 1fr); }
}

.queue-panel {
  border: 1px solid var(--border);
  background: var(--surface);
}
.queue-placeholder {
  margin: 0;
  padding: var(--space-6) var(--space-4);
  font-size: var(--fs-caption);
  color: var(--text-tertiary);
}
.queue-list {
  margin: 0;
  padding: 0;
  list-style: none;
}
.queue-row {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  min-height: 52px;
  padding: var(--space-3) var(--space-4);
  background: var(--surface-sunken);
  border-bottom: 1px solid var(--border-subtle);
}
.queue-row:last-child { border-bottom: 0; }
.q-no {
  flex: none;
  width: 24px;
  font-size: var(--fs-caption);
  color: var(--text-tertiary);
}
.queue-stem {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: var(--fs-body-sm);
  color: var(--text-primary);
}

.q-cell {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}
.q-stem {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.q-meta {
  font-size: var(--fs-caption);
  color: var(--text-tertiary);
}
.date { color: var(--text-secondary); }

.text-action {
  position: relative;
  height: 32px;
  padding: 0 var(--space-2);
  border: 0;
  background: transparent;
  color: var(--text-secondary);
  font-size: var(--fs-caption);
  cursor: pointer;
  transition: color var(--dur-fast) var(--ease);
}
/* 视觉 32px，热区透明扩至 ≥44px */
.text-action::before {
  content: '';
  position: absolute;
  inset: -6px -4px;
}
.text-action:hover { color: var(--brand-text); }
.text-action.danger { color: var(--danger); }
.text-action:disabled {
  color: var(--text-disabled);
  cursor: not-allowed;
}
</style>
