<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { NDrawer, NDrawerContent } from 'naive-ui'
import EmptyState from '@/components/base/EmptyState.vue'
import { useFocusReturn } from '@/composables/useFocusReturn'

export interface SourceChunk {
  id: string
  text: string
  docName?: string
  chapter?: string
  /** 当前切片：brand-soft + 左 2px brand */
  highlight?: boolean
}

export interface SourceDockProps {
  /** 显示态，支持 v-model:open */
  open: boolean
  chunks: SourceChunk[]
  title?: string
  /** 当前切片 id，优先于 chunk.highlight */
  activeChunkId?: string
  loading?: boolean
  error?: string
}

const props = withDefaults(defineProps<SourceDockProps>(), {
  title: '原文内容',
  activeChunkId: '',
  loading: false,
  error: '',
})

const emit = defineEmits<{
  (e: 'update:open', value: boolean): void
  (e: 'close'): void
  /** 点击切片：跳回原文 */
  (e: 'jump', chunkId: string): void
  (e: 'view-full'): void
  (e: 'retry'): void
}>()

/** ≥1200 用普通 aside 停靠栏；<1200 用全屏 Drawer（裁定 5 / 3.5） */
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

const focusReturn = useFocusReturn()
watch(
  () => props.open,
  (open, wasOpen) => {
    if (open && !isWide.value) focusReturn.capture()
    if (!open && wasOpen && !isWide.value) focusReturn.restore()
  },
)

const drawerShow = computed({
  get: () => props.open,
  set: (value: boolean) => {
    if (!value) emit('close')
    emit('update:open', value)
  },
})

function isHighlighted(chunk: SourceChunk): boolean {
  return Boolean(chunk.highlight || (props.activeChunkId && chunk.id === props.activeChunkId))
}

function requestClose(): void {
  emit('close')
  emit('update:open', false)
}
</script>

<template>
  <aside v-if="isWide && props.open" class="source-dock" :aria-label="props.title">
    <header class="dock-head">
      <slot name="header">
        <h2 class="dock-title">{{ props.title }}</h2>
      </slot>
      <button type="button" class="close-btn" aria-label="收起原文" @click="requestClose">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" aria-hidden="true">
          <path d="M6 6l12 12" />
          <path d="M18 6 6 18" />
        </svg>
      </button>
    </header>

    <div class="dock-body" :aria-busy="props.loading">
      <div v-if="props.error" class="dock-error">
        <span>{{ props.error }}</span>
        <button type="button" class="text-action" @click="emit('retry')">重试</button>
      </div>

      <template v-else-if="props.loading">
        <div v-for="n in 3" :key="n" class="chunk chunk--skeleton" aria-hidden="true" />
      </template>

      <slot v-else-if="!props.chunks.length" name="empty">
        <EmptyState
          compact
          title="没有找到本题的原文片段"
          description="可以尝试查看整篇文档。"
          action-label="查看整篇文档"
          @action="emit('view-full')"
        />
      </slot>

      <template v-else>
        <button
          v-for="chunk in props.chunks"
          :key="chunk.id"
          type="button"
          class="chunk"
          :class="{ 'is-highlight': isHighlighted(chunk) }"
          @click="emit('jump', chunk.id)"
        >
          <span v-if="chunk.docName || chunk.chapter" class="chunk-meta">
            {{ chunk.docName }}<template v-if="chunk.chapter"> · {{ chunk.chapter }}</template>
          </span>
          <span class="chunk-text">{{ chunk.text }}</span>
        </button>
      </template>
    </div>

    <footer v-if="$slots.footer" class="dock-foot"><slot name="footer" /></footer>
  </aside>

  <n-drawer
    v-else-if="!isWide"
    v-model:show="drawerShow"
    placement="right"
    width="100vw"
    :show-mask="true"
    :trap-focus="true"
    :auto-focus="true"
    :close-on-esc="true"
    :block-scroll="true"
  >
    <n-drawer-content :title="props.title" closable @close="requestClose">
      <div class="dock-body" :aria-busy="props.loading">
        <div v-if="props.error" class="dock-error">
          <span>{{ props.error }}</span>
          <button type="button" class="text-action" @click="emit('retry')">重试</button>
        </div>
        <template v-else-if="props.loading">
          <div v-for="n in 3" :key="n" class="chunk chunk--skeleton" aria-hidden="true" />
        </template>
        <slot v-else-if="!props.chunks.length" name="empty">
          <EmptyState
            compact
            title="没有找到本题的原文片段"
            description="可以尝试查看整篇文档。"
            action-label="查看整篇文档"
            @action="emit('view-full')"
          />
        </slot>
        <template v-else>
          <button
            v-for="chunk in props.chunks"
            :key="chunk.id"
            type="button"
            class="chunk"
            :class="{ 'is-highlight': isHighlighted(chunk) }"
            @click="emit('jump', chunk.id)"
          >
            <span v-if="chunk.docName || chunk.chapter" class="chunk-meta">
              {{ chunk.docName }}<template v-if="chunk.chapter"> · {{ chunk.chapter }}</template>
            </span>
            <span class="chunk-text">{{ chunk.text }}</span>
          </button>
        </template>
      </div>
    </n-drawer-content>
  </n-drawer>
</template>

<style scoped>
/* 桌面：普通文档流 aside，无 mask / 无 trap / 不锁滚动；宽度 560 由 grid 列或本组件约束 */
.source-dock {
  position: sticky;
  top: 0;
  display: flex;
  flex-direction: column;
  width: 560px;
  max-width: 100%;
  height: 100vh;
  overflow: hidden;
  border-left: 1px solid var(--border);
  background: var(--surface);
}

.dock-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
  min-height: 52px;
  padding: 0 var(--space-4);
  border-bottom: 1px solid var(--border);
}

.dock-title {
  margin: 0;
  font-size: var(--fs-h3);
  line-height: var(--lh-h3);
  font-weight: var(--fw-h3);
  color: var(--text-primary);
}

.close-btn {
  position: relative;
  display: inline-grid;
  place-items: center;
  flex: none;
  width: 32px;
  height: 32px;
  padding: 0;
  border: 0;
  border-radius: var(--radius-pill);
  background: transparent;
  color: var(--text-secondary);
  cursor: pointer;
  transition: background-color var(--dur-fast) var(--ease), color var(--dur-fast) var(--ease);
}

.close-btn::before {
  content: '';
  position: absolute;
  inset: -6px;
}

.close-btn:hover {
  background: var(--surface-hover);
  color: var(--text-primary);
}

.close-btn:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.close-btn svg {
  width: 16px;
  height: 16px;
}

.dock-body {
  flex: 1;
  min-height: 0;
  padding: var(--space-4);
  overflow-y: auto;
}

.dock-foot {
  padding: var(--space-3) var(--space-4);
  border-top: 1px solid var(--border-subtle);
}

.chunk {
  display: block;
  width: 100%;
  padding: var(--space-4);
  border: 0;
  border-bottom: 1px solid var(--border-subtle);
  border-radius: var(--radius-control);
  background: var(--surface-sunken);
  color: var(--text-secondary);
  font: inherit;
  text-align: left;
  cursor: pointer;
  transition: background-color var(--dur-fast) var(--ease);
}

.chunk:hover {
  background: var(--surface-hover);
}

.chunk:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.chunk.is-highlight {
  padding-left: calc(var(--space-4) - 2px);
  border-left: 2px solid var(--brand);
  background: var(--brand-soft);
}

.chunk--skeleton {
  height: 96px;
  margin-bottom: var(--space-3);
  background: var(--skeleton-base);
  cursor: default;
}

.chunk-meta {
  display: block;
  margin-bottom: var(--space-1);
  font-size: var(--fs-caption);
  line-height: var(--lh-caption);
  color: var(--text-tertiary);
}

.chunk-text {
  display: block;
  font-size: var(--fs-body-sm);
  line-height: 1.7;
  overflow-wrap: anywhere;
}

.dock-error {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
  padding: var(--space-3) var(--space-4);
  border: 1px solid var(--danger-border);
  border-radius: var(--radius-control);
  background: var(--danger-soft);
  color: var(--danger);
  font-size: var(--fs-body-sm);
}

.text-action {
  min-height: 44px;
  padding: 0 var(--space-2);
  border: 0;
  background: transparent;
  color: var(--brand-text);
  font-size: var(--fs-body-sm);
  cursor: pointer;
}

.text-action:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

:deep(.n-drawer-content) {
  border-radius: var(--radius-overlay) var(--radius-overlay) 0 0;
}
</style>
