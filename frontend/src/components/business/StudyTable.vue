<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import EmptyState from '@/components/base/EmptyState.vue'

export interface StudyTableColumn {
  key: string
  title: string
  /** 最小列宽（px），用于 lg 档 scroll-x */
  width?: number
  align?: 'left' | 'right'
}

export type StudyTableRow = Record<string, unknown>

export interface StudyTableProps {
  columns: StudyTableColumn[]
  rows: StudyTableRow[]
  /** 行主键字段名，默认 id */
  rowKey?: string
  selectable?: boolean
  /** 勾选行主键，支持 v-model:selectedKeys */
  selectedKeys?: string[]
  loading?: boolean
  emptyText?: string
  /** lg 档横向滚动最小宽度，默认 980 */
  scrollX?: number
  /** 滚动容器高度；给出后表头 sticky 生效 */
  height?: number
}

const props = withDefaults(defineProps<StudyTableProps>(), {
  rowKey: 'id',
  selectable: false,
  selectedKeys: () => [],
  loading: false,
  emptyText: '暂无数据',
  scrollX: 980,
  height: undefined,
})

const emit = defineEmits<{
  (e: 'update:selectedKeys', keys: string[]): void
  (e: 'selection-change', keys: string[]): void
  (e: 'row-click', row: StudyTableRow): void
}>()

/** ≥1200 表格；md/sm/xs 直接转卡片列表，不做双轴滚动（裁定 6） */
const isWide = ref(false)
let mediaQuery: MediaQueryList | null = null
function syncViewport(event: MediaQueryListEvent): void {
  isWide.value = event.matches
}
onMounted(() => {
  mediaQuery = window.matchMedia('(min-width: 1200px)')
  isWide.value = mediaQuery.matches
  mediaQuery.addEventListener('change', syncViewport)
})
onBeforeUnmount(() => {
  mediaQuery?.removeEventListener('change', syncViewport)
})

const primaryColumn = computed(() => props.columns[0])
const restColumns = computed(() => props.columns.slice(1))

function keyOf(row: StudyTableRow): string {
  return String(row[props.rowKey] ?? '')
}

function cellValue(row: StudyTableRow, key: string): string {
  const value = row[key]
  return value === null || value === undefined || value === '' ? '—' : String(value)
}

function toggleRow(row: StudyTableRow, checked: boolean): void {
  const key = keyOf(row)
  const next = new Set(props.selectedKeys)
  if (checked) next.add(key)
  else next.delete(key)
  const keys = [...next]
  emit('update:selectedKeys', keys)
  emit('selection-change', keys)
}
</script>

<template>
  <div class="study-table">
    <slot name="batch" />

    <template v-if="isWide">
      <div
        v-if="!props.loading && props.rows.length"
        class="table-scroll"
        tabindex="0"
        role="region"
        aria-label="数据表格，可横向滚动"
        :style="{ maxHeight: props.height ? `${props.height}px` : undefined }"
      >
        <table :style="{ minWidth: `${props.scrollX}px` }">
          <thead>
            <tr>
              <th v-if="props.selectable" class="col-check is-sticky-first" scope="col">
                <span class="sr-only">选择</span>
              </th>
              <th
                v-for="(col, index) in props.columns"
                :key="col.key"
                scope="col"
                :class="[
                  { 'is-sticky-first': !props.selectable && index === 0 },
                  col.align === 'right' ? 'align-right' : 'align-left',
                ]"
                :style="col.width ? { minWidth: `${col.width}px` } : undefined"
              >
                {{ col.title }}
              </th>
              <th v-if="$slots['row-actions']" scope="col" class="col-actions">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="row in props.rows"
              :key="keyOf(row)"
              @click="emit('row-click', row)"
            >
              <td v-if="props.selectable" class="col-check is-sticky-first">
                <input
                  type="checkbox"
                  :aria-label="`选择 ${primaryColumn ? cellValue(row, primaryColumn.key) : keyOf(row)}`"
                  :checked="props.selectedKeys.includes(keyOf(row))"
                  @click.stop
                  @change="toggleRow(row, ($event.target as HTMLInputElement).checked)"
                >
              </td>
              <td
                v-for="(col, index) in props.columns"
                :key="col.key"
                :class="[
                  { 'is-sticky-first': !props.selectable && index === 0 },
                  col.align === 'right' ? 'align-right num' : 'align-left',
                ]"
              >
                <slot :name="`cell-${col.key}`" :row="row" :value="row[col.key]">
                  {{ cellValue(row, col.key) }}
                </slot>
              </td>
              <td v-if="$slots['row-actions']" class="col-actions" @click.stop>
                <slot name="row-actions" :row="row" />
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <div v-else-if="props.loading" class="table-scroll" aria-busy="true" :style="{ maxHeight: props.height ? `${props.height}px` : undefined }">
        <table :style="{ minWidth: `${props.scrollX}px` }">
          <thead>
            <tr>
              <th v-if="props.selectable" class="col-check" scope="col" />
              <th v-for="col in props.columns" :key="col.key" scope="col">{{ col.title }}</th>
              <th v-if="$slots['row-actions']" scope="col">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="n in 5" :key="n" class="skeleton-row">
              <td v-for="m in props.columns.length + 1" :key="m">
                <span class="skeleton-bar" />
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <slot v-else name="empty">
        <EmptyState compact :title="props.emptyText" />
      </slot>
    </template>

    <div v-else class="card-list">
      <template v-if="props.loading">
        <div v-for="n in 3" :key="n" class="row-card is-skeleton" aria-hidden="true">
          <span class="skeleton-bar" />
        </div>
      </template>
      <template v-else-if="props.rows.length">
        <article v-for="row in props.rows" :key="keyOf(row)" class="row-card">
          <header class="row-card-head">
            <input
              v-if="props.selectable"
              type="checkbox"
              :aria-label="`选择 ${primaryColumn ? cellValue(row, primaryColumn.key) : keyOf(row)}`"
              :checked="props.selectedKeys.includes(keyOf(row))"
              @change="toggleRow(row, ($event.target as HTMLInputElement).checked)"
            >
            <span class="row-primary">
              <slot
                :name="`cell-${primaryColumn?.key ?? 'id'}`"
                :row="row"
                :value="primaryColumn ? row[primaryColumn.key] : undefined"
              >
                {{ primaryColumn ? cellValue(row, primaryColumn.key) : keyOf(row) }}
              </slot>
            </span>
            <div class="row-actions"><slot name="row-actions" :row="row" /></div>
          </header>
          <div v-if="restColumns.length" class="row-fields">
            <div v-for="col in restColumns" :key="col.key" class="row-field">
              <span class="field-label">{{ col.title }}</span>
              <span class="field-value">
                <slot :name="`cell-${col.key}`" :row="row" :value="row[col.key]">
                  {{ cellValue(row, col.key) }}
                </slot>
              </span>
            </div>
          </div>
        </article>
      </template>
      <slot v-else name="empty">
        <EmptyState compact :title="props.emptyText" />
      </slot>
    </div>
  </div>
</template>

<style scoped>
/* 表格：行 52 / 表头 40 / padding 0 16 / 仅底 1px / 无竖线无斑马；hover sunken */
.table-scroll {
  overflow: auto;
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-card);
  background: var(--surface);
}

.table-scroll:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

table {
  width: 100%;
  border-collapse: separate;
  border-spacing: 0;
}

th,
td {
  padding: 0 var(--space-4);
  text-align: left;
  vertical-align: middle;
  border-bottom: 1px solid var(--border-subtle);
}

th {
  position: sticky;
  top: 0;
  z-index: 2;
  height: 40px;
  background: var(--surface);
  font-size: var(--fs-caption);
  line-height: var(--lh-caption);
  font-weight: var(--fw-caption);
  color: var(--text-tertiary);
  white-space: nowrap;
}

td {
  height: 52px;
  font-size: var(--fs-body);
  color: var(--text-primary);
}

tbody tr:hover td {
  background: var(--surface-sunken);
}

.is-sticky-first {
  position: sticky;
  left: 0;
  z-index: 1;
  background: var(--surface);
}

th.is-sticky-first {
  z-index: 3;
}

tbody tr:hover .is-sticky-first {
  background: var(--surface-sunken);
}

.col-check {
  width: 44px;
  padding: 0;
  text-align: center;
}

.col-check input {
  width: 16px;
  height: 16px;
  margin: 0;
  accent-color: var(--brand);
  cursor: pointer;
}

.col-actions {
  white-space: nowrap;
}

.align-right {
  text-align: right;
}

.num {
  font-family: var(--font-mono);
  font-variant-numeric: tabular-nums lining-nums;
}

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

.skeleton-bar {
  display: block;
  width: 60%;
  height: 12px;
  border-radius: var(--radius-pill);
  background: var(--skeleton-base);
}

/* md/sm/xs：每张 L2 卡，字段纵向排列；勾选框与文件名常驻首行 */
.card-list {
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
}

.row-card {
  padding: var(--space-4);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-card);
  background: var(--surface);
}

.row-card.is-skeleton {
  height: 84px;
}

.row-card-head {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  min-height: 44px;
}

.row-card-head input {
  flex: none;
  width: 16px;
  height: 16px;
  accent-color: var(--brand);
}

.row-primary {
  flex: 1;
  min-width: 0;
  font-size: var(--fs-body);
  font-weight: var(--fw-h3);
  color: var(--text-primary);
  overflow-wrap: anywhere;
}

.row-actions {
  display: flex;
  flex: none;
  align-items: center;
  gap: var(--space-2);
}

.row-fields {
  margin-top: var(--space-3);
  padding-top: var(--space-3);
  border-top: 1px solid var(--border-subtle);
}

.row-field {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--space-3);
  min-height: 32px;
  font-size: var(--fs-body-sm);
}

.field-label {
  flex: none;
  color: var(--text-tertiary);
}

.field-value {
  min-width: 0;
  text-align: right;
  color: var(--text-secondary);
  overflow-wrap: anywhere;
}
</style>
