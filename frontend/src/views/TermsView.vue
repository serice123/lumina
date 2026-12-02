<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { NButton, NInput, NSelect, NTabPane, NTabs, useMessage } from 'naive-ui'
import { EmptyState, FlashCard } from '@/components'
import { audioUrl, listTerms, listWords } from '@/api/terms'
import type { TermCard, WordCard } from '@/types/api'

const message = useMessage()
const route = useRoute()
const router = useRouter()
const terms = ref<TermCard[]>([])
const words = ref<WordCard[]>([])
const flipped = ref<Record<string, boolean>>({})

const activeTab = ref<'terms' | 'words'>('terms')
const keyword = ref(typeof route.query.q === 'string' ? route.query.q : '')
const categoryFilter = ref<string>('')
const letterFilter = ref<string>('')

const loading = ref(true)
const loadError = ref('')

function wordKey(word: WordCard) { return 'w-' + word.id }
function termKey(term: TermCard) { return 't-' + term.id }

function termCategory(term: TermCard): string {
  return String(term.source_ref?.category || term.source_name || '未分类').trim() || '未分类'
}

function termSource(term: TermCard): string {
  const doc = term.source_ref?.doc_name || term.source_name || ''
  const locator = term.source_ref?.page ? `第 ${term.source_ref.page} 页` : (term.source_locator || '')
  return [doc, locator].filter(Boolean).join(' · ')
}

function wordInitial(word: WordCard): string {
  const ch = String(word.word || '').trim().charAt(0).toUpperCase()
  return /^[A-Z]$/.test(ch) ? ch : '#'
}

const categoryOptions = computed(() => {
  const set = new Set<string>()
  for (const term of terms.value) set.add(termCategory(term))
  return [
    { label: '全部分类', value: '' },
    ...[...set].sort((a, b) => a.localeCompare(b, 'zh')).map(name => ({ label: name, value: name })),
  ]
})

const letterOptions = computed(() => {
  const set = new Set(words.value.map(wordInitial))
  const letters = [...set].filter(x => x !== '#').sort()
  if (set.has('#')) letters.push('#')
  return [
    { label: '全部字母', value: '' },
    ...letters.map(letter => ({ label: letter === '#' ? '其他' : letter, value: letter })),
  ]
})

const filteredTerms = computed(() => {
  const q = keyword.value.trim().toLowerCase()
  return terms.value.filter((term) => {
    if (categoryFilter.value && termCategory(term) !== categoryFilter.value) return false
    if (!q) return true
    const hay = [
      term.name,
      term.definition,
      term.explanation,
      term.source_name,
      term.source_ref?.category,
      term.source_ref?.doc_name,
    ].filter(Boolean).join(' ').toLowerCase()
    return hay.includes(q)
  })
})

const filteredWords = computed(() => {
  const q = keyword.value.trim().toLowerCase()
  return words.value.filter((word) => {
    if (letterFilter.value && wordInitial(word) !== letterFilter.value) return false
    if (!q) return true
    const hay = [word.word, word.phonetic, word.meaning].filter(Boolean).join(' ').toLowerCase()
    return hay.includes(q)
  })
})

/** 后端音频优先（词卡可能已有 audio_url）；signal 中止时停 audio，交由 useTts 做 8s 超时。 */
function playBackendAudio(word: WordCard) {
  return (_text: string, signal: AbortSignal): Promise<void> =>
    new Promise<void>((resolve, reject) => {
      const audio = new Audio(audioUrl(word))
      const cleanup = () => {
        audio.onended = null
        audio.onerror = null
        signal.removeEventListener('abort', onAbort)
      }
      const onAbort = () => {
        audio.pause()
        audio.removeAttribute('src')
        cleanup()
        reject(new DOMException('发音已中止', 'AbortError'))
      }
      audio.onended = () => { cleanup(); resolve() }
      audio.onerror = () => { cleanup(); reject(new Error('音频播放失败')) }
      signal.addEventListener('abort', onAbort, { once: true })
      if (signal.aborted) { onAbort(); return }
      void audio.play().catch((err: unknown) => {
        cleanup()
        reject(err instanceof Error ? err : new Error(String(err)))
      })
    })
}

function onTtsError() {
  // 保留重试入口：卡面发音按钮仍在，用户可再次点击；不自动循环。
  message.error('发音暂不可用，可再次点击重试')
}

function resetFilters() {
  keyword.value = ''
  categoryFilter.value = ''
  letterFilter.value = ''
}

function goUpload() {
  void router.push({ name: 'knowledge' })
}

onMounted(async () => {
  loading.value = true
  try {
    const [t, w] = await Promise.all([
      listTerms({ page: 1, page_size: 500 }),
      listWords({ page: 1, page_size: 500 }),
    ])
    terms.value = t
    words.value = w
    loadError.value = ''
  } catch {
    terms.value = []
    words.value = []
    loadError.value = '术语与单词加载失败，可刷新页面重试'
  } finally {
    loading.value = false
  }
})
</script>

<template>
  <section class="page">
    <header class="page-head">
      <div>
        <h1 class="page-title">术语与单词</h1>
        <p class="page-desc">术语与单词分开浏览；可用搜索和筛选快速定位</p>
      </div>
    </header>

    <div class="panel filters">
      <n-input
        v-model:value="keyword"
        class="filter search"
        clearable
        placeholder="搜索名称 / 释义 / 分类"
      />
      <n-select
        v-if="activeTab === 'terms'"
        v-model:value="categoryFilter"
        class="filter"
        :options="categoryOptions"
        placeholder="分类"
      />
      <n-select
        v-else
        v-model:value="letterFilter"
        class="filter narrow"
        :options="letterOptions"
        placeholder="首字母"
      />
      <n-button quaternary @click="resetFilters">清空筛选</n-button>
    </div>

    <div v-if="loadError" class="load-error" role="alert">{{ loadError }}</div>

    <n-tabs v-model:value="activeTab" type="segment" animated class="tabs">
      <n-tab-pane name="terms" :tab="`AI 术语 ${filteredTerms.length}/${terms.length}`">
        <div v-if="filteredTerms.length" class="grid">
          <FlashCard
            v-for="term in filteredTerms"
            :key="term.id"
            v-model:flipped="flipped[termKey(term)]"
            :front="term.name"
            :back="term.definition || term.explanation || '暂无释义'"
            :label="termCategory(term) === '未分类' ? '术语' : `术语 · ${termCategory(term)}`"
            :source="termSource(term)"
            @tts-error="onTtsError"
          />
        </div>
        <EmptyState
          v-else
          :title="terms.length ? '没有匹配的术语' : '还没有术语'"
          :description="terms.length
            ? '换个关键词或分类，也可以清空筛选重新浏览'
            : '上传资料并生成题目后，术语会自动提取到这里'"
          :action-label="terms.length ? '清空筛选' : '去知识库上传资料'"
          @action="terms.length ? resetFilters() : goUpload()"
        />
      </n-tab-pane>

      <n-tab-pane name="words" :tab="`英文单词 ${filteredWords.length}/${words.length}`">
        <div class="letter-bar" role="group" aria-label="按首字母筛选单词">
          <button
            type="button"
            class="letter-chip"
            :class="{ active: !letterFilter }"
            :aria-pressed="!letterFilter"
            @click="letterFilter = ''"
          >全部</button>
          <button
            v-for="opt in letterOptions.slice(1)"
            :key="opt.value"
            type="button"
            class="letter-chip"
            :class="{ active: letterFilter === opt.value }"
            :aria-pressed="letterFilter === opt.value"
            @click="letterFilter = opt.value"
          >{{ opt.label }}</button>
        </div>
        <div v-if="filteredWords.length" class="grid">
          <FlashCard
            v-for="word in filteredWords"
            :key="word.id"
            v-model:flipped="flipped[wordKey(word)]"
            :front="word.word"
            :back="word.meaning || '暂无释义'"
            label="单词"
            :phonetic="word.phonetic"
            :explanation="word.explanation || ''"
            meaning-label="翻译"
            explanation-label="解释"
            :word="word.word"
            :play="playBackendAudio(word)"
            @tts-error="onTtsError"
          />
        </div>
        <EmptyState
          v-else
          :title="words.length ? '没有匹配的单词' : '还没有单词'"
          :description="words.length
            ? '换个关键词或首字母，也可以清空筛选重新浏览'
            : '上传含英文的资料后，单词会自动提取到这里'"
          :action-label="words.length ? '清空筛选' : '去知识库上传资料'"
          @action="words.length ? resetFilters() : goUpload()"
        />
      </n-tab-pane>
    </n-tabs>
  </section>
</template>

<style scoped>
.filters {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-3);
  align-items: center;
  padding: var(--space-4);
  margin-bottom: var(--space-4);
}
.filter { width: 220px; }
.filter.search { width: min(360px, 100%); flex: 1 1 220px; }
.filter.narrow { width: 150px; }
.tabs { margin-top: var(--space-1); }
.load-error {
  margin-bottom: var(--space-4);
  color: var(--danger);
  font-size: var(--fs-caption);
}

.letter-bar {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
  margin: var(--space-1) 0 var(--space-4);
}
.letter-chip {
  position: relative;
  min-width: 36px;
  height: 32px;
  padding: 0 var(--space-3);
  border: 1px solid var(--border);
  border-radius: var(--radius-control);
  background: var(--surface);
  color: var(--text-secondary);
  font-size: var(--fs-body-sm);
  cursor: pointer;
  transition: background-color var(--dur-fast) var(--ease), border-color var(--dur-fast) var(--ease), color var(--dur-fast) var(--ease);
}
/* 视觉 32px，热区透明扩至 ≥44px */
.letter-chip::before {
  content: '';
  position: absolute;
  inset: -6px -4px;
}
.letter-chip:hover {
  border-color: var(--border-strong);
  background: var(--surface-hover);
  color: var(--text-primary);
}
.letter-chip.active {
  border-color: var(--brand-border);
  background: var(--brand-soft);
  color: var(--brand-text);
  font-weight: var(--fw-h3);
}

/* 闪卡列数：xl4 / lg3 / md2 / sm2 / xs1，gap 16 */
.grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: var(--space-4);
}
@media (max-width: 1439px) {
  .grid { grid-template-columns: repeat(3, minmax(0, 1fr)); }
}
@media (max-width: 1199px) {
  .grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 767px) {
  .grid { grid-template-columns: minmax(0, 1fr); }
  .filter, .filter.narrow, .filter.search { width: 100%; flex: none; }
}
</style>
