<script setup lang="ts">
import CollapseToggle from '@/components/base/CollapseToggle.vue'
import StatusIndicator, { type StatusKind } from '@/components/base/StatusIndicator.vue'

export interface QuestionStemBarProps {
  /** 题干文本；也可用 default slot 覆盖 */
  stem: string
  /** 掌握/作答状态，显示在题干上方左侧 */
  status?: StatusKind
  statusLabel?: string
  /** 右侧元信息（题型、来源文档名等） */
  meta?: string
  /** 传入即显示展开控件，支持 v-model:expanded */
  expanded?: boolean
  /** 展开控件所控制内容的 id */
  controls?: string
  /** 题干字级：练习页 h1(22/650) 为唯一阅读焦点，题目复习页默认 h2(16/600) */
  size?: 'h1' | 'h2'
}

const props = withDefaults(defineProps<QuestionStemBarProps>(), {
  status: undefined,
  statusLabel: '',
  meta: '',
  expanded: undefined,
  controls: '',
  size: 'h2',
})

const emit = defineEmits<{
  (e: 'update:expanded', value: boolean): void
  (e: 'toggle', value: boolean): void
}>()

function onExpanded(next: boolean): void {
  emit('update:expanded', next)
  emit('toggle', next)
}
</script>

<template>
  <article class="stem-bar">
    <header class="stem-head">
      <div class="stem-head-left">
        <slot name="status">
          <StatusIndicator v-if="props.status" :status="props.status" :label="props.statusLabel" />
        </slot>
      </div>
      <div class="stem-head-right">
        <span v-if="props.meta" class="stem-meta">{{ props.meta }}</span>
        <CollapseToggle
          v-if="props.expanded !== undefined && props.controls"
          :expanded="props.expanded"
          :controls="props.controls"
          @update:expanded="onExpanded"
        />
        <slot name="actions" />
      </div>
    </header>

    <div class="stem-text" :class="`stem-text-${props.size}`">
      <slot>{{ props.stem }}</slot>
    </div>

    <div v-if="$slots.footer" class="stem-footer">
      <slot name="footer" />
    </div>
  </article>
</template>

<style scoped>
/* L1 主卡片：surface + 1px border + shadow-1 + pad24；题干默认 h2 16/600 primary，练习页切 h1 22/650 作唯一阅读焦点 */
.stem-bar {
  max-width: var(--reading-max);
  padding: var(--space-6);
  border: 1px solid var(--border);
  border-radius: var(--radius-card);
  background: var(--surface);
  box-shadow: var(--shadow-1);
  transition: border-color var(--dur-fast) var(--ease), box-shadow var(--dur-fast) var(--ease);
}

.stem-bar:hover {
  border-color: var(--border-strong);
  box-shadow: var(--shadow-2);
}

.stem-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
  min-height: 32px;
}

.stem-head-left,
.stem-head-right {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  min-width: 0;
}

.stem-meta {
  font-size: var(--fs-caption);
  line-height: var(--lh-caption);
  color: var(--text-tertiary);
  white-space: nowrap;
}

.stem-text {
  max-width: var(--reading-max);
  margin-top: var(--space-3);
  line-height: 1.7;
  color: var(--text-primary);
  overflow-wrap: anywhere;
  /* 中文禁负字距：h1/h2 token 的 --ls-* 均为 0，此处显式归零，防止继承负值 */
  letter-spacing: 0;
}

.stem-text-h1 {
  font-size: var(--fs-h1);
  font-weight: var(--fw-h1);
}

.stem-text-h2 {
  font-size: var(--fs-h2);
  font-weight: var(--fw-h2);
}

.stem-footer {
  margin-top: var(--space-4);
}
</style>
