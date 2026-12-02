<script setup lang="ts">
import { computed, ref } from 'vue'
import { useTts } from '@/composables/useTts'

export interface FlashCardProps {
  /** pill 标签，例如「术语」/「单词」 */
  label?: string
  /** 正面名称 */
  front: string
  /** 背面释义 */
  back: string
  /** 单词音标 */
  phonetic?: string
  /** 单词解释段落 */
  explanation?: string
  /** 释义小标题，例如「翻译」；为空则不显示标题 */
  meaningLabel?: string
  /** 解释小标题，例如「解释」；为空则不显示标题 */
  explanationLabel?: string
  /** 出处文字 */
  source?: string
  /** 传入即显示 32px 发音按钮 */
  word?: string
  /** 翻面态，支持 v-model:flipped */
  flipped?: boolean
  /** 发音语言，默认 en-US */
  lang?: string
  /** 覆盖播放实现（例如后端 audioUrl），signal 中止时须停止播放 */
  play?: (text: string, signal: AbortSignal) => Promise<void>
}

const props = withDefaults(defineProps<FlashCardProps>(), {
  label: '',
  phonetic: '',
  explanation: '',
  meaningLabel: '',
  explanationLabel: '',
  source: '',
  word: '',
  flipped: undefined,
  lang: 'en-US',
  play: undefined,
})

const emit = defineEmits<{
  (e: 'update:flipped', value: boolean): void
  (e: 'flip', value: boolean): void
  (e: 'tts-error', error: Error): void
}>()

/** 非受控场景下的内部翻面态；传 flipped 则由父级控制 */
const localFlipped = ref(false)
const isFlipped = computed(() => props.flipped ?? localFlipped.value)

function toggle(): void {
  const next = !isFlipped.value
  localFlipped.value = next
  emit('update:flipped', next)
  emit('flip', next)
}

const { playing: ttsPlaying, supported: ttsSupported, speak } = useTts({
  lang: props.lang,
  play: props.play,
  onError: (err) => emit('tts-error', err instanceof Error ? err : new Error(String(err))),
})

function onPlay(): void {
  if (props.word && !ttsPlaying.value) void speak(props.word)
}
</script>

<template>
  <div class="flash-card-wrap">
    <div
      class="flash-card"
      :class="{ 'flash-card--rich': Boolean(props.explanation) }"
      role="button"
      tabindex="0"
      :aria-pressed="isFlipped"
      :aria-label="isFlipped ? `${props.front} 释义，按 Enter 翻回正面` : `${props.front}，按 Enter 翻面`"
      @click="toggle"
      @keydown.enter.prevent="toggle"
      @keydown.space.prevent="toggle"
    >
      <div class="face face--front" :class="{ 'is-hidden': isFlipped }" :aria-hidden="isFlipped">
        <span v-if="props.label" class="pill">{{ props.label }}</span>
        <div class="front-title">{{ props.front }}</div>
        <span class="hint">点击翻面</span>
        <slot name="front-extra" />
      </div>

      <div class="face face--back" :class="{ 'is-hidden': !isFlipped }" :aria-hidden="!isFlipped">
        <div v-if="props.phonetic" class="phonetic">{{ props.phonetic }}</div>
        <div class="section">
          <span v-if="props.meaningLabel" class="section-label">{{ props.meaningLabel }}</span>
          <div class="back-text">{{ props.back }}</div>
        </div>
        <div v-if="props.explanation" class="section section--explanation">
          <span v-if="props.explanationLabel" class="section-label">{{ props.explanationLabel }}</span>
          <div class="explanation">{{ props.explanation }}</div>
        </div>
        <div v-if="props.source" class="source">{{ props.source }}</div>
        <slot name="back-extra" />
      </div>
    </div>

    <button
      v-if="props.word && ttsSupported() && isFlipped"
      type="button"
      class="tts-btn"
      :aria-label="`播放 ${props.word} 发音`"
      :aria-busy="ttsPlaying"
      @click.stop="onPlay"
    >
      <span v-if="ttsPlaying" class="tts-loading" aria-hidden="true">…</span>
      <svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path d="M4 9v6h4l5 4V5L8 9H4z" />
        <path d="M17 9a4 4 0 0 1 0 6" />
        <path d="M19.5 6.5a7.5 7.5 0 0 1 0 11" />
      </svg>
    </button>
  </div>
</template>

<style scoped>
/* L1 闪卡：正反两层同格叠放，250ms opacity + translateY(4px) 交叉淡入；禁 3D 旋转 */
.flash-card-wrap {
  position: relative;
  width: 100%;
}

.flash-card {
  display: grid;
  width: 100%;
  padding: 0;
  border: 1px solid var(--border);
  border-radius: var(--radius-card);
  background: var(--surface);
  box-shadow: var(--shadow-1);
  cursor: pointer;
  transition: border-color var(--dur-fast) var(--ease), box-shadow var(--dur-fast) var(--ease);
}

.flash-card:hover {
  border-color: var(--border-strong);
  box-shadow: var(--shadow-2);
}

/* 单词卡：撑满网格行高，保证同排卡片高度一致 */
.flash-card--rich {
  height: 100%;
}

.flash-card--rich .face {
  height: 100%;
}

.flash-card:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.face {
  grid-area: 1 / 1;
  display: flex;
  flex-direction: column;
  min-height: 160px;
  padding: var(--space-6);
  overflow-wrap: anywhere;
  opacity: 1;
  transform: translateY(0);
  transition: opacity var(--dur-slow) var(--ease-out), transform var(--dur-slow) var(--ease-out);
}

.face.is-hidden {
  opacity: 0;
  transform: translateY(4px);
  pointer-events: none;
}

.pill {
  align-self: flex-start;
  padding: 0 var(--space-2);
  border: 1px solid var(--border);
  border-radius: var(--radius-pill);
  background: var(--surface-sunken);
  font-size: var(--fs-caption);
  line-height: 22px;
  color: var(--text-secondary);
}

.front-title {
  margin-top: var(--space-3);
  font-size: var(--fs-h2);
  line-height: 1.7;
  font-weight: var(--fw-h2);
  color: var(--text-primary);
}

.hint,
.source {
  margin-top: var(--space-2);
  font-size: var(--fs-caption);
  line-height: var(--lh-caption);
  color: var(--text-tertiary);
}

.phonetic {
  font-family: var(--font-mono);
  font-size: var(--fs-body-sm);
  color: var(--text-tertiary);
}

.section {
  margin-top: var(--space-2);
}

.section-label {
  display: block;
  margin-bottom: 2px;
  font-size: var(--fs-caption);
  line-height: var(--lh-caption);
  color: var(--text-tertiary);
}

.section--explanation {
  margin-top: var(--space-3);
  padding-top: var(--space-3);
  border-top: 1px dashed var(--border);
}

.back-text {
  margin-top: 0;
  font-size: var(--fs-body);
  line-height: 1.7;
  color: var(--text-primary);
}

.explanation {
  font-size: var(--fs-body-sm);
  line-height: 1.7;
  color: var(--text-secondary);
  display: -webkit-box;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.tts-btn {
  position: absolute;
  right: var(--space-4);
  bottom: var(--space-4);
  z-index: 1;
  display: inline-grid;
  place-items: center;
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

/* 透明扩至 44×44 热区，视觉仍 32 */
.tts-btn::before {
  content: '';
  position: absolute;
  inset: -6px;
}

.tts-btn:hover {
  background: var(--surface-hover);
  color: var(--text-primary);
}

.tts-btn:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.tts-btn svg {
  width: 16px;
  height: 16px;
}

.tts-loading {
  font-size: var(--fs-caption);
  color: var(--text-secondary);
}
</style>
