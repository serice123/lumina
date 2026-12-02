<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { NButton, NInput, NPagination, useMessage } from 'naive-ui'
import { EmptyState } from '@/components'
import { listNews, syncNews, updateNews } from '@/api/news'
import type { NewsArticle, NewsSyncStatus } from '@/types/api'

type NewsFilter = 'all' | 'unread' | 'bookmarked'

const router = useRouter()
const message = useMessage()

const items = ref<NewsArticle[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = 20
const filter = ref<NewsFilter>('all')
const keyword = ref('')
const loading = ref(true)
const syncing = ref(false)
const loadError = ref('')
const sync = ref<NewsSyncStatus | null>(null)
const unreadCount = ref(0)
const bookmarkedCount = ref(0)

const tabs: { key: NewsFilter; label: string }[] = [
  { key: 'all', label: '全部' },
  { key: 'unread', label: '未读' },
  { key: 'bookmarked', label: '已收藏' },
]

const activeCount = computed(() => {
  if (filter.value === 'unread') return unreadCount.value
  if (filter.value === 'bookmarked') return bookmarkedCount.value
  return total.value
})

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    const result = await listNews({
      filter: filter.value,
      keyword: keyword.value.trim() || undefined,
      page: page.value,
      page_size: pageSize,
    })
    items.value = result.items
    total.value = result.total
    unreadCount.value = result.unread_count
    bookmarkedCount.value = result.bookmarked_count
    sync.value = result.sync
  } catch (error) {
    loadError.value = error instanceof Error ? error.message : '新闻加载失败'
    items.value = []
    total.value = 0
  } finally {
    loading.value = false
  }
}

async function refresh() {
  if (syncing.value) return
  syncing.value = true
  try {
    const result = await syncNews()
    message.success(result?.message || '同步完成')
    page.value = 1
    await load()
  } catch (error) {
    message.error(error instanceof Error ? error.message : '同步失败，请稍后重试')
  } finally {
    syncing.value = false
  }
}

function openArticle(item: NewsArticle) {
  void router.push({ name: 'news-detail', params: { id: item.id } })
}

async function toggleBookmark(item: NewsArticle) {
  try {
    const updated = await updateNews(item.id, { is_bookmarked: !item.is_bookmarked })
    if (updated) {
      item.is_bookmarked = updated.is_bookmarked
      bookmarkedCount.value = Math.max(0, bookmarkedCount.value + (updated.is_bookmarked ? 1 : -1))
      if (filter.value === 'bookmarked') await load()
    }
  } catch (error) {
    message.error(error instanceof Error ? error.message : '收藏失败')
  }
}

function onPage(next: number) {
  page.value = next
  void load()
}

function selectFilter(next: NewsFilter) {
  if (filter.value === next) return
  filter.value = next
  page.value = 1
  void load()
}

function onTabKeydown(event: KeyboardEvent) {
  const keys = ['ArrowLeft', 'ArrowRight', 'Home', 'End']
  if (!keys.includes(event.key)) return
  event.preventDefault()
  const index = tabs.findIndex(tab => tab.key === filter.value)
  const next =
    event.key === 'Home'
      ? 0
      : event.key === 'End'
        ? tabs.length - 1
        : (index + (event.key === 'ArrowRight' ? 1 : -1) + tabs.length) % tabs.length
  selectFilter(tabs[next]!.key)
  const container = document.querySelector<HTMLElement>('[role="tablist"][aria-label="新闻筛选"]')
  container?.querySelectorAll<HTMLElement>('[role="tab"]')[next]?.focus()
}

let searchTimer: ReturnType<typeof setTimeout> | null = null
watch(keyword, () => {
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = setTimeout(() => {
    page.value = 1
    void load()
  }, 300)
})

function formatTime(value?: string | null) {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  return new Intl.DateTimeFormat('zh-CN', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  }).format(date)
}

onMounted(load)
onBeforeUnmount(() => {
  if (searchTimer) clearTimeout(searchTimer)
})
</script>

<template>
  <section class="news-page">
    <header class="page-head">
      <div>
        <h1>AI 新闻</h1>
        <p class="subtitle">镜像同步自 aihot.news，每 {{ sync?.interval_minutes ?? 30 }} 分钟自动更新一次</p>
      </div>
      <n-button type="primary" :loading="syncing" @click="refresh">
        {{ syncing ? '同步中…' : '立即刷新' }}
      </n-button>
    </header>

    <div class="sync-bar" :class="{ 'sync-bar--warn': sync && !sync.healthy }">
      <span>最后同步：{{ formatTime(sync?.last_success_at) }}</span>
      <span>本次新增：{{ sync?.last_new_count ?? 0 }} 条</span>
      <span>下次预计：{{ formatTime(sync?.next_run_at) }}</span>
      <span v-if="sync && !sync.healthy" class="sync-warn">
        同步异常（连续失败 {{ sync.consecutive_failures }} 次）：{{ sync.last_error || '源站暂不可达' }}
      </span>
    </div>

    <div class="toolbar">
      <div class="filters" role="tablist" aria-label="新闻筛选">
        <button
          v-for="tab in tabs"
          :key="tab.key"
          type="button"
          role="tab"
          class="filter-chip"
          :class="{ 'is-active': filter === tab.key }"
          :aria-selected="filter === tab.key"
          :id="`news-tab-${tab.key}`"
          aria-controls="news-panel"
          :tabindex="filter === tab.key ? 0 : -1"
          @click="selectFilter(tab.key)"
          @keydown="onTabKeydown"
        >
          {{ tab.label }}
          <span class="chip-count">{{ tab.key === 'all' ? total : tab.key === 'unread' ? unreadCount : bookmarkedCount }}</span>
        </button>
      </div>
      <n-input
        v-model:value="keyword"
        class="search"
        clearable
        placeholder="搜索标题或摘要"
        aria-label="搜索新闻"
      />
    </div>

    <div id="news-panel" role="tabpanel" :aria-labelledby="`news-tab-${filter}`">
    <div v-if="loading" class="state">
      <span class="spinner" aria-hidden="true"></span>
      正在加载新闻…
    </div>

    <div v-else-if="loadError" class="state state--error">
      {{ loadError }}
      <n-button size="small" @click="load">重试</n-button>
    </div>

    <empty-state
      v-else-if="!items.length"
      compact
      title="暂无新闻"
      :description="keyword ? '没有匹配关键词的新闻，换个词试试。' : '点击右上角「立即刷新」从源站同步最新文章。'"
    />

    <template v-else>
      <ul class="news-list">
        <li v-for="item in items" :key="item.id" class="news-item" :class="{ 'is-read': item.is_read }">
          <a
            class="item-main"
            :href="`/news/${item.id}`"
            :aria-label="item.title"
            @click.prevent="openArticle(item)"
          >
            <div class="item-meta">
              <span v-if="item.category" class="category">{{ item.category }}</span>
              <time :datetime="item.published_at">{{ formatTime(item.published_at) }}</time>
              <span v-if="!item.is_read" class="unread-dot">未读</span>
            </div>
            <h2 class="item-title">{{ item.title }}</h2>
            <p v-if="item.summary" class="item-summary">{{ item.summary }}</p>
            <div class="item-source">{{ item.author || 'AIHOT' }}</div>
          </a>
          <button
            type="button"
            class="bookmark-btn"
            :class="{ 'is-active': item.is_bookmarked }"
            :aria-label="item.is_bookmarked ? '取消收藏' : '收藏'"
            :title="item.is_bookmarked ? '取消收藏' : '收藏'"
            @click.stop="toggleBookmark(item)"
          >
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <path d="M6.5 4h11a1 1 0 0 1 1 1v15l-6.5-4-6.5 4V5a1 1 0 0 1 1-1z" />
            </svg>
          </button>
        </li>
      </ul>

      <n-pagination
        v-if="total > pageSize"
        :page="page"
        :page-size="pageSize"
        :item-count="total"
        @update:page="onPage"
      />
    </template>
    </div>

    <p v-if="!loading && items.length" class="list-foot">共 {{ activeCount }} 条 · 数据来源 aihot.news</p>
  </section>
</template>

<style scoped>
.news-page {
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
}

.page-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--space-4);
}

.page-head h1 {
  font-size: var(--fs-h1);
  line-height: var(--lh-h1);
  font-weight: var(--fw-h1);
  color: var(--text-primary);
}

.subtitle {
  margin-top: var(--space-1);
  font-size: var(--fs-body-sm);
  line-height: var(--lh-body-sm);
  color: var(--text-tertiary);
}

.sync-bar {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2) var(--space-4);
  padding: var(--space-3) var(--space-4);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-card);
  background: var(--surface);
  color: var(--text-secondary);
  font-size: var(--fs-caption);
  line-height: var(--lh-caption);
}

.sync-bar--warn {
  border-color: var(--warning-border);
  background: var(--warning-soft);
  color: var(--warning-strong);
}

.sync-warn {
  flex-basis: 100%;
}

.toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
  flex-wrap: wrap;
}

.filters {
  display: flex;
  gap: var(--space-1);
  padding: 3px;
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-pill);
  background: var(--surface-sunken);
}

.filter-chip {
  display: inline-flex;
  align-items: center;
  gap: var(--space-1);
  min-height: 30px;
  padding: 0 var(--space-3);
  border: 0;
  border-radius: var(--radius-pill);
  background: transparent;
  color: var(--text-secondary);
  font-size: var(--fs-caption);
  font-weight: var(--fw-caption);
  cursor: pointer;
  transition: background-color var(--dur-fast) var(--ease), color var(--dur-fast) var(--ease);
}

.filter-chip:hover {
  color: var(--text-primary);
}

.filter-chip.is-active {
  background: var(--surface);
  color: var(--brand-text);
  box-shadow: var(--shadow-1);
}

.chip-count {
  color: var(--text-tertiary);
  font-variant-numeric: tabular-nums;
}

.filter-chip.is-active .chip-count {
  color: var(--brand-text);
}

.search {
  width: min(320px, 100%);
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

.spinner {
  width: 14px;
  height: 14px;
  border: 2px solid var(--border-strong);
  border-top-color: var(--brand);
  border-radius: 50%;
  animation: news-spin 700ms linear infinite;
}

@keyframes news-spin {
  to { transform: rotate(360deg); }
}

.news-list {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
  margin: 0;
  padding: 0;
  list-style: none;
}

.news-item {
  display: flex;
  align-items: flex-start;
  gap: var(--space-2);
  padding: var(--space-4);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-card);
  background: var(--surface);
  transition: border-color var(--dur-fast) var(--ease), background-color var(--dur-fast) var(--ease);
}

.news-item:hover {
  border-color: var(--border-strong);
  background: var(--surface-raised);
}

.item-main {
  flex: 1;
  min-width: 0;
  cursor: pointer;
  outline: none;
  color: inherit;
  text-decoration: none;
}

.item-main:focus-visible {
  box-shadow: var(--focus-ring);
  border-radius: var(--radius-control);
}

.item-meta {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  color: var(--text-tertiary);
  font-size: var(--fs-caption);
  line-height: var(--lh-caption);
}

.category {
  padding: 1px var(--space-2);
  border-radius: var(--radius-pill);
  background: var(--brand-soft);
  color: var(--brand-text);
  font-weight: var(--fw-caption);
}

.unread-dot {
  color: var(--danger);
}

.item-title {
  margin-top: var(--space-1);
  font-size: var(--fs-h2);
  line-height: var(--lh-h2);
  font-weight: var(--fw-h2);
  color: var(--text-primary);
}

.news-item.is-read .item-title {
  color: var(--text-secondary);
  font-weight: var(--fw-body);
}

.item-summary {
  margin-top: var(--space-1);
  color: var(--text-secondary);
  font-size: var(--fs-body-sm);
  line-height: 1.6;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.item-source {
  margin-top: var(--space-2);
  color: var(--text-tertiary);
  font-size: var(--fs-caption);
}

.bookmark-btn {
  flex: none;
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  border: 1px solid transparent;
  border-radius: var(--radius-control);
  background: transparent;
  color: var(--text-tertiary);
  cursor: pointer;
  transition: background-color var(--dur-fast) var(--ease), color var(--dur-fast) var(--ease);
}

.bookmark-btn:hover {
  background: var(--surface-sunken);
  color: var(--text-primary);
}

.bookmark-btn.is-active {
  color: var(--warning);
}

.bookmark-btn.is-active svg {
  fill: currentColor;
}

.bookmark-btn svg {
  width: 18px;
  height: 18px;
}

.list-foot {
  text-align: center;
  color: var(--text-tertiary);
  font-size: var(--fs-caption);
}

@media (max-width: 640px) {
  .page-head {
    flex-direction: column;
  }

  .search {
    width: 100%;
  }
}
</style>
