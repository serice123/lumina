<script setup lang="ts">
import { ref } from 'vue'

export interface UploadZoneProps {
  /** 接受的文件类型，默认 .md,.pdf,.docx */
  accept?: string
  multiple?: boolean
  disabled?: boolean
  uploading?: boolean
  /** 0–100；给出后显示 2px 进度条 */
  progress?: number
  error?: string
  title?: string
  description?: string
}

const props = withDefaults(defineProps<UploadZoneProps>(), {
  accept: '.md,.pdf,.docx',
  multiple: true,
  disabled: false,
  uploading: false,
  progress: undefined,
  error: '',
  title: '添加学习资料',
  description: '拖拽文件到此处，或点击上传 · 支持 md / pdf / docx',
})

const emit = defineEmits<{
  (e: 'select', files: File[]): void
}>()

let seed = 0
const descId = `upload-desc-${++seed}-${Date.now().toString(36)}`
const fileInput = ref<HTMLInputElement | null>(null)
const dragActive = ref(false)
let dragDepth = 0

function openPicker(): void {
  if (props.disabled || props.uploading) return
  fileInput.value?.click()
}

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'Enter' || event.key === ' ') {
    event.preventDefault()
    openPicker()
  }
}

function onDragEnter(): void {
  if (props.disabled || props.uploading) return
  dragDepth += 1
  dragActive.value = true
}

function onDragLeave(): void {
  dragDepth = Math.max(0, dragDepth - 1)
  if (dragDepth === 0) dragActive.value = false
}

function onDrop(event: DragEvent): void {
  event.preventDefault()
  dragDepth = 0
  dragActive.value = false
  if (props.disabled || props.uploading) return
  const files = Array.from(event.dataTransfer?.files ?? [])
  if (files.length) emit('select', files)
}

function onChange(event: Event): void {
  const input = event.target as HTMLInputElement
  const files = Array.from(input.files ?? [])
  if (files.length) emit('select', files)
  input.value = ''
}
</script>

<template>
  <div
    class="upload-zone"
    :class="{ 'is-active': dragActive, 'is-disabled': props.disabled }"
    role="button"
    tabindex="0"
    :aria-label="`${props.title}，按 Enter 或空格选择文件`"
    :aria-describedby="descId"
    :aria-disabled="props.disabled"
    :aria-busy="props.uploading"
    @keydown="onKeydown"
    @click="openPicker"
    @dragenter.prevent="onDragEnter"
    @dragover.prevent
    @dragleave.prevent="onDragLeave"
    @drop="onDrop"
  >
    <input
      ref="fileInput"
      class="file-input"
      type="file"
      :accept="props.accept"
      :multiple="props.multiple"
      :disabled="props.disabled"
      tabindex="-1"
      @change="onChange"
    >

    <div class="upload-content">
      <div class="upload-text">
        <h2 class="upload-title">{{ props.title }}</h2>
        <p :id="descId" class="upload-desc"><slot>{{ props.description }}</slot></p>
        <p v-if="dragActive" class="drag-hint" aria-live="polite">松开鼠标即可添加文件</p>
        <p v-if="props.error" class="upload-error" aria-live="polite">{{ props.error }}</p>
        <div v-if="props.uploading" class="upload-progress">
          <span
            class="progress-track"
            role="progressbar"
            aria-label="上传进度"
            aria-valuemin="0"
            aria-valuemax="100"
            :aria-valuenow="props.progress ?? 0"
          >
            <span class="progress-fill" :style="{ width: `${props.progress ?? 0}%` }" />
          </span>
          <span class="progress-label">上传中…</span>
        </div>
      </div>
      <div class="upload-actions" @click.stop>
        <slot name="actions" />
      </div>
    </div>
  </div>
</template>

<style scoped>
/* L1 唯一重点：surface + 1px border + shadow-1 + pad24；默认 1px dashed border-strong */
.upload-zone {
  position: relative;
  padding: var(--space-6);
  border: 1px dashed var(--border-strong);
  border-radius: var(--radius-card);
  background: var(--surface);
  box-shadow: var(--shadow-1);
  cursor: pointer;
  transition: background-color var(--dur-base) var(--ease), border-color var(--dur-base) var(--ease), box-shadow var(--dur-base) var(--ease);
}

.upload-zone:hover:not(.is-disabled) {
  border-color: var(--brand-text);
}

.upload-zone:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.upload-zone.is-active {
  border-color: var(--brand-border);
  background: var(--brand-soft);
  box-shadow: 0 0 0 3px var(--brand-ring);
}

.upload-zone.is-disabled {
  background: var(--surface-sunken);
  color: var(--text-disabled);
  cursor: not-allowed;
}

.file-input {
  position: absolute;
  width: 1px;
  height: 1px;
  opacity: 0;
  pointer-events: none;
}

.upload-content {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-6);
  flex-wrap: wrap;
}

.upload-text {
  flex: 1;
  min-width: 240px;
}

.upload-title {
  margin: 0;
  font-size: var(--fs-h2);
  line-height: var(--lh-h2);
  font-weight: var(--fw-h2);
  color: var(--text-primary);
}

.upload-desc {
  margin: var(--space-2) 0 0;
  font-size: var(--fs-body-sm);
  line-height: 1.6;
  color: var(--text-secondary);
}

.drag-hint {
  margin: var(--space-2) 0 0;
  font-size: var(--fs-body-sm);
  color: var(--brand-text);
}

.upload-error {
  margin: var(--space-2) 0 0;
  font-size: var(--fs-caption);
  color: var(--danger);
}

.upload-progress {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  margin-top: var(--space-3);
}

.progress-track {
  flex: 1;
  max-width: 240px;
  height: 2px;
  border-radius: var(--radius-pill);
  background: var(--surface-sunken);
  overflow: hidden;
}

.progress-fill {
  display: block;
  height: 100%;
  border-radius: var(--radius-pill);
  background: var(--brand);
  transition: width var(--dur-slow) var(--ease);
}

.progress-label {
  font-size: var(--fs-caption);
  color: var(--text-secondary);
}

.upload-actions {
  display: flex;
  flex: none;
  align-items: center;
  gap: var(--space-3);
}
</style>
