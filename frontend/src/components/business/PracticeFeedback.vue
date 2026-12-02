<script setup lang="ts">
import { computed, ref } from 'vue'
import AnswerBlock from '@/components/business/AnswerBlock.vue'
import StatusIndicator from '@/components/base/StatusIndicator.vue'

export interface FeedbackAdvice {
  correct?: string[]
  missed?: string[]
  inaccurate?: string[]
}

export interface FeedbackSource {
  name?: string
  chapter?: string
  excerpt?: string
}

export interface PracticeFeedbackProps {
  /** 得分；null 表示未评分 */
  score: number | null
  /** 判定结果；null 表示未评分 */
  passed: boolean | null
  /** F1 解析正文 */
  explanation?: string
  /** F1 参考答案，默认收起 */
  referenceAnswer?: string
  /** F2 顶层改进建议（后端 AnswerFeedback.suggestions / feedback.suggestions） */
  suggestions?: string[]
  /** F2 建议三组 */
  advice?: FeedbackAdvice
  /** F3 出处 */
  source?: FeedbackSource
  /** 评分中：显示「评分中…」+ 2px 条，不用 spinner */
  loading?: boolean
  /** 评分失败：保留题目与答案，显示重试 */
  error?: string
}

const props = withDefaults(defineProps<PracticeFeedbackProps>(), {
  explanation: '',
  referenceAnswer: '',
  suggestions: () => [],
  advice: () => ({}),
  source: () => ({}),
  loading: false,
  error: '',
})

const emit = defineEmits<{
  (e: 'retry'): void
  (e: 'jump-to-source'): void
}>()

/** F1 默认收起，避免一眼看到答案削弱自测 */
const answerOpen = ref(false)

const adviceGroups = computed(() => [
  { key: 'correct' as const, title: '正确点', items: props.advice.correct ?? [] },
  { key: 'missed' as const, title: '遗漏点', items: props.advice.missed ?? [] },
  { key: 'inaccurate' as const, title: '不准确', items: props.advice.inaccurate ?? [] },
])
</script>

<template>
  <Transition name="feedback" appear>
    <section class="feedback" :aria-busy="props.loading">
      <!-- F0 得分：先给结论；三重编码 = ✓/✕ 图标 + 文字 + 左 3px 实条（错误加 1px 全框） -->
      <div
        class="f0"
        :class="{
          'is-correct': props.passed === true,
          'is-wrong': props.passed === false,
          'is-pending': props.passed === null,
        }"
        role="status"
        aria-live="polite"
      >
        <template v-if="props.loading">
          <span class="f0-loading">评分中…</span>
          <span class="indeterminate" aria-hidden="true" />
        </template>
        <template v-else-if="props.error">
          <span class="f0-loading">{{ props.error }}</span>
          <button type="button" class="text-action" @click="emit('retry')">重试评分</button>
        </template>
        <template v-else>
          <svg
            class="verdict-icon"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="2"
            stroke-linecap="round"
            stroke-linejoin="round"
            aria-hidden="true"
          >
            <path v-if="props.passed === true" d="M5 12.5 10 17l9-10" />
            <template v-else>
              <path d="M6 6l12 12" />
              <path d="M18 6 6 18" />
            </template>
          </svg>
          <span class="score-num">{{ props.score === null ? '—' : `${props.score} 分` }}</span>
          <span class="verdict-text">{{ props.passed === true ? '正确' : props.passed === false ? '错误' : '待评分' }}</span>
        </template>
      </div>

      <!-- F1 解析：L3，默认收起，内含参考答案（二级默认收起）+ 解析正文 -->
      <div class="f-section">
        <AnswerBlock
          v-model:expanded="answerOpen"
          title="解析"
          :reference-answer="props.referenceAnswer"
          :explanation="props.explanation"
        />
      </div>

      <!-- F2 建议：默认展开，用户最需要的行动信息 -->
      <div class="f-section f2">
        <h4 class="section-title">改进建议</h4>
        <div v-if="props.suggestions.length" class="suggestion-items">
          <StatusIndicator
            v-for="(item, i) in props.suggestions"
            :key="`s-${i}`"
            status="to_review"
            :label="item"
          />
        </div>
        <div v-for="group in adviceGroups" :key="group.key" class="advice-group">
          <div class="advice-label">{{ group.title }}</div>
          <div v-if="group.items.length" class="advice-items">
            <StatusIndicator
              v-for="(item, i) in group.items"
              :key="i"
              status="pending_parse"
              :label="item"
            />
          </div>
          <div v-else class="advice-empty">—</div>
        </div>
      </div>

      <!-- F3 出处：L3 + blockquote 左 2px -->
      <div v-if="props.source.name || props.source.chapter || props.source.excerpt" class="f-section f3">
        <h4 class="section-title">出处</h4>
        <div class="source-line">
          <span>{{ props.source.name }}</span>
          <span v-if="props.source.chapter" class="source-chapter">· {{ props.source.chapter }}</span>
        </div>
        <blockquote v-if="props.source.excerpt" class="source-excerpt">
          {{ props.source.excerpt }}
        </blockquote>
        <button type="button" class="text-action" @click="emit('jump-to-source')">
          跳回原文 →
        </button>
      </div>

      <!-- 卡片底 actions：不属于任何反馈信息区 -->
      <div v-if="$slots.actions" class="feedback-actions">
        <slot name="actions" />
      </div>
    </section>
  </Transition>
</template>

<style scoped>
/* 反馈四分区固定顺序 F0 → F1 → F2 → F3；整体 250ms 单向减速进入 */
.feedback {
  padding-top: var(--space-4);
}

.f0 {
  position: relative;
  display: flex;
  align-items: center;
  gap: var(--space-3);
  min-height: 52px;
  padding: var(--space-3) var(--space-4);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-control);
  background: var(--surface);
}

.f0.is-correct,
.f0.is-wrong {
  padding-left: var(--space-4);
}

.f0.is-correct::before,
.f0.is-wrong::before {
  content: '';
  position: absolute;
  left: 0;
  top: 0;
  bottom: 0;
  width: 3px;
  border-radius: var(--radius-pill);
}

.f0.is-correct::before { background: var(--success); }
.f0.is-wrong::before { background: var(--danger); }
.f0.is-wrong { border: 1px solid var(--danger-border); }
.f0.is-pending { background: var(--surface-sunken); }

.verdict-icon {
  flex: none;
  width: 20px;
  height: 20px;
  color: var(--text-secondary);
}

.is-correct .verdict-icon { color: var(--success); }
.is-wrong .verdict-icon { color: var(--danger); }

.score-num {
  font-family: var(--font-mono);
  font-size: var(--fs-h1);
  line-height: var(--lh-h1);
  font-weight: var(--fw-h1);
  font-variant-numeric: tabular-nums lining-nums;
  color: var(--text-primary);
}

.verdict-text,
.f0-loading {
  font-size: var(--fs-body);
  line-height: var(--lh-body);
  color: var(--text-secondary);
}

.f-section {
  margin-top: var(--space-4);
}

.section-title {
  margin: 0 0 var(--space-2);
  font-size: var(--fs-h3);
  line-height: var(--lh-h3);
  font-weight: var(--fw-h3);
  color: var(--text-primary);
}

.f2 {
  padding: var(--space-4);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-control);
  background: var(--surface);
}

.suggestion-items {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
  margin-bottom: var(--space-3);
  padding-bottom: var(--space-3);
  border-bottom: 1px solid var(--border-subtle);
}

.advice-group + .advice-group {
  margin-top: var(--space-3);
}

.advice-label {
  margin-bottom: var(--space-1);
  font-size: var(--fs-caption);
  line-height: var(--lh-caption);
  font-weight: var(--fw-caption);
  color: var(--text-secondary);
}

.advice-items {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.advice-empty {
  font-size: var(--fs-body-sm);
  color: var(--text-tertiary);
}

.f3 {
  padding: var(--space-4);
  border-bottom: 1px solid var(--border-subtle);
  border-radius: var(--radius-control);
  background: var(--surface-sunken);
}

.source-line {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-1);
  font-size: var(--fs-caption);
  color: var(--text-tertiary);
}

.source-excerpt {
  max-height: 5.4em;
  margin: var(--space-2) 0 var(--space-3);
  padding-left: var(--space-3);
  overflow-y: auto;
  border-left: 2px solid var(--border-strong);
  font-size: var(--fs-body-sm);
  line-height: 1.7;
  color: var(--text-secondary);
  overflow-wrap: anywhere;
}

.text-action {
  min-height: 44px;
  padding: 0 var(--space-2);
  border: 0;
  border-radius: var(--radius-control);
  background: transparent;
  color: var(--brand-text);
  font-size: var(--fs-body-sm);
  cursor: pointer;
  transition: color var(--dur-fast) var(--ease);
}

.text-action:hover {
  color: var(--text-primary);
  text-decoration: underline;
}

.text-action:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.feedback-actions {
  display: flex;
  justify-content: flex-end;
  gap: var(--space-3);
  margin-top: var(--space-4);
  padding-top: var(--space-4);
  border-top: 1px solid var(--border-subtle);
}

.indeterminate {
  position: relative;
  flex: 1;
  height: 2px;
  max-width: 120px;
  overflow: hidden;
  border-radius: var(--radius-pill);
  background: var(--surface-sunken);
}

.indeterminate::after {
  content: '';
  position: absolute;
  top: 0;
  left: 0;
  width: 32px;
  height: 2px;
  border-radius: var(--radius-pill);
  background: var(--brand);
  animation: indeterminate 1.2s var(--ease) infinite;
}

@keyframes indeterminate {
  from { transform: translateX(-32px); }
  to { transform: translateX(120px); }
}

.feedback-enter-active {
  transition: opacity var(--dur-slow) var(--ease-out), transform var(--dur-slow) var(--ease-out);
}

.feedback-enter-from {
  opacity: 0;
  transform: translateY(4px);
}
</style>
