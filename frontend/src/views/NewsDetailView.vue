<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { NButton, useMessage } from 'naive-ui'
import DOMPurify from 'dompurify'
import { getNews, updateNews } from '@/api/news'
import type { NewsArticle } from '@/types/api'

const route = useRoute()
const router = useRouter()
const message = useMessage()

const article = ref<NewsArticle | null>(null)
const loading = ref(true)
const loadError = ref('')
const busy = ref(false)

const articleId = computed(() => String(route.params.id || ''))
const originalLink = computed(() => article.value?.original_url || article.value?.source_url || '')

// 正文来自外部 RSS，按白名单消毒后再渲染；补全链接 rel 防止 tabnabbing。
DOMPurify.addHook('afterSanitizeAttributes', node => {
  if (node.tagName === 'A') node.setAttribute('rel', 'noopener noreferrer')
})
const sanitizedContent = computed(() => DOMPurify.sanitize(article.value?.content || ''))

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    const data = await getNews(articleId.value)
    if (!data) {
      loadError.value = '新闻不存在或已删除'
      return
    }
    article.value = data
    if (!data.is_read) {
      const updated = await updateNews(data.id, { is_read: true })
      if (updated) article.value = { ...data, ...updated }
    }
  } catch (error) {
    loadError.value = error instanceof Error ? error.message : '新闻加载失败'
  } finally {
    loading.value = false
  }
}

async function toggleBookmark() {
  if (!article.value || busy.value) return
  busy.value = true
  try {
    const updated = await updateNews(article.value.id, { is_bookmarked: !article.value.is_bookmarked })
    if (updated) {
      article.value = { ...article.value, ...updated }
      message.success(updated.is_bookmarked ? '已收藏' : '已取消收藏')
    }
  } catch (error) {
    message.error(error instanceof Error ? error.message : '操作失败')
  } finally {
    busy.value = false
  }
}

async function markUnread() {
  if (!article.value || busy.value) return
  busy.value = true
  try {
    const updated = await updateNews(article.value.id, { is_read: false })
    if (updated) {
      article.value = { ...article.value, ...updated }
      message.success('已标记为未读')
    }
  } catch (error) {
    message.error(error instanceof Error ? error.message : '操作失败')
  } finally {
    busy.value = false
  }
}

function openOriginal() {
  if (!originalLink.value) return
  window.open(originalLink.value, '_blank', 'noopener,noreferrer')
}

function goBack() {
  if (window.history.length > 1) router.back()
  else void router.push({ name: 'news' })
}

function formatTime(value?: string | null) {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  return new Intl.DateTimeFormat('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  }).format(date)
}

onMounted(load)
</script>

<template>
  <article class="news-detail">
    <button type="button" class="back-btn" @click="goBack">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path d="M15 6l-6 6 6 6" />
      </svg>
      返回新闻列表
    </button>

    <div v-if="loading" class="state">正在加载…</div>

    <div v-else-if="loadError" class="state state--error">
      {{ loadError }}
      <n-button size="small" @click="load">重试</n-button>
    </div>

    <template v-else-if="article">
      <header class="article-head">
        <div class="meta">
          <span v-if="article.category" class="category">{{ article.category }}</span>
          <time :datetime="article.published_at">{{ formatTime(article.published_at) }}</time>
          <span v-if="article.author" class="author">{{ article.author }}</span>
        </div>
        <h1>{{ article.title }}</h1>
      </header>

      <div v-if="article.content" class="article-body" v-html="sanitizedContent"></div>
      <p v-else-if="article.summary" class="article-body article-body--plain">{{ article.summary }}</p>

      <footer class="article-foot">
        <div class="foot-actions">
          <n-button :loading="busy" @click="toggleBookmark">
            {{ article.is_bookmarked ? '取消收藏' : '收藏' }}
          </n-button>
          <n-button :loading="busy" @click="markUnread">标记未读</n-button>
          <n-button v-if="originalLink" type="primary" @click="openOriginal">查看原文</n-button>
        </div>
        <div class="foot-links">
          <a :href="article.source_url" target="_blank" rel="noopener noreferrer">在 AIHOT 打开</a>
          <span v-if="article.original_url" class="dot">·</span>
          <a v-if="article.original_url" :href="article.original_url" target="_blank" rel="noopener noreferrer">原文链接</a>
        </div>
      </footer>
    </template>
  </article>
</template>

<style scoped>
.news-detail {
  max-width: var(--reading-max);
  margin: 0 auto;
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
}

.back-btn {
  align-self: flex-start;
  display: inline-flex;
  align-items: center;
  gap: var(--space-1);
  padding: var(--space-1) var(--space-2);
  border: 0;
  border-radius: var(--radius-control);
  background: transparent;
  color: var(--text-secondary);
  font-size: var(--fs-caption);
  cursor: pointer;
}

.back-btn:hover {
  background: var(--surface-hover);
  color: var(--text-primary);
}

.back-btn svg {
  width: 16px;
  height: 16px;
}

.state {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: var(--space-2);
  padding: var(--space-16) var(--space-4);
  color: var(--text-tertiary);
  font-size: var(--fs-body-sm);
}

.state--error {
  flex-direction: column;
  color: var(--danger);
}

.article-head {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
  padding-bottom: var(--space-4);
  border-bottom: 1px solid var(--border-subtle);
}

.meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-2);
  color: var(--text-tertiary);
  font-size: var(--fs-caption);
}

.category {
  padding: 1px var(--space-2);
  border-radius: var(--radius-pill);
  background: var(--brand-soft);
  color: var(--brand-text);
  font-weight: var(--fw-caption);
}

.author {
  color: var(--text-secondary);
}

.article-head h1 {
  font-size: var(--fs-display);
  line-height: var(--lh-display);
  font-weight: var(--fw-display);
  color: var(--text-primary);
}

.article-body {
  color: var(--text-primary);
  font-size: 15px;
  line-height: 1.8;
}

.article-body--plain {
  color: var(--text-secondary);
}

.article-body :deep(p) {
  margin: 0 0 var(--space-3);
}

.article-body :deep(a) {
  color: var(--brand-text);
  text-decoration: underline;
  text-underline-offset: 2px;
  word-break: break-all;
}

.article-body :deep(blockquote) {
  margin: var(--space-3) 0;
  padding: var(--space-2) var(--space-4);
  border-left: 3px solid var(--brand-border);
  background: var(--surface-sunken);
  color: var(--text-secondary);
}

.article-body :deep(img) {
  max-width: 100%;
  border-radius: var(--radius-control);
}

.article-body :deep(ul),
.article-body :deep(ol) {
  padding-left: 1.4em;
  margin: 0 0 var(--space-3);
}

.article-foot {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
  padding-top: var(--space-4);
  border-top: 1px solid var(--border-subtle);
}

.foot-actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}

.foot-links {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-1);
  color: var(--text-tertiary);
  font-size: var(--fs-caption);
}

.foot-links a {
  color: var(--text-secondary);
  text-decoration: none;
}

.foot-links a:hover {
  color: var(--brand-text);
  text-decoration: underline;
}

.dot {
  color: var(--text-disabled);
}
</style>
