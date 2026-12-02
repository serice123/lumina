<script setup lang="ts">
import MarkdownIt from 'markdown-it'
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import AgentMascot from './AgentMascot.vue'
import { clampFab, clampWidth, cleanPreview, cleanTitle, FAB_EDGE_GAP, formatToolDetail, relativeTime, toolStatus, uid } from './agentUtils'
import {
  createConversation,
  deleteConversation,
  listConversations,
  loadConversationMessages,
  renameConversation,
  streamChat,
  streamConfirmAction,
  type AgentConversation,
  type ConfirmCard,
  type ReviewPlanCard,
} from '@/api/agent'
import { activateReviewPlan } from '@/api/reviewPlans'

type Role = 'user' | 'assistant' | 'system'
interface ChatMessage {
  id: string
  role: Role
  content: string
  thinking?: string
  tools?: { name: string; detail: string }[]
  confirms?: ConfirmCard[]
  planCards?: ReviewPlanCard[]
  pending?: boolean
  error?: boolean
}

const STORAGE_POS = 'fx-agent-fab-pos'
const STORAGE_WIDTH = 'fx-agent-panel-width'

const open = ref(false)
const showSidebar = ref(false)
const conversations = ref<AgentConversation[]>([])
const activeThreadId = ref('')
const messages = ref<ChatMessage[]>([])
const messagesLoading = ref(false)
const input = ref('')
const sending = ref(false)
const error = ref('')
const listRef = ref<HTMLElement | null>(null)
const textareaRef = ref<HTMLTextAreaElement | null>(null)
const fabRef = ref<HTMLButtonElement | null>(null)
const panelRef = ref<HTMLElement | null>(null)
const abortRef = ref<AbortController | null>(null)

// ===== 语音识别 =====
interface SpeechResultEvent {
  results: ArrayLike<ArrayLike<{ transcript: string }>>
}
interface SpeechRecognitionLike {
  lang: string
  continuous: boolean
  interimResults: boolean
  onresult: ((event: SpeechResultEvent) => void) | null
  onerror: (() => void) | null
  onend: (() => void) | null
  start: () => void
  stop: () => void
}
type SpeechRecognitionCtor = new () => SpeechRecognitionLike
const listening = ref(false)
const Recognition = (window as unknown as { webkitSpeechRecognition?: SpeechRecognitionCtor; SpeechRecognition?: SpeechRecognitionCtor }).webkitSpeechRecognition
  || (window as unknown as { SpeechRecognition?: SpeechRecognitionCtor }).SpeechRecognition
const speechSupported = typeof Recognition !== 'undefined'
let recognition: SpeechRecognitionLike | null = null

function startVoice(): void {
  if (!Recognition || listening.value) return
  recognition = new Recognition()
  recognition.lang = 'zh-CN'
  recognition.continuous = false
  recognition.interimResults = false
  recognition.onresult = event => {
    const transcript = event.results[0]?.[0]?.transcript
    if (transcript) input.value = transcript
  }
  recognition.onerror = () => { listening.value = false; error.value = '语音识别失败' }
  recognition.onend = () => { listening.value = false }
  listening.value = true
  recognition.start()
}
function stopVoice(): void {
  recognition?.stop()
  listening.value = false
}
const renamingId = ref('')
const renameDraft = ref('')
const renameInputRef = ref<HTMLInputElement | null>(null)

const panelWidth = ref(440)
const resizing = ref(false)

const fab = ref({ x: 0, y: 0 })
const dragging = ref(false)
const dragMoved = ref(false)
let dragOrigin = { x: 0, y: 0, left: 0, top: 0 }

const QUICK_PROMPTS = [
  '今天复习什么？给我几个方案',
  '我今天计划完成多少了？',
  '从错题本抽一题考我',
]

const md = new MarkdownIt({
  html: false, // 不信任内联 HTML，防 XSS
  linkify: false, // 不自动把 doc_id 之类的文本变成可点链接
  breaks: true, // 聊天里的单个换行也转 <br>
})
/** 流式场景：每次 msg.content 变化都重新渲染，数量小开销可忽略 */
function renderMd(text?: string | null): string {
  return md.render(text || '')
}

const activeConversation = computed(() =>
  conversations.value.find(c => c.thread_id === activeThreadId.value) || null,
)

const displayTitle = computed(() => cleanTitle(activeConversation.value?.title || '新对话'))

/** 桌面侧栏是 fixed 且 z-index 更高，球一旦被拖进它的区域就会被完全盖住、再也点不到。
 *  以侧栏右边缘为左边界，保证球始终露在可点击的主内容区。移动端没有固定侧栏，退回普通边距。 */
function fabMinX(): number {
  const sidebar = document.querySelector<HTMLElement>('.sidebar')
  if (!sidebar) return FAB_EDGE_GAP
  const rect = sidebar.getBoundingClientRect()
  if (rect.width === 0 || rect.height === 0) return FAB_EDGE_GAP
  return rect.right + 8
}

function clampFabToSafeArea(x: number, y: number) {
  return clampFab(x, y, window.innerWidth, window.innerHeight, fabMinX())
}

function loadPrefs() {
  try {
    const raw = localStorage.getItem(STORAGE_POS)
    if (raw) {
      const parsed = JSON.parse(raw) as { x: number; y: number }
      fab.value = clampFabToSafeArea(parsed.x, parsed.y)
    } else {
      fab.value = clampFabToSafeArea(window.innerWidth - 72, window.innerHeight - 88)
    }
  } catch {
    fab.value = clampFabToSafeArea(window.innerWidth - 72, window.innerHeight - 88)
  }
  try {
    const w = Number(localStorage.getItem(STORAGE_WIDTH))
    if (Number.isFinite(w) && w > 0) panelWidth.value = clampWidth(w)
  } catch {
    /* ignore */
  }
}

function saveFabPos() {
  localStorage.setItem(STORAGE_POS, JSON.stringify(fab.value))
}

function saveWidth() {
  localStorage.setItem(STORAGE_WIDTH, String(panelWidth.value))
}

function onFabPointerDown(event: PointerEvent) {
  dragging.value = true
  dragMoved.value = false
  dragOrigin = { x: event.clientX, y: event.clientY, left: fab.value.x, top: fab.value.y }
  ;(event.currentTarget as HTMLElement).setPointerCapture(event.pointerId)
}

function onFabPointerMove(event: PointerEvent) {
  if (!dragging.value) return
  const dx = event.clientX - dragOrigin.x
  const dy = event.clientY - dragOrigin.y
  if (Math.abs(dx) + Math.abs(dy) > 4) dragMoved.value = true
  fab.value = clampFabToSafeArea(dragOrigin.left + dx, dragOrigin.top + dy)
}

function onFabPointerUp() {
  if (!dragging.value) return
  dragging.value = false
  saveFabPos()
  if (!dragMoved.value) open.value = !open.value
}

function onResizeStart(event: PointerEvent) {
  resizing.value = true
  ;(event.currentTarget as HTMLElement).setPointerCapture(event.pointerId)
}

function onResizeMove(event: PointerEvent) {
  if (!resizing.value) return
  const next = window.innerWidth - event.clientX - 12
  panelWidth.value = clampWidth(next)
}

function onResizeEnd() {
  if (!resizing.value) return
  resizing.value = false
  saveWidth()
}

async function loadThreadMessages(threadId: string): Promise<void> {
  if (!threadId) {
    messages.value = []
    return
  }
  messages.value = []
  messagesLoading.value = true
  try {
    const rows = await loadConversationMessages(threadId)
    if (activeThreadId.value !== threadId) return
    messages.value = rows.map(r => reactive<ChatMessage>({
      id: uid(),
      role: r.role === 'user' ? 'user' : 'assistant',
      content: r.content,
    }))
    await scrollToBottom()
  } catch (e) {
    error.value = e instanceof Error ? e.message : '加载历史失败'
  } finally {
    messagesLoading.value = false
  }
}

async function refreshConversations() {
  conversations.value = await listConversations()
  const currentId = activeThreadId.value
  if (currentId && conversations.value.some(c => c.thread_id === currentId)) {
    if (!messages.value.length) await loadThreadMessages(currentId)
    return
  }
  const firstId = conversations.value[0]?.thread_id || ''
  if (firstId) {
    activeThreadId.value = firstId
    await loadThreadMessages(firstId)
  } else {
    activeThreadId.value = ''
    messages.value = []
  }
}

async function ensureConversation() {
  if (activeThreadId.value) return activeThreadId.value
  const created = await createConversation()
  conversations.value = [created, ...conversations.value]
  activeThreadId.value = created.thread_id
  messages.value = []
  return created.thread_id
}

async function onNewChat() {
  const created = await createConversation()
  conversations.value = [created, ...conversations.value]
  activeThreadId.value = created.thread_id
  messages.value = []
  error.value = ''
  showSidebar.value = false
}

async function onSelectThread(threadId: string) {
  if (sending.value || threadId === activeThreadId.value) {
    showSidebar.value = false
    void scrollToBottom()
    return
  }
  activeThreadId.value = threadId
  error.value = ''
  showSidebar.value = false
  await loadThreadMessages(threadId)
}

async function startRename(threadId: string, event?: Event) {
  event?.stopPropagation()
  event?.preventDefault()
  const current = conversations.value.find(c => c.thread_id === threadId)
  if (!current) return
  renamingId.value = threadId
  renameDraft.value = cleanTitle(current.title)
  await nextTick()
  renameInputRef.value?.focus()
  renameInputRef.value?.select()
}

function cancelRename() {
  renamingId.value = ''
  renameDraft.value = ''
}

async function commitRename() {
  const threadId = renamingId.value
  if (!threadId) return
  const title = renameDraft.value.trim()
  if (!title) {
    cancelRename()
    return
  }
  const current = conversations.value.find(c => c.thread_id === threadId)
  if (current && cleanTitle(current.title) === title) {
    cancelRename()
    return
  }
  try {
    const row = await renameConversation(threadId, title)
    conversations.value = conversations.value.map(c => (c.thread_id === row.thread_id ? row : c))
    cancelRename()
  } catch (e) {
    error.value = e instanceof Error ? e.message : '重命名失败'
  }
}

function onRenameKeydown(event: KeyboardEvent) {
  if (event.key === 'Enter') {
    event.preventDefault()
    void commitRename()
  } else if (event.key === 'Escape') {
    event.preventDefault()
    cancelRename()
  }
}

async function onDelete(threadId: string, event?: Event) {
  event?.stopPropagation()
  event?.preventDefault()
  const current = conversations.value.find(c => c.thread_id === threadId)
  if (!current) return
  if (!window.confirm(`删除「${cleanTitle(current.title)}」？只清对话，不影响错题。`)) return
  const wasActive = activeThreadId.value === threadId
  if (renamingId.value === threadId) cancelRename()
  try {
    await deleteConversation(threadId)
    conversations.value = conversations.value.filter(c => c.thread_id !== threadId)
    if (!wasActive) return
    const nextId = conversations.value[0]?.thread_id || ''
    if (!nextId) {
      await onNewChat()
    } else {
      activeThreadId.value = nextId
      await loadThreadMessages(nextId)
    }
  } catch (e) {
    error.value = e instanceof Error ? e.message : '删除失败'
  }
}

async function scrollToBottom() {
  await nextTick()
  if (listRef.value) listRef.value.scrollTop = listRef.value.scrollHeight
}

function bindStreamHandlers(assistant: ChatMessage) {
  let paintScheduled = false
  const paint = () => {
    if (paintScheduled) return
    paintScheduled = true
    requestAnimationFrame(() => {
      paintScheduled = false
      void scrollToBottom()
    })
  }
  return (evt: import('@/api/agent').AgentSseEvent) => {
    if (evt.event === 'content') {
      // 重新赋值字符串，确保触发视图更新（流式逐字）
      assistant.content = `${assistant.content}${evt.data.text || ''}`
    } else if (evt.event === 'thinking') {
      assistant.thinking = `${assistant.thinking || ''}${evt.data.text || ''}`
    } else if (evt.event === 'tool_start') {
      if (!assistant.tools) assistant.tools = []
      assistant.tools.push({
        name: evt.data.tool,
        detail: `开始：${JSON.stringify(evt.data.input ?? {})}`,
      })
    } else if (evt.event === 'tool_result') {
      if (!assistant.tools) assistant.tools = []
      assistant.tools.push({
        name: evt.data.tool,
        detail: String(evt.data.output || '').slice(0, 400),
      })
    } else if (evt.event === 'confirm_required') {
      if (!assistant.confirms) assistant.confirms = []
      if (!assistant.confirms.some(c => c.action_id === evt.data.action_id)) {
        assistant.confirms.push({ ...evt.data, status: 'pending' })
      }
    } else if (evt.event === 'review_plans') {
      assistant.planCards = [...(evt.data.plans || [])]
    } else if (evt.event === 'error') {
      assistant.error = true
      assistant.content = assistant.content || evt.data.message || '出错了'
    } else if (evt.event === 'done') {
      assistant.pending = false
    }
    paint()
  }
}

async function sendText(textRaw: string) {
  const text = textRaw.trim()
  if (!text || sending.value) return
  error.value = ''
  sending.value = true
  input.value = ''
  void nextTick(autoGrow)
  try {
    const threadId = await ensureConversation()
    messages.value.push(reactive({ id: uid(), role: 'user', content: text }))
    // 必须用 reactive，否则流式改字段不会驱动模板更新
    const assistant = reactive<ChatMessage>({
      id: uid(),
      role: 'assistant',
      content: '',
      thinking: '',
      tools: [],
      confirms: [],
      planCards: [],
      pending: true,
    })
    messages.value.push(assistant)
    await scrollToBottom()

    abortRef.value?.abort()
    abortRef.value = new AbortController()
    await streamChat(threadId, text, bindStreamHandlers(assistant), abortRef.value.signal)
    assistant.pending = false
    if (
      !assistant.content
      && !(assistant.confirms && assistant.confirms.length)
      && !(assistant.planCards && assistant.planCards.length)
      && !assistant.error
    ) {
      assistant.content = '（本轮无文本回复）'
    }
    await refreshConversations()
  } catch (e) {
    error.value = e instanceof Error ? e.message : '发送失败'
    const last = messages.value[messages.value.length - 1]
    if (last?.role === 'assistant') {
      last.pending = false
      last.error = true
      if (!last.content) last.content = error.value
    }
  } finally {
    sending.value = false
  }
}

async function send() {
  await sendText(input.value)
}

async function resolveConfirm(msg: ChatMessage, card: ConfirmCard, confirmed: boolean) {
  if (card.status !== 'pending' || sending.value) return
  error.value = ''
  sending.value = true
  card.status = confirmed ? 'confirmed' : 'cancelled'
  const follow = reactive<ChatMessage>({
    id: uid(),
    role: 'assistant',
    content: '',
    pending: true,
  })
  messages.value.push(follow)
  await scrollToBottom()
  try {
    abortRef.value?.abort()
    abortRef.value = new AbortController()
    await streamConfirmAction(card.action_id, confirmed, bindStreamHandlers(follow), abortRef.value.signal)
    follow.pending = false
    if (!follow.content) {
      follow.content = confirmed ? '操作已确认' : '操作已取消'
    }
  } catch (e) {
    card.status = 'failed'
    follow.pending = false
    follow.error = true
    follow.content = e instanceof Error ? e.message : '确认失败'
    error.value = follow.content
  } finally {
    sending.value = false
  }
}

function actionLabel(type: string) {
  if (type === 'mark_mastered') return '标记掌握'
  if (type === 'delete_wrong_question') return '删除错题'
  if (type === 'activate_review_plan') return '激活复习计划'
  if (type === 'cancel_review_plan') return '取消复习计划'
  if (type === 'remove_plan_item') return '移除计划条目'
  return type
}

async function onPickPlan(msg: ChatMessage, plan: ReviewPlanCard) {
  if (sending.value) return
  try {
    await activateReviewPlan(plan.id)
    messages.value.push(
      reactive({
        id: uid(),
        role: 'assistant',
        content: `已激活「${plan.title}」，共 ${plan.item_count || 0} 项，约 ${plan.total_minutes || 0} 分钟。可在「复习计划」页继续执行。`,
      }),
    )
    if (msg.planCards) {
      msg.planCards = msg.planCards.map(p =>
        p.id === plan.id ? { ...p, status: 'active' } : { ...p, status: 'abandoned' },
      )
    }
    await scrollToBottom()
  } catch (e) {
    error.value = e instanceof Error ? e.message : '激活失败'
  }
}

/** 输入框随内容长高，上限 160px 后内部滚动，避免长问题撑爆面板。 */
function autoGrow() {
  const el = textareaRef.value
  if (!el) return
  el.style.height = 'auto'
  el.style.height = `${Math.min(el.scrollHeight, 160)}px`
}

function onKeydown(event: KeyboardEvent) {
  if (event.key === 'Enter' && !event.shiftKey) {
    event.preventDefault()
    void send()
  }
}

function onWindowResize() {
  fab.value = clampFabToSafeArea(fab.value.x, fab.value.y)
  panelWidth.value = clampWidth(panelWidth.value)
}

/** 全局快捷键：Ctrl/Cmd+K 切换面板；Esc 依次退出重命名 / 会话列表 / 面板。
    打开时把焦点交给输入框，关闭时交还悬浮按钮，保证键盘用户不丢焦点。 */
function onGlobalKeydown(event: KeyboardEvent) {
  const toggle = (event.ctrlKey || event.metaKey)
    && (event.code === 'KeyK' || event.key.toLowerCase() === 'k')
  if (toggle) {
    event.preventDefault()
    open.value = !open.value
    void nextTick(() => {
      if (open.value) textareaRef.value?.focus()
      else fabRef.value?.focus()
    })
    return
  }
  if (event.key !== 'Escape' || !open.value) return
  if (renamingId.value) {
    cancelRename()
    return
  }
  if (showSidebar.value) {
    showSidebar.value = false
    return
  }
  event.preventDefault()
  open.value = false
  void nextTick(() => fabRef.value?.focus())
}

// 点击面板与悬浮按钮以外的区域时收起面板
function onDocumentPointerDown(event: PointerEvent) {
  if (!open.value || !panelRef.value) return
  const target = event.target
  if (!(target instanceof Node)) return
  if (panelRef.value.contains(target) || fabRef.value?.contains(target)) return
  open.value = false
}

watch(open, async value => {
  if (!value) return
  showSidebar.value = false
  void refreshConversations().catch(err => {
    error.value = err instanceof Error ? err.message : '加载会话失败'
  })
  // 面板由 v-if 重建，重新打开时 DOM 的 scrollTop 归零；
  // 这里等消息渲染后滚回底部，保证直接进入最新一条对话。
  await scrollToBottom()
})

let sidebarObserver: ResizeObserver | null = null

onMounted(() => {
  loadPrefs()
  // 侧栏折叠/展开会改变宽度，同步把球推出遮挡区，避免被变宽的侧栏盖住
  const sidebar = document.querySelector<HTMLElement>('.sidebar')
  if (sidebar && typeof ResizeObserver !== 'undefined') {
    sidebarObserver = new ResizeObserver(() => {
      if (open.value) return
      const next = clampFabToSafeArea(fab.value.x, fab.value.y)
      if (next.x !== fab.value.x || next.y !== fab.value.y) {
        fab.value = next
        saveFabPos()
      }
    })
    sidebarObserver.observe(sidebar)
  }
  window.addEventListener('resize', onWindowResize)
  window.addEventListener('keydown', onGlobalKeydown)
  document.addEventListener('pointerdown', onDocumentPointerDown, true)
})

onBeforeUnmount(() => {
  sidebarObserver?.disconnect()
  window.removeEventListener('resize', onWindowResize)
  window.removeEventListener('keydown', onGlobalKeydown)
  document.removeEventListener('pointerdown', onDocumentPointerDown, true)
  abortRef.value?.abort()
  if (listening.value) stopVoice()
})
</script>

<template>
  <div class="agent-root">
    <button
      v-show="!open"
      ref="fabRef"
      class="fab"
      type="button"
      :style="{ left: `${fab.x}px`, top: `${fab.y}px` }"
      :aria-expanded="open"
      aria-label="打开学习助手"
      title="问 AI · Ctrl/Cmd+K"
      @pointerdown="onFabPointerDown"
      @pointermove="onFabPointerMove"
      @pointerup="onFabPointerUp"
      @pointercancel="onFabPointerUp"
    >
      <AgentMascot :size="30" />
    </button>

    <Transition name="agent-panel">
    <section
      v-if="open"
      ref="panelRef"
      class="panel"
      role="dialog"
      aria-label="学习助手对话"
      :style="{ width: `${panelWidth}px` }"
    >
      <div
        class="resize-handle"
        title="拖动调整宽度"
        @pointerdown="onResizeStart"
        @pointermove="onResizeMove"
        @pointerup="onResizeEnd"
        @pointercancel="onResizeEnd"
      />

      <header class="panel-head">
        <button
          type="button"
          class="head-avatar-btn"
          :aria-expanded="showSidebar"
          :aria-label="showSidebar ? '关闭会话列表' : '查看会话列表'"
          title="会话列表"
          @click="showSidebar = !showSidebar"
        >
          <AgentMascot :size="30" class="head-avatar" />
        </button>
        <div class="head-copy">
          <strong><span class="online-dot" aria-hidden="true" />学习助手</strong>
          <span>{{ displayTitle }}</span>
        </div>
      </header>

      <div class="panel-body">
        <aside v-if="showSidebar" class="side" aria-label="会话列表">
          <div class="side-head">
            <span>对话记录</span>
            <span class="side-count">{{ conversations.length }}</span>
          </div>
          <button type="button" class="primary-btn side-new" @click="onNewChat">
            <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true">
              <path d="M12 5v14M5 12h14" />
            </svg>
            新建会话
          </button>
          <ul v-if="conversations.length" class="thread-list">
            <li
              v-for="item in conversations"
              :key="item.thread_id"
              :class="{
                active: item.thread_id === activeThreadId,
                editing: renamingId === item.thread_id,
              }"
            >
              <div class="thread-row">
                <span v-if="item.thread_id === activeThreadId" class="thread-current" aria-hidden="true" />
                <div v-if="renamingId === item.thread_id" class="thread-edit">
                  <input
                    ref="renameInputRef"
                    v-model="renameDraft"
                    class="thread-rename-input"
                    maxlength="40"
                    aria-label="会话名称"
                    @keydown="onRenameKeydown"
                    @blur="commitRename"
                  />
                </div>
                <button
                  v-else
                  type="button"
                  class="thread-btn"
                  @click="onSelectThread(item.thread_id)"
                >
                  <strong><em v-if="item.thread_id === activeThreadId" class="thread-badge">当前</em>{{ cleanTitle(item.title) }}</strong>
                  <span class="thread-meta">
                    <span v-if="relativeTime(item.updated_at)" class="thread-time">{{ relativeTime(item.updated_at) }}</span>
                    <span class="thread-preview">{{ cleanPreview(item.last_message_preview) }}</span>
                  </span>
                </button>
                <div v-if="renamingId !== item.thread_id" class="thread-actions">
                  <button
                    type="button"
                    class="thread-act"
                    title="重命名"
                    :aria-label="`重命名 ${cleanTitle(item.title)}`"
                    @click="startRename(item.thread_id, $event)"
                  >
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true">
                      <path d="M4 20h4l10.5-10.5a2.1 2.1 0 0 0-3-3L5 17v3z" />
                      <path d="M13.5 6.5l3 3" />
                    </svg>
                  </button>
                  <button
                    type="button"
                    class="thread-act danger-act"
                    title="删除"
                    :aria-label="`删除 ${cleanTitle(item.title)}`"
                    @click="onDelete(item.thread_id, $event)"
                  >
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true">
                      <path d="M6 7h12" />
                      <path d="M9.5 7V5.5A1.5 1.5 0 0 1 11 4h2a1.5 1.5 0 0 1 1.5 1.5V7" />
                      <path d="M8.5 7l.6 11.2A1.4 1.4 0 0 0 10.5 19.5h3a1.4 1.4 0 0 0 1.4-1.3L15.5 7" />
                    </svg>
                  </button>
                </div>
              </div>
            </li>
          </ul>
          <div v-else class="thread-empty">
            <AgentMascot :size="28" class="thread-empty-mark" />
            <strong>还没有对话</strong>
            <span>点「新建会话」开始提问</span>
          </div>
        </aside>
        <button
          v-if="showSidebar"
          type="button"
          class="side-mask"
          aria-label="关闭会话列表"
          @click="showSidebar = false"
        />

        <div class="chat">
          <div
            ref="listRef"
            class="messages"
            :class="{ 'messages--empty': !messages.length }"
            aria-live="polite"
          >
            <div v-if="!messages.length" class="empty">
              <AgentMascot :size="68" class="empty-mascot" />
              <p class="empty-title">嗨，我是你的学习搭子</p>
              <p class="empty-sub">主内容在左侧继续学习，这里随时问我。</p>
              <div class="chips">
                <button
                  v-for="prompt in QUICK_PROMPTS"
                  :key="prompt"
                  type="button"
                  class="chip"
                  :disabled="sending"
                  @click="sendText(prompt)"
                >
                  {{ prompt }}
                </button>
              </div>
            </div>

            <article
              v-for="msg in messages"
              :key="msg.id"
              class="msg"
              :class="[`msg--${msg.role}`, { 'msg--error': msg.error }]"
            >
              <div class="msg-body">
                <details v-if="msg.thinking" class="fold">
                  <summary>思考过程</summary>
                  <pre>{{ msg.thinking }}</pre>
                </details>

                <div v-if="msg.pending && msg.tools?.length && !msg.content" class="status-line">
                  {{ toolStatus(msg) }}…
                </div>

                <details v-if="msg.tools?.length" class="fold">
                  <summary>工具过程（{{ msg.tools.length }}）</summary>
                  <div v-for="(tool, idx) in msg.tools" :key="idx" class="tool-line">
                    <strong>{{ tool.name }}</strong>
                    <pre>{{ formatToolDetail(tool.detail) }}</pre>
                  </div>
                </details>

                <div
                  v-if="msg.content || (!msg.pending && !msg.confirms?.length && !msg.planCards?.length)"
                  class="msg-text msg-markdown"
                  v-html="renderMd(msg.content)"
                />

                <div v-if="msg.planCards?.length" class="plan-cards">
                  <article
                    v-for="plan in msg.planCards"
                    :key="plan.id"
                    class="plan-card"
                    :class="{ active: plan.status === 'active', abandoned: plan.status === 'abandoned' }"
                  >
                    <strong>{{ plan.title }}</strong>
                    <span>{{ plan.focus_label || '复习方案' }}</span>
                    <span>约 {{ plan.total_minutes || 0 }} 分钟 · {{ plan.item_count || 0 }} 项</span>
                    <div v-if="plan.categories?.length" class="plan-tags">
                      <em v-for="c in plan.categories.slice(0, 4)" :key="c">{{ c }}</em>
                    </div>
                    <button
                      type="button"
                      class="primary-btn"
                      :disabled="sending || plan.status === 'active' || plan.status === 'abandoned'"
                      @click="onPickPlan(msg, plan)"
                    >
                      {{ plan.status === 'active' ? '已激活' : plan.status === 'abandoned' ? '未选用' : '选择此方案' }}
                    </button>
                  </article>
                </div>

                <div v-for="card in msg.confirms || []" :key="card.action_id" class="confirm-card">
                  <div class="confirm-title">需要确认 · {{ actionLabel(card.action_type) }}</div>
                  <p class="confirm-summary">{{ card.summary }}</p>
                  <p v-if="card.impact" class="confirm-impact">{{ card.impact }}</p>
                  <div class="confirm-actions">
                    <button
                      type="button"
                      class="primary-btn"
                      :disabled="card.status !== 'pending' || sending"
                      @click="resolveConfirm(msg, card, true)"
                    >
                      确认
                    </button>
                    <button
                      type="button"
                      class="ghost"
                      :disabled="card.status !== 'pending' || sending"
                      @click="resolveConfirm(msg, card, false)"
                    >
                      取消
                    </button>
                    <span v-if="card.status !== 'pending'" class="confirm-status">
                      {{ card.status === 'confirmed' ? '已确认' : card.status === 'cancelled' ? '已取消' : '失败' }}
                    </span>
                  </div>
                </div>

                <div v-if="msg.pending && !msg.tools?.length" class="pending" role="status">
                  <span class="typing" aria-hidden="true"><i /><i /><i /></span>
                  <span>思考中…</span>
                </div>
              </div>
            </article>
          </div>

          <p v-if="error" class="error">{{ error }}</p>

          <form class="composer" @submit.prevent="send">
            <textarea
              ref="textareaRef"
              v-model="input"
              rows="2"
              placeholder="问点什么…"
              :disabled="sending"
              @input="autoGrow"
              @keydown="onKeydown"
            />
            <div class="composer-actions">
              <span class="composer-hint">Enter 发送 · Shift+Enter 换行 · Ctrl/Cmd+K 唤起</span>
              <button
                v-if="speechSupported && !listening"
                type="button"
                class="voice-btn"
                :disabled="sending"
                title="语音输入"
                aria-label="语音输入"
                @click="startVoice"
              >
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true">
                  <rect x="9" y="3" width="6" height="12" rx="3" />
                  <path d="M5 11a7 7 0 0 0 14 0" />
                  <path d="M12 18v3" />
                </svg>
              </button>
              <button
                v-else-if="speechSupported && listening"
                type="button"
                class="voice-btn voice-btn--on"
                title="停止录音"
                aria-label="停止录音"
                @click="stopVoice"
              >
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true">
                  <rect x="9" y="3" width="6" height="12" rx="3" />
                  <path d="M5 11a7 7 0 0 0 14 0" />
                  <path d="M12 18v3" />
                </svg>
                <span class="voice-pulse" aria-hidden="true" />
              </button>
              <button type="submit" class="primary-btn send-btn" :disabled="sending || !input.trim()">发送</button>
            </div>
          </form>
        </div>
      </div>
    </section>
    </Transition>
  </div>
</template>

<style scoped>
.agent-root {
  position: fixed;
  inset: 0;
  pointer-events: none;
  /* 高于固定侧栏（100），即使有历史残留位置也能看见并拖回，不会被藏死 */
  z-index: 110;
}

.fab {
  pointer-events: auto;
  position: fixed;
  width: 52px;
  height: 52px;
  border-radius: 999px;
  border: 1px solid var(--brand-border);
  background: var(--brand);
  color: var(--brand-on);
  box-shadow: var(--brand-shadow);
  display: grid;
  place-items: center;
  cursor: grab;
  touch-action: none;
  transition: transform var(--dur-fast) var(--ease), box-shadow var(--dur-fast) var(--ease);
}

.fab:hover {
  transform: scale(1.06);
  box-shadow: var(--brand-shadow-hover);
}

.fab:active {
  cursor: grabbing;
  transform: scale(0.98);
}

.fab svg {
  width: 22px;
  height: 22px;
}

.panel {
  pointer-events: auto;
  position: fixed;
  top: 12px;
  right: 12px;
  bottom: 12px;
  width: 440px;
  max-width: calc(100vw - 24px);
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 16px;
  box-shadow: 0 18px 48px rgba(27, 36, 48, 0.16);
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.agent-panel-enter-active,
.agent-panel-leave-active {
  transition: opacity var(--dur-base) var(--ease), transform var(--dur-base) var(--ease);
}

.agent-panel-enter-from,
.agent-panel-leave-to {
  opacity: 0;
  transform: translateX(14px);
}

.resize-handle {
  position: absolute;
  left: 0;
  top: 0;
  bottom: 0;
  width: 6px;
  cursor: ew-resize;
  z-index: 3;
}

.resize-handle::after {
  content: '';
  position: absolute;
  left: 2px;
  top: 50%;
  width: 2px;
  height: 48px;
  transform: translateY(-50%);
  border-radius: 2px;
  background: var(--border-strong);
  opacity: 0.55;
}

.panel-head {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 14px 16px 12px;
  border-bottom: 1px solid var(--border-subtle);
  background: var(--surface);
}

.head-avatar-btn {
  flex: none;
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  margin: -2px 0 -2px -4px;
  padding: 0;
  border: 1px solid transparent;
  border-radius: 10px;
  background: transparent;
  color: var(--brand);
  cursor: pointer;
  transition: background 0.18s ease, border-color 0.18s ease, transform 0.18s ease;
}

.head-avatar-btn:hover {
  background: var(--brand-subtle, rgba(99, 102, 241, 0.1));
  border-color: var(--border-subtle);
  transform: translateY(-1px);
}

.head-avatar-btn:active {
  transform: scale(0.94);
}

.head-avatar-btn:focus-visible {
  outline: 2px solid var(--brand);
  outline-offset: 2px;
}

.head-avatar {
  color: inherit;
}

.online-dot {
  display: inline-block;
  width: 6px;
  height: 6px;
  margin-right: 6px;
  border-radius: 50%;
  background: var(--success);
  vertical-align: 2px;
}

.head-copy strong {
  display: block;
  font-size: 15px;
  font-weight: 650;
  color: var(--text-primary);
}

.head-copy span {
  display: block;
  margin-top: 2px;
  font-size: 12px;
  color: var(--text-tertiary);
}

.panel-body {
  position: relative;
  flex: 1;
  min-height: 0;
  display: flex;
}

.side {
  position: absolute;
  inset: 0 auto 0 0;
  width: min(260px, 78%);
  z-index: 4;
  border-right: 1px solid var(--border-subtle);
  background: var(--surface);
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 10px;
  box-shadow: 8px 0 24px rgba(27, 36, 48, 0.08);
}

.side-mask {
  position: absolute;
  inset: 0;
  z-index: 3;
  border: 0;
  background: rgba(27, 36, 48, 0.18);
  cursor: pointer;
}

.side-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 2px 4px 0;
  color: var(--text-tertiary);
  font-size: var(--fs-caption);
  font-weight: var(--fw-caption);
}

.side-count {
  min-width: 20px;
  padding: 1px 7px;
  border-radius: var(--radius-pill);
  background: var(--surface-sunken);
  color: var(--text-secondary);
  text-align: center;
  font-variant-numeric: tabular-nums;
}

.side-new {
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
}

.thread-list {
  list-style: none;
  margin: 0;
  padding: 0;
  overflow: auto;
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.thread-row {
  position: relative;
  display: flex;
  align-items: center;
  gap: 4px;
  border: 1px solid transparent;
  border-radius: 10px;
  padding: 2px 2px 2px 2px;
  min-height: 44px;
}

.thread-list li.active .thread-row,
.thread-row:hover,
.thread-list li.editing .thread-row {
  background: var(--brand-soft);
  border-color: var(--brand-border);
}

.thread-btn,
.thread-edit {
  min-width: 0;
  flex: 1;
}

.thread-btn {
  text-align: left;
  border: 0;
  background: transparent;
  border-radius: 8px;
  padding: 7px 36px 7px 10px;
  cursor: pointer;
}

.thread-btn strong {
  display: block;
  font-size: 13px;
  color: var(--text-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.thread-badge {
  display: inline-block;
  margin-right: 5px;
  padding: 0 5px;
  border-radius: 4px;
  background: var(--brand);
  color: var(--brand-on);
  font-size: 11px;
  font-style: normal;
  font-weight: 600;
  line-height: 16px;
  vertical-align: 1px;
}

.thread-current {
  position: absolute;
  left: 0;
  top: 9px;
  bottom: 9px;
  width: 2px;
  border-radius: 2px;
  background: var(--brand);
}

.thread-meta {
  display: flex;
  gap: 6px;
  margin-top: 3px;
  font-size: 12px;
  color: var(--text-tertiary);
}

.thread-time {
  flex: none;
  font-size: 11px;
}

.thread-preview {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.thread-edit {
  padding: 4px 6px;
}

.thread-rename-input {
  width: 100%;
  border: 1px solid var(--brand-border);
  border-radius: 8px;
  padding: 7px 10px;
  font: inherit;
  font-size: 13px;
  color: var(--text-primary);
  background: var(--surface);
  outline: none;
}

.thread-actions {
  position: absolute;
  right: 4px;
  top: 50%;
  transform: translateY(-50%);
  display: flex;
  gap: 2px;
  opacity: 0;
  pointer-events: none;
  transition: opacity 0.12s ease;
}

.thread-row:hover .thread-actions,
.thread-list li.active .thread-actions,
.thread-actions:focus-within {
  opacity: 1;
  pointer-events: auto;
}

.thread-empty {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 6px;
  color: var(--text-tertiary);
  font-size: var(--fs-caption);
  text-align: center;
}

.thread-empty-mark {
  margin-bottom: 4px;
  color: var(--brand-border);
}

.thread-empty strong {
  color: var(--text-secondary);
  font-size: var(--fs-body-sm);
  font-weight: var(--fw-h3);
}

.thread-act {
  width: 26px;
  height: 26px;
  border: 0;
  border-radius: 7px;
  background: var(--surface);
  color: var(--text-tertiary);
  display: grid;
  place-items: center;
  cursor: pointer;
  box-shadow: 0 0 0 1px var(--border-subtle);
}

.thread-act:hover {
  color: var(--text-primary);
  background: var(--surface-raised, var(--surface));
}

.thread-act.danger-act:hover {
  background: var(--danger-soft);
  color: var(--danger);
  box-shadow: 0 0 0 1px var(--danger-border);
}

.thread-act svg {
  width: 13px;
  height: 13px;
}

.chat {
  min-width: 0;
  min-height: 0;
  flex: 1;
  display: flex;
  flex-direction: column;
  background: var(--canvas);
}

.messages {
  position: relative;
  flex: 1;
  overflow: auto;
  padding: 12px 16px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

/* 空状态专属装饰：柔光 + 淡点阵，对话开始后自动撤掉，不干扰阅读 */
.messages--empty {
  background:
    radial-gradient(110% 70% at 50% 0%, var(--brand-soft) 0%, transparent 72%),
    var(--canvas);
}

.messages--empty::before {
  content: '';
  position: absolute;
  inset: 0;
  background-image: radial-gradient(circle, var(--brand-border) 1px, transparent 1px);
  background-size: 18px 18px;
  opacity: 0.35;
  pointer-events: none;
  -webkit-mask-image: linear-gradient(180deg, var(--mask-solid) 0%, transparent 78%);
  mask-image: linear-gradient(180deg, var(--mask-solid) 0%, transparent 78%);
}

.empty {
  position: relative;
  z-index: 1;
  margin: auto;
  text-align: center;
  max-width: 300px;
  padding: 4px 8px;
  color: var(--text-secondary);
  font-size: 13px;
  line-height: 1.5;
}

.empty-mascot {
  margin: 0 auto 6px;
  color: var(--brand);
}

.empty-title {
  color: var(--text-primary);
  font-size: 14px;
  font-weight: 600;
}

.empty-sub {
  margin-top: 2px;
}

.chips {
  margin-top: 12px;
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  justify-content: center;
}

.chip {
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--text-secondary);
  border-radius: 999px;
  padding: 6px 12px;
  font-size: 12px;
  cursor: pointer;
  box-shadow: var(--shadow-1);
}

.chip:hover:not(:disabled) {
  border-color: var(--brand-border);
  color: var(--brand-text);
  background: var(--brand-soft);
}

.msg {
  display: flex;
  width: 100%;
}

.msg--user {
  justify-content: flex-end;
}

.msg--assistant,
.msg--system {
  justify-content: flex-start;
}

.msg-body {
  max-width: min(92%, 420px);
  background: var(--surface);
  border: 1px solid var(--border-subtle);
  border-radius: 14px;
  padding: 10px 12px;
  box-shadow: 0 1px 0 rgba(27, 36, 48, 0.03);
}

.msg--user .msg-body {
  background: var(--brand-soft);
  border-color: var(--brand-border);
  border-bottom-right-radius: 4px;
}

.msg--assistant .msg-body {
  border-bottom-left-radius: 4px;
}

.msg--error .msg-body {
  border-color: var(--danger-border);
  background: var(--danger-soft);
}

.msg-text {
  white-space: pre-wrap;
  font-size: 14px;
  line-height: 1.65;
  color: var(--text-primary);
}

.msg-markdown {
  /* markdown-it 已处理换行，关闭浏览器默认 pre-wrap 以免出现双重空白 */
  white-space: normal;
  word-break: break-word;
}

.msg-markdown :deep(p) {
  margin: 0 0 8px;
}
.msg-markdown :deep(p:last-child) {
  margin-bottom: 0;
}
.msg-markdown :deep(strong) {
  font-weight: 650;
  color: var(--text-primary);
}
.msg-markdown :deep(em) {
  font-style: italic;
  color: var(--text-secondary);
}
.msg-markdown :deep(h1),
.msg-markdown :deep(h2),
.msg-markdown :deep(h3),
.msg-markdown :deep(h4) {
  margin: 10px 0 6px;
  font-weight: 650;
  line-height: 1.35;
  color: var(--text-primary);
}
.msg-markdown :deep(h1) { font-size: 15px; }
.msg-markdown :deep(h2) { font-size: 14px; }
.msg-markdown :deep(h3) { font-size: 13px; }
.msg-markdown :deep(h4) { font-size: 12px; }
.msg-markdown :deep(ul),
.msg-markdown :deep(ol) {
  margin: 4px 0 8px;
  padding-left: 20px;
}
.msg-markdown :deep(li) {
  margin-bottom: 2px;
}
.msg-markdown :deep(ul) { list-style: disc; }
.msg-markdown :deep(ol) { list-style: decimal; }
.msg-markdown :deep(blockquote) {
  margin: 6px 0;
  padding: 4px 10px;
  border-left: 3px solid var(--border-strong);
  color: var(--text-secondary);
  background: var(--surface-sunken, rgba(0,0,0,0.03));
  border-radius: 0 6px 6px 0;
}
.msg-markdown :deep(code) {
  padding: 1px 5px;
  border-radius: 4px;
  background: var(--surface-sunken, rgba(0,0,0,0.06));
  font-family: var(--font-mono, Consolas, monospace);
  font-size: 12.5px;
  color: var(--text-primary);
}
.msg-markdown :deep(pre) {
  margin: 6px 0;
  padding: 8px 10px;
  border-radius: 8px;
  background: var(--surface-sunken, rgba(0,0,0,0.06));
  overflow-x: auto;
  font-size: 12.5px;
  line-height: 1.5;
}
.msg-markdown :deep(pre code) {
  padding: 0;
  background: transparent;
}
.msg-markdown :deep(a) {
  color: var(--brand-text, var(--brand));
  text-decoration: underline;
  text-underline-offset: 2px;
}
.msg-markdown :deep(hr) {
  margin: 10px 0;
  border: 0;
  border-top: 1px solid var(--border-subtle);
}

.status-line,
.pending {
  margin-top: 2px;
  font-size: 12px;
  color: var(--text-tertiary);
}

.pending {
  display: flex;
  align-items: center;
  gap: 6px;
}

.typing {
  display: inline-flex;
  align-items: center;
  gap: 3px;
}

.typing i {
  width: 4px;
  height: 4px;
  border-radius: 50%;
  background: var(--brand);
  animation: typing-bounce 1.1s ease-in-out infinite;
}

.typing i:nth-child(2) { animation-delay: 0.15s; }
.typing i:nth-child(3) { animation-delay: 0.3s; }

@keyframes typing-bounce {
  0%, 60%, 100% { transform: translateY(0); opacity: 0.45; }
  30% { transform: translateY(-3px); opacity: 1; }
}

.plan-cards {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-top: 10px;
}

.plan-card {
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 10px 12px;
  background: var(--surface);
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.plan-card.active {
  border-color: var(--brand-border);
  background: var(--brand-soft);
}

.plan-card.abandoned {
  opacity: 0.55;
}

.plan-card strong {
  font-size: 13px;
  color: var(--text-primary);
}

.plan-card > span {
  font-size: 12px;
  color: var(--text-tertiary);
}

.plan-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  margin: 2px 0 4px;
}

.plan-tags em {
  font-style: normal;
  font-size: 11px;
  padding: 2px 6px;
  border-radius: 999px;
  background: var(--brand-soft);
  color: var(--text-secondary);
}

.plan-card .primary-btn {
  margin-top: 4px;
  align-self: flex-start;
  min-height: 32px;
  padding: 6px 10px;
  font-size: 12px;
}

.confirm-card {
  margin-top: 10px;
  padding: 10px 12px;
  border-radius: 10px;
  border: 1px solid var(--warning-border);
  background: var(--warning-soft);
}

.confirm-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--warning-strong, var(--warning));
}

.confirm-summary,
.confirm-impact {
  margin: 6px 0 0;
  font-size: 13px;
  line-height: 1.5;
  color: var(--text-secondary);
}

.confirm-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 10px;
}

.confirm-status {
  font-size: 12px;
  color: var(--text-tertiary);
}

.fold {
  margin-bottom: 8px;
  font-size: 12px;
  color: var(--text-secondary);
}

.fold pre,
.tool-line pre {
  white-space: pre-wrap;
  margin: 6px 0 0;
  font-family: var(--font-mono, ui-monospace, monospace);
  font-size: 11px;
  color: var(--text-tertiary);
}

.composer {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 12px;
  border-top: 1px solid var(--border-subtle);
  background: var(--surface);
}

.composer textarea {
  resize: none;
  border: 1px solid var(--border-control);
  border-radius: 10px;
  padding: 10px 12px;
  font: inherit;
  background: var(--surface);
  color: var(--text-primary);
  min-height: 56px;
  max-height: 160px;
  overflow-y: auto;
  line-height: 1.6;
}

.primary-btn,
.ghost,
.danger {
  border-radius: 10px;
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--text-secondary);
  padding: 8px 12px;
  cursor: pointer;
  font-size: 13px;
}

.primary-btn {
  background: var(--brand);
  border-color: var(--brand);
  color: var(--brand-on);
}

.send-btn {
  align-self: end;
  min-height: 40px;
}

.composer-hint {
  margin-right: auto;
  font-size: var(--fs-caption);
  color: var(--text-tertiary);
}

/* composer 按钮栏 */
.composer-actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 6px;
}

.voice-btn {
  position: relative;
  width: 34px;
  height: 34px;
  border-radius: 50%;
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--text-secondary);
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  transition: all 0.15s ease;
}
.voice-btn svg {
  width: 18px;
  height: 18px;
}
.voice-btn:hover:not(:disabled) {
  color: var(--brand);
  border-color: var(--brand);
}
.voice-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
.voice-btn--on {
  background: var(--danger);
  border-color: var(--danger);
  color: var(--brand-on);
  box-shadow: 0 0 0 0 var(--danger-ring);
}
.voice-btn--on .voice-pulse {
  position: absolute;
  inset: -6px;
  border-radius: 50%;
  border: 2px solid var(--danger);
  animation: voice-pulse 1.2s ease-out infinite;
  pointer-events: none;
}
@keyframes voice-pulse {
  0%   { transform: scale(0.85); opacity: 0.7; }
  80%, 100% { transform: scale(1.3); opacity: 0; }
}

.primary-btn:disabled,
.ghost:disabled,
.danger:disabled,
.chip:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.danger {
  color: var(--danger);
  border-color: var(--danger-border);
}

.error {
  margin: 0 16px 8px;
  color: var(--danger);
  font-size: 12px;
}

@media (max-width: 767px) {
  .panel {
    top: 8px;
    right: 8px;
    left: 8px;
    bottom: 8px;
    width: auto !important;
    border-radius: 14px;
  }

  .resize-handle {
    display: none;
  }

  .fab {
    width: 48px;
    height: 48px;
  }

  .msg-body {
    max-width: 94%;
  }
}
</style>
