<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { NAlert, NButton, NTag, useDialog, useMessage } from 'naive-ui'
import { EmptyState } from '@/components'
import {
  activateReviewPlan,
  cancelReviewPlan,
  deleteReviewPlan,
  fetchPlanOverview,
  fetchTodayPlans,
  generateReviewPlans,
  removePlanItem,
  updatePlanItemStatus,
  type PlanOverview,
  type ReviewPlan,
  type ReviewPlanItem,
} from '@/api/reviewPlans'

const router = useRouter()
const message = useMessage()
const dialog = useDialog()

const loading = ref(true)
const generating = ref(false)
const error = ref('')
const active = ref<ReviewPlan | null>(null)
const candidates = ref<ReviewPlan[]>([])
const overview = ref<PlanOverview>({
  plan_date: '',
  today_completed: [],
  today_cancelled: [],
  recent: [],
  themes: [],
})
const planDate = ref('')

const pendingCandidates = computed(() =>
  candidates.value.filter(p => p.status === 'pending' && (!active.value || p.id !== active.value.id)),
)

const recentPlans = computed(() =>
  overview.value.recent.filter(p => !active.value || p.id !== active.value.id || p.status !== 'active'),
)

const hasOverview = computed(() =>
  overview.value.today_completed.length > 0
  || overview.value.today_cancelled.length > 0
  || recentPlans.value.length > 0
  || overview.value.themes.length > 0,
)

const ITEM_TYPE_LABEL: Record<string, string> = {
  quiz: '练习题',
  wrong_question: '错题',
  term_review: '术语',
}

const STATUS_LABEL: Record<string, string> = {
  pending: '待完成',
  done: '已完成',
  skipped: '已跳过',
  active: '进行中',
  completed: '已完成',
  abandoned: '已取消',
}

async function refresh(silent = false) {
  if (!silent) loading.value = true
  error.value = ''
  try {
    const today = await fetchTodayPlans()
    active.value = today.active
    candidates.value = today.candidates || []
    planDate.value = today.plan_date
    overview.value = await fetchPlanOverview(20)
  } catch (e) {
    error.value = e instanceof Error ? e.message : '加载失败'
  } finally {
    loading.value = false
  }
}

function applyActivePlan(plan: ReviewPlan) {
  active.value = plan
  const recent = overview.value.recent.filter(p => p.id !== plan.id)
  overview.value = {
    ...overview.value,
    recent: plan.status === 'active' || plan.status === 'completed' ? [plan, ...recent] : recent,
  }
}

async function onGenerate() {
  generating.value = true
  error.value = ''
  try {
    const plans = await generateReviewPlans()
    candidates.value = plans
    message.success(`已生成 ${plans.length} 个方案`)
    await refresh(true)
  } catch (e) {
    error.value = e instanceof Error ? e.message : '生成失败'
  } finally {
    generating.value = false
  }
}

async function onActivate(plan: ReviewPlan) {
  try {
    applyActivePlan(await activateReviewPlan(plan.id))
    message.success(`已激活「${plan.title}」`)
    await refresh(true)
  } catch (e) {
    message.error(e instanceof Error ? e.message : '激活失败')
  }
}

function onCancel() {
  const plan = active.value
  if (!plan) return
  dialog.warning({
    title: '取消今日计划',
    content: `确定取消「${plan.title}」？进度会保留，但不再继续执行。`,
    positiveText: '取消计划',
    negativeText: '再想想',
    onPositiveClick: async () => {
      try {
        await cancelReviewPlan(plan.id)
        message.success('已取消今日计划')
        await refresh(true)
      } catch (e) {
        message.error(e instanceof Error ? e.message : '取消失败')
      }
    },
  })
}

function onDeletePlan(plan: ReviewPlan) {
  dialog.error({
    title: '删除计划',
    content: `确定删除「${plan.title}」？计划与条目都会清掉，不可恢复。`,
    positiveText: '删除',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        await deleteReviewPlan(plan.id)
        message.success('已删除')
        await refresh(true)
      } catch (e) {
        message.error(e instanceof Error ? e.message : '删除失败')
      }
    },
  })
}

async function markItem(item: ReviewPlanItem, status: 'done' | 'skipped' | 'pending') {
  try {
    applyActivePlan(await updatePlanItemStatus(item.id, status))
  } catch (e) {
    message.error(e instanceof Error ? e.message : '更新失败')
  }
}

function removeItem(item: ReviewPlanItem) {
  dialog.warning({
    title: '移除条目',
    content: `从计划中移除「${item.title}」？不影响题目本身。`,
    positiveText: '移除',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        applyActivePlan(await removePlanItem(item.id))
        message.success('已移除')
      } catch (e) {
        message.error(e instanceof Error ? e.message : '移除失败')
      }
    },
  })
}

function jumpToItem(item: ReviewPlanItem) {
  if (item.item_type === 'wrong_question') {
    void router.push({ name: 'practice', query: { wrong_only: '1' } })
    return
  }
  if (item.item_type === 'term_review') {
    void router.push({ name: 'terms', query: { q: item.title || '' } })
    return
  }
  const query: Record<string, string> = {}
  if (item.doc_id) query.doc_id = String(item.doc_id)
  void router.push({ name: 'practice', query })
}

onMounted(() => {
  void refresh()
})
</script>

<template>
  <div class="page">
    <header class="page-head">
      <div>
        <h1>复习计划</h1>
        <p>AI 生成今日方案，你挑选、微调，再按条目推进；没空可随时取消。</p>
      </div>
      <div class="head-actions">
        <NButton :loading="generating" type="primary" @click="onGenerate">
          {{ active || pendingCandidates.length ? '重新生成方案' : '生成今日方案' }}
        </NButton>
        <NButton v-if="active" quaternary @click="onCancel">取消今日计划</NButton>
        <NButton v-if="active" quaternary type="error" @click="onDeletePlan(active)">删除计划</NButton>
      </div>
    </header>

    <NAlert v-if="error" type="error" style="margin-bottom: 16px" :title="error" />

    <section v-if="loading" class="muted">加载中…</section>

    <template v-else>
      <section v-if="active" class="panel">
        <div class="panel-title-row">
          <div>
            <h2>{{ active.title }}</h2>
            <p class="sub">{{ active.focus_label }} · 约 {{ active.total_minutes }} 分钟 · {{ planDate }}</p>
          </div>
          <div class="progress-pill">
            {{ active.progress.done }}/{{ active.progress.total }} 完成
            <span v-if="active.progress.skipped"> · 跳过 {{ active.progress.skipped }}</span>
          </div>
        </div>

        <div v-if="active.categories?.length" class="tags">
          <NTag v-for="c in active.categories.slice(0, 8)" :key="c" size="small" :bordered="false">{{ c }}</NTag>
        </div>

        <ul class="item-list">
          <li v-for="item in active.items" :key="item.id" :class="['item', item.status]">
            <button type="button" class="item-main" @click="jumpToItem(item)">
              <span class="type">{{ ITEM_TYPE_LABEL[item.item_type] || item.item_type }}</span>
              <strong>{{ item.title }}</strong>
              <span class="meta">
                {{ item.knowledge_category || '未分类' }} · {{ item.estimated_minutes }} 分钟 ·
                {{ STATUS_LABEL[item.status] || item.status }}
              </span>
            </button>
            <div class="item-actions">
              <NButton
                v-if="item.status !== 'done'"
                size="tiny"
                secondary
                @click="markItem(item, 'done')"
              >
                完成
              </NButton>
              <NButton
                v-if="item.status === 'pending'"
                size="tiny"
                quaternary
                @click="markItem(item, 'skipped')"
              >
                跳过
              </NButton>
              <NButton
                v-if="item.status !== 'pending'"
                size="tiny"
                quaternary
                @click="markItem(item, 'pending')"
              >
                恢复
              </NButton>
              <NButton size="tiny" quaternary type="error" @click="removeItem(item)">移除</NButton>
            </div>
          </li>
        </ul>
      </section>

      <section v-if="!active && !pendingCandidates.length" class="panel empty-panel">
        <EmptyState title="还没有今日计划" description="点上方按钮，按错题与学习数据生成 2–3 套可选方案。" />
      </section>

      <section v-if="pendingCandidates.length" class="panel">
        <h2>{{ active ? '其他候选方案' : '选择今日方案' }}</h2>
        <p class="sub">选中后可再删条目、跳过或调整；其他候选会自动放弃。</p>
        <div class="cards">
          <article v-for="plan in pendingCandidates" :key="plan.id" class="card">
            <header>
              <h3>{{ plan.title }}</h3>
              <span>{{ plan.focus_label }}</span>
            </header>
            <p class="stat">约 {{ plan.total_minutes }} 分钟 · {{ plan.item_count }} 项</p>
            <div class="tags">
              <NTag v-for="c in plan.categories.slice(0, 5)" :key="c" size="small" :bordered="false">{{ c }}</NTag>
            </div>
            <ul class="preview">
              <li v-for="item in plan.items.slice(0, 4)" :key="item.id">
                {{ ITEM_TYPE_LABEL[item.item_type] || item.item_type }} · {{ item.title }}
              </li>
              <li v-if="plan.items.length > 4">…还有 {{ plan.items.length - 4 }} 项</li>
            </ul>
            <div class="card-actions">
              <NButton type="primary" @click="onActivate(plan)">选择此方案</NButton>
              <NButton quaternary type="error" @click="onDeletePlan(plan)">删除</NButton>
            </div>
          </article>
        </div>
      </section>

      <section v-if="hasOverview" class="panel overview-panel">
        <h2>学习回顾</h2>
        <p class="sub">只展示真正执行过的计划；未选用的候选不会出现在这里。</p>

        <div v-if="overview.today_completed.length" class="overview-block">
          <h3>今日已完成</h3>
          <ul class="history">
            <li v-for="plan in overview.today_completed" :key="`done-${plan.id}`">
              <div>
                <strong>{{ plan.title }}</strong>
                <span>完成率 {{ Math.round((plan.progress?.completion_rate || 0) * 100) }}% ·
                  {{ plan.progress?.done || 0 }}/{{ plan.item_count }} 项</span>
              </div>
              <div class="history-right">
                <NTag size="small" type="success" :bordered="false">已完成</NTag>
                <NButton size="tiny" quaternary type="error" @click="onDeletePlan(plan)">删除</NButton>
              </div>
            </li>
          </ul>
        </div>

        <div v-if="overview.themes.length" class="overview-block">
          <h3>主题进度</h3>
          <ul class="theme-list">
            <li v-for="theme in overview.themes" :key="theme.category">
              <div class="theme-head">
                <strong>{{ theme.category }}</strong>
                <span>{{ theme.done }}/{{ theme.total }}</span>
              </div>
              <div class="theme-bar" aria-hidden="true">
                <i :style="{ width: `${theme.total ? Math.round((theme.done / theme.total) * 100) : 0}%` }" />
              </div>
            </li>
          </ul>
        </div>

        <div v-if="recentPlans.length" class="overview-block">
          <h3>近期执行</h3>
          <ul class="history">
            <li v-for="plan in recentPlans" :key="`recent-${plan.id}`">
              <div>
                <strong>{{ plan.plan_date }} · {{ plan.title }}</strong>
                <span>{{ STATUS_LABEL[plan.status] || plan.status }} · 完成率
                  {{ Math.round((plan.progress?.completion_rate || 0) * 100) }}%</span>
              </div>
              <div class="history-right">
                <span class="muted">{{ plan.progress?.done || 0 }}/{{ plan.item_count }}</span>
                <NButton size="tiny" quaternary type="error" @click="onDeletePlan(plan)">删除</NButton>
              </div>
            </li>
          </ul>
        </div>

        <div v-if="overview.today_cancelled.length" class="overview-block">
          <h3>今日取消（曾开始）</h3>
          <ul class="history">
            <li v-for="plan in overview.today_cancelled" :key="`cancel-${plan.id}`">
              <div>
                <strong>{{ plan.title }}</strong>
                <span>已完成 {{ plan.progress?.done || 0 }}/{{ plan.item_count }} 后取消</span>
              </div>
              <div class="history-right">
                <NButton size="tiny" quaternary type="error" @click="onDeletePlan(plan)">删除</NButton>
              </div>
            </li>
          </ul>
        </div>
      </section>
    </template>
  </div>
</template>

<style scoped>
.page {
  max-width: 1080px;
  margin: 0 auto;
  padding: 8px 4px 48px;
}

.page-head {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  align-items: flex-start;
  margin-bottom: 20px;
}

.page-head h1 {
  margin: 0;
  font-size: 22px;
  color: var(--text-primary);
}

.page-head p,
.sub,
.muted {
  margin: 6px 0 0;
  color: var(--text-tertiary);
  font-size: 13px;
}

.head-actions {
  display: flex;
  gap: 8px;
  flex-shrink: 0;
}

.panel {
  background: var(--surface);
  border: 1px solid var(--border-subtle);
  border-radius: 14px;
  padding: 16px 18px;
  margin-bottom: 16px;
}

.panel h2 {
  margin: 0;
  font-size: 16px;
  color: var(--text-primary);
}

.panel-title-row {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  align-items: flex-start;
}

.progress-pill {
  flex-shrink: 0;
  padding: 6px 10px;
  border-radius: 999px;
  background: var(--brand-soft);
  color: var(--brand-text, var(--brand));
  font-size: 12px;
}

.tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin: 10px 0;
}

.cards {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
  gap: 12px;
  margin-top: 12px;
}

.card {
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 14px;
  background: var(--surface-raised, var(--surface));
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.card header h3 {
  margin: 0;
  font-size: 15px;
}

.card header span,
.stat {
  color: var(--text-tertiary);
  font-size: 12px;
}

.preview {
  list-style: none;
  margin: 0;
  padding: 0;
  font-size: 12px;
  color: var(--text-secondary);
  flex: 1;
}

.preview li {
  margin-bottom: 4px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.card-actions {
  display: flex;
  gap: 8px;
  margin-top: 4px;
}

.card-actions :deep(.n-button) {
  flex: 1;
}

.history-right {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}

.overview-panel h3 {
  margin: 0 0 8px;
  font-size: 13px;
  font-weight: 650;
  color: var(--text-secondary);
}

.overview-block + .overview-block {
  margin-top: 18px;
  padding-top: 14px;
  border-top: 1px solid var(--border-subtle);
}

.theme-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.theme-head {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  font-size: 13px;
}

.theme-head strong {
  color: var(--text-primary);
  font-weight: 550;
}

.theme-head span {
  color: var(--text-tertiary);
  font-size: 12px;
}

.theme-bar {
  margin-top: 6px;
  height: 6px;
  border-radius: 999px;
  background: var(--border-subtle);
  overflow: hidden;
}

.theme-bar i {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: var(--brand);
}

.item-list,
.history {
  list-style: none;
  margin: 12px 0 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.item {
  display: flex;
  gap: 8px;
  align-items: flex-start;
  border: 1px solid var(--border-subtle);
  border-radius: 10px;
  padding: 8px;
}

.item.done {
  opacity: 0.72;
}

.item.skipped {
  opacity: 0.55;
}

.item-main {
  flex: 1;
  min-width: 0;
  text-align: left;
  border: 0;
  background: transparent;
  cursor: pointer;
  padding: 4px 6px;
}

.item-main .type {
  display: inline-block;
  font-size: 11px;
  color: var(--brand-text, var(--brand));
  margin-bottom: 2px;
}

.item-main strong {
  display: block;
  font-size: 13px;
  color: var(--text-primary);
}

.item-main .meta {
  display: block;
  margin-top: 4px;
  font-size: 12px;
  color: var(--text-tertiary);
}

.item-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  justify-content: flex-end;
}

.history li {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 0;
  border-bottom: 1px solid var(--border-subtle);
  font-size: 13px;
}

.history strong {
  display: block;
  color: var(--text-primary);
}

.history span {
  color: var(--text-tertiary);
  font-size: 12px;
}

.empty-panel {
  min-height: 180px;
  display: grid;
  place-items: center;
}

@media (max-width: 767px) {
  .page-head,
  .panel-title-row,
  .item {
    flex-direction: column;
  }

  .head-actions,
  .item-actions {
    width: 100%;
  }
}
</style>
