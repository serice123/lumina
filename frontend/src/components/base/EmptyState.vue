<script setup lang="ts">
import { NButton } from 'naive-ui'

export interface EmptyStateProps {
  /** 24 网格线性图标 path 数组，默认「空盒」图标；禁用 emoji */
  iconPaths?: string[]
  title: string
  description?: string
  /** 主按钮文案；为空则不渲染按钮 */
  actionLabel?: string
  /** 表格/卡片内嵌时用紧凑版，上下留白减半 */
  compact?: boolean
}

const props = withDefaults(defineProps<EmptyStateProps>(), {
  iconPaths: () => [
    'M4 8.5 12 4l8 4.5v7L12 20l-8-4.5v-7z',
    'M4 8.5 12 13l8-4.5',
    'M12 13v7',
  ],
  description: '',
  actionLabel: '',
  compact: false,
})

const emit = defineEmits<{
  (e: 'action'): void
}>()
</script>

<template>
  <div class="empty-state" :class="{ 'is-compact': props.compact }">
    <div class="empty-icon">
      <slot name="icon">
        <svg
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          stroke-width="1.5"
          stroke-linecap="round"
          stroke-linejoin="round"
          aria-hidden="true"
        >
          <path v-for="(d, i) in props.iconPaths" :key="i" :d="d" />
        </svg>
      </slot>
    </div>
    <div class="empty-title">{{ props.title }}</div>
    <p v-if="props.description || $slots.default" class="empty-desc">
      <slot>{{ props.description }}</slot>
    </p>
    <div v-if="props.actionLabel || $slots.action" class="empty-action">
      <slot name="action">
        <n-button type="primary" @click="emit('action')">{{ props.actionLabel }}</n-button>
      </slot>
    </div>
  </div>
</template>

<style scoped>
.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: var(--space-16) var(--space-4);
  text-align: center;
}

.empty-state.is-compact {
  padding: var(--space-8) var(--space-4);
}

.empty-icon {
  display: grid;
  place-items: center;
  flex: none;
  width: 64px;
  height: 64px;
  border-radius: var(--radius-overlay);
  background: var(--surface-sunken);
  color: var(--text-tertiary);
}

.empty-icon svg {
  width: 40px;
  height: 40px;
}

.empty-title {
  margin-top: var(--space-4);
  font-size: var(--fs-h2);
  line-height: var(--lh-h2);
  font-weight: var(--fw-h2);
  color: var(--text-primary);
}

.empty-desc {
  margin-top: var(--space-2);
  max-width: var(--reading-max);
  font-size: var(--fs-body-sm);
  line-height: 1.6;
  color: var(--text-secondary);
}

.empty-action {
  margin-top: var(--space-5);
}
</style>
