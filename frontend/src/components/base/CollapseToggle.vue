<script setup lang="ts">
export interface CollapseToggleProps {
  /** 受控展开态，支持 v-model:expanded */
  expanded: boolean
  /** 被控制内容的 DOM id，写入 aria-controls */
  controls: string
  /** 可访问名称；默认按展开态生成「展开 / 收起」 */
  label?: string
  disabled?: boolean
}

const props = withDefaults(defineProps<CollapseToggleProps>(), {
  label: '',
  disabled: false,
})

const emit = defineEmits<{
  (e: 'update:expanded', value: boolean): void
  (e: 'toggle', value: boolean): void
}>()

function onToggle(): void {
  if (props.disabled) return
  const next = !props.expanded
  emit('update:expanded', next)
  emit('toggle', next)
}
</script>

<template>
  <button
    type="button"
    class="collapse-toggle"
    :aria-expanded="props.expanded"
    :aria-controls="props.controls"
    :aria-label="props.label || (props.expanded ? '收起' : '展开')"
    :disabled="props.disabled"
    @click="onToggle"
  >
    <span class="icon-layer" aria-hidden="true">
      <svg
        class="icon"
        :class="{ 'is-hidden': props.expanded }"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        stroke-width="1.5"
        stroke-linecap="round"
      >
        <path d="M12 5v14" />
        <path d="M5 12h14" />
      </svg>
      <svg
        class="icon"
        :class="{ 'is-hidden': !props.expanded }"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        stroke-width="1.5"
        stroke-linecap="round"
      >
        <path d="M5 12h14" />
      </svg>
    </span>
  </button>
</template>

<style scoped>
/* 视觉 32，透明扩展到 44 热区；+ ↔ − 交叉淡入，禁 chevron 旋转 */
.collapse-toggle {
  position: relative;
  display: inline-grid;
  place-items: center;
  flex: none;
  width: 32px;
  height: 32px;
  padding: 0;
  border: 0;
  border-radius: var(--radius-control);
  background: transparent;
  color: var(--text-secondary);
  cursor: pointer;
  transition: background-color var(--dur-fast) var(--ease), color var(--dur-fast) var(--ease);
}

.collapse-toggle::before {
  content: '';
  position: absolute;
  inset: -6px;
}

.collapse-toggle:hover:not(:disabled) {
  background: var(--surface-hover);
  color: var(--text-primary);
}

.collapse-toggle:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.collapse-toggle:disabled {
  color: var(--text-disabled);
  cursor: not-allowed;
}

.icon-layer {
  position: relative;
  width: 16px;
  height: 16px;
}

.icon {
  position: absolute;
  inset: 0;
  width: 16px;
  height: 16px;
  opacity: 1;
  transform: translateY(0);
  transition: opacity var(--dur-fast) var(--ease), transform var(--dur-fast) var(--ease);
}

.icon.is-hidden {
  opacity: 0;
  transform: translateY(2px);
}
</style>
