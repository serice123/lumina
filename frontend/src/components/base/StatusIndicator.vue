<script setup lang="ts">
import { computed } from 'vue'

/** 12 个内部枚举收敛后对外可见的 6 类用户态 + 4 种结果态 */
export type StatusKind =
  | 'pending_parse'
  | 'processing'
  | 'pending_media'
  | 'not_generated'
  | 'generating'
  | 'completed'
  | 'failed'
  | 'paused'
  | 'correct'
  | 'wrong'
  | 'to_review'
  | 'mastered'

export interface StatusIndicatorProps {
  /** 状态种类，决定点色、形状图标与结构编码 */
  status: StatusKind
  /** 覆盖默认文案，例如「生成中 3/10」 */
  label?: string
  /** 是否显示 6px 状态点，默认 true */
  dot?: boolean
  /** 是否显示 ✓/✕ 形状图标；默认由 status 决定（对错/掌握态显示） */
  shape?: boolean
}

const props = withDefaults(defineProps<StatusIndicatorProps>(), {
  label: '',
  dot: true,
  shape: undefined,
})

type Tone = 'neutral' | 'info' | 'warning' | 'success' | 'danger'
interface StatusMeta {
  tone: Tone
  label: string
  shape: 'check' | 'cross' | null
  bar: boolean
  frame: boolean
}

const STATUS_MAP: Record<StatusKind, StatusMeta> = {
  pending_parse: { tone: 'neutral', label: '待解析', shape: null, bar: false, frame: false },
  processing: { tone: 'info', label: '处理中', shape: null, bar: false, frame: false },
  pending_media: { tone: 'warning', label: '待处理媒体', shape: null, bar: false, frame: false },
  not_generated: { tone: 'neutral', label: '未生成', shape: null, bar: false, frame: false },
  generating: { tone: 'info', label: '生成中', shape: null, bar: false, frame: false },
  completed: { tone: 'success', label: '已完成', shape: 'check', bar: true, frame: false },
  failed: { tone: 'danger', label: '生成失败', shape: 'cross', bar: true, frame: true },
  paused: { tone: 'warning', label: '已暂停', shape: null, bar: false, frame: false },
  correct: { tone: 'success', label: '正确', shape: 'check', bar: true, frame: false },
  wrong: { tone: 'danger', label: '错误', shape: 'cross', bar: true, frame: true },
  to_review: { tone: 'warning', label: '待复习', shape: null, bar: false, frame: false },
  mastered: { tone: 'success', label: '已掌握', shape: 'check', bar: true, frame: false },
}

const meta = computed<StatusMeta>(() => STATUS_MAP[props.status])
const text = computed(() => props.label || meta.value.label)
const showShape = computed(() => (props.shape === undefined ? meta.value.shape !== null : props.shape))
const icon = computed(() => meta.value.shape === 'cross' ? 'cross' : 'check')
</script>

<template>
  <span
    class="status"
    :class="[
      `tone-${meta.tone}`,
      { 'has-bar': meta.bar, 'has-frame': meta.frame },
    ]"
  >
    <span v-if="dot" class="status-dot" aria-hidden="true" />
    <svg
      v-if="showShape"
      class="status-shape"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      stroke-width="2"
      stroke-linecap="round"
      stroke-linejoin="round"
      aria-hidden="true"
    >
      <path v-if="icon === 'check'" d="M5 12.5 10 17l9-10" />
      <template v-else>
        <path d="M6 6l12 12" />
        <path d="M18 6 6 18" />
      </template>
    </svg>
    <span class="status-label">{{ text }}</span>
  </span>
</template>

<style scoped>
/* 状态只承载辅助信息：6px 点 + 12px 文字；对错/掌握附加形状与结构三重编码 */
.status {
  position: relative;
  display: inline-flex;
  align-items: center;
  gap: var(--space-2);
  max-width: 100%;
  font-size: var(--fs-caption);
  line-height: var(--lh-caption);
  font-weight: var(--fw-caption);
  letter-spacing: var(--ls-caption);
  color: var(--text-secondary);
  vertical-align: middle;
}

.status.has-frame {
  border: 1px solid var(--danger-border);
  border-radius: var(--radius-control);
  padding: 0 var(--space-2);
}

.status.has-bar {
  padding-left: var(--space-2);
}

.status.has-bar::before {
  content: '';
  position: absolute;
  left: 0;
  top: 2px;
  bottom: 2px;
  width: 3px;
  border-radius: var(--radius-pill);
  background: var(--success);
}

.status.tone-danger.has-bar::before {
  background: var(--danger);
}

.status-dot {
  flex: none;
  width: 6px;
  height: 6px;
  border-radius: var(--radius-pill);
  background: var(--text-tertiary);
  transition: background-color var(--dur-base) var(--ease);
}

.tone-info .status-dot { background: var(--info); }
.tone-success .status-dot { background: var(--success); }
.tone-danger .status-dot { background: var(--danger); }
.tone-warning .status-dot { background: var(--warning); }

.status-shape {
  flex: none;
  width: 12px;
  height: 12px;
  color: var(--text-secondary);
}

.tone-success .status-shape { color: var(--success); }
.tone-danger .status-shape { color: var(--danger); }

.status-label {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
