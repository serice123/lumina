<script setup lang="ts">
import { ref, watch } from 'vue'
import CollapseToggle from '@/components/base/CollapseToggle.vue'

export interface AnswerBlockProps {
  /** 展开态，支持 v-model:expanded；默认由父级控制为收起 */
  expanded: boolean
  title?: string
  /** 参考答案：默认在二级折叠里收起 */
  referenceAnswer?: string
  /** 解析正文 */
  explanation?: string
  sourceName?: string
  sourceChapter?: string
  sourceExcerpt?: string
  /** 外部指定 id；缺省自动生成，供 aria-controls 使用 */
  id?: string
  /**
   * 题目复习等场景：外层一展开就直接显示参考答案，避免只剩一个「+」像没内容。
   * 练习反馈仍默认 false，保留自测时先藏答案。
   */
  revealReference?: boolean
}

const props = withDefaults(defineProps<AnswerBlockProps>(), {
  title: '答案与解析',
  referenceAnswer: '',
  explanation: '',
  sourceName: '',
  sourceChapter: '',
  sourceExcerpt: '',
  id: '',
  revealReference: false,
})

const emit = defineEmits<{
  (e: 'update:expanded', value: boolean): void
  (e: 'toggle', value: boolean): void
}>()

let seed = 0
const uid = props.id || `answer-${++seed}-${Date.now().toString(36)}`
const referenceId = `${uid}-reference`
const referenceOpen = ref(Boolean(props.revealReference && props.expanded))

watch(
  () => props.expanded,
  (open) => {
    if (props.revealReference) {
      referenceOpen.value = open
      return
    }
    // 练习场景：收起外层时重置二级，避免下次展开直接露答案
    if (!open) referenceOpen.value = false
  },
)

function onToggle(next: boolean): void {
  if (!next && !props.revealReference) referenceOpen.value = false
  if (next && props.revealReference) referenceOpen.value = true
  emit('update:expanded', next)
  emit('toggle', next)
}
</script>

<template>
  <div class="answer-block" :class="{ 'is-open': props.expanded }">
    <header class="answer-head">
      <CollapseToggle
        :expanded="props.expanded"
        :controls="uid"
        :label="props.expanded ? `收起${props.title}` : `展开${props.title}`"
        @update:expanded="onToggle"
      />
      <span class="answer-title">{{ props.title }}</span>
    </header>

    <Transition name="answer">
      <div v-show="props.expanded" :id="uid" class="answer-body">
        <div v-if="props.referenceAnswer" class="answer-section">
          <div class="section-head">
            <CollapseToggle
              v-if="!props.revealReference"
              v-model:expanded="referenceOpen"
              :controls="referenceId"
              label="展开参考答案"
            />
            <span class="section-title">参考答案</span>
          </div>
          <div v-show="referenceOpen || props.revealReference" :id="referenceId" class="section-body answer-text">
            {{ props.referenceAnswer }}
          </div>
        </div>

        <div v-if="props.explanation || $slots.default" class="answer-section">
          <div class="section-title section-title--static">解析</div>
          <div class="section-body answer-text"><slot>{{ props.explanation }}</slot></div>
        </div>

        <div v-if="props.sourceName || props.sourceExcerpt" class="answer-section">
          <div class="section-title section-title--static">出处</div>
          <div class="section-body">
            <div class="source-line">
              <span>{{ props.sourceName }}</span>
              <span v-if="props.sourceChapter" class="source-chapter">· {{ props.sourceChapter }}</span>
            </div>
            <blockquote v-if="props.sourceExcerpt" class="source-excerpt">
              {{ props.sourceExcerpt }}
            </blockquote>
          </div>
        </div>

        <div v-if="$slots.actions" class="answer-actions">
          <slot name="actions" />
        </div>
      </div>
    </Transition>
  </div>
</template>

<style scoped>
/* L3 内嵌：sunken + 左 2px border-strong + 仅底 1px + 无阴影 + 缩进 16 + 13/secondary */
.answer-block {
  margin-left: var(--space-4);
  padding: var(--space-4);
  border-left: 2px solid var(--border-strong);
  border-bottom: 1px solid var(--border-subtle);
  border-radius: var(--radius-control);
  background: var(--surface-sunken);
  color: var(--text-secondary);
  font-size: var(--fs-body-sm);
  line-height: 1.7;
}

.answer-head {
  display: flex;
  align-items: center;
  gap: var(--space-1);
}

.answer-title {
  font-size: var(--fs-h3);
  line-height: var(--lh-h3);
  font-weight: var(--fw-h3);
  color: var(--text-primary);
}

.answer-body {
  margin-top: var(--space-3);
}

.answer-section + .answer-section {
  margin-top: var(--space-3);
}

.section-head {
  display: flex;
  align-items: center;
  gap: var(--space-1);
}

.section-title {
  font-size: var(--fs-caption);
  line-height: var(--lh-caption);
  font-weight: var(--fw-caption);
  color: var(--text-secondary);
}

.section-title--static {
  margin-bottom: var(--space-1);
}

.section-body {
  margin-top: var(--space-1);
  color: var(--text-secondary);
  overflow-wrap: anywhere;
}

.answer-text {
  white-space: pre-wrap;
}

.source-line {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-1);
  font-size: var(--fs-caption);
  color: var(--text-tertiary);
}

.source-excerpt {
  max-height: 6.6em;
  margin: var(--space-2) 0 0;
  padding-left: var(--space-3);
  overflow-y: auto;
  border-left: 2px solid var(--border-strong);
  font-size: var(--fs-body-sm);
  line-height: 1.7;
  color: var(--text-secondary);
}

.answer-actions {
  display: flex;
  justify-content: flex-end;
  gap: var(--space-2);
  margin-top: var(--space-3);
  padding-top: var(--space-3);
  border-top: 1px solid var(--border-subtle);
}

/* 200ms opacity + translateY(4px) 单向减速，零回弹 */
.answer-enter-active,
.answer-leave-active {
  transition: opacity var(--dur-base) var(--ease-out), transform var(--dur-base) var(--ease-out);
}

.answer-enter-from,
.answer-leave-to {
  opacity: 0;
  transform: translateY(4px);
}
</style>
