/** 学习助手面板的纯工具函数，与组件状态无关，便于单独测试与复用。 */

export const FAB_SIZE = 52
export const FAB_EDGE_GAP = 12
export const PANEL_MIN_WIDTH = 360
export const PANEL_MAX_WIDTH = 640

/** 把悬浮球限制在可视安全区内。
 *  minX 用于避开左侧固定侧栏：侧栏 z-index 高于悬浮球，若允许球进入其覆盖区，
 *  球会被完全盖住且再也点不到（藏死）。小视口下会自动退化为普通边缘间距。 */
export function clampFab(
  x: number,
  y: number,
  viewportW = window.innerWidth,
  viewportH = window.innerHeight,
  minX = FAB_EDGE_GAP,
) {
  const rightEdge = Math.max(FAB_EDGE_GAP, viewportW - FAB_SIZE - FAB_EDGE_GAP)
  const safeMinX = Math.min(minX, rightEdge)
  const maxY = Math.max(FAB_EDGE_GAP, viewportH - FAB_SIZE - FAB_EDGE_GAP)
  return {
    x: Math.min(rightEdge, Math.max(safeMinX, x)),
    y: Math.min(maxY, Math.max(FAB_EDGE_GAP, y)),
  }
}

export function clampWidth(width: number, viewportW = window.innerWidth) {
  const max = Math.min(PANEL_MAX_WIDTH, viewportW - 24)
  const min = Math.min(PANEL_MIN_WIDTH, max)
  return Math.min(max, Math.max(min, width))
}

export function uid(): string {
  return `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
}

export function cleanTitle(raw: string): string {
  let text = (raw || '新对话').replace(/\s+/g, ' ').trim()
  if (/delete_wrong_question|mark_mastered|调用工具|wrong_id/i.test(text)) {
    text = '学习会话'
  }
  if (text.length > 18) text = `${text.slice(0, 18)}…`
  return text || '新对话'
}

export function cleanPreview(raw?: string | null): string {
  const text = (raw || '').replace(/\s+/g, ' ').trim()
  if (!text) return '暂无消息'
  if (text.length > 36) return `${text.slice(0, 36)}…`
  return text
}

/** 工具过程详情兜底清洗：把历史消息里残留的原始 JSON 压成一句人话。 */
export function formatToolDetail(raw?: string | null): string {
  const text = (raw || '').trim()
  if (!text.startsWith('{')) return text
  try {
    const data = JSON.parse(text) as Record<string, unknown>
    if ('score' in data) {
      const verdict = data.is_correct ? '通过' : '未通过'
      const parts = [`评分 ${data.score} 分，${verdict}`]
      const feedback = (data.feedback && typeof data.feedback === 'object' ? data.feedback : {}) as Record<string, unknown>
      const analysis = String(data.analysis || feedback.analysis || '').trim()
      if (analysis) parts.push(analysis)
      const missing = (data.missing_points || feedback.missing_points || []) as unknown[]
      if (Array.isArray(missing) && missing.length) {
        parts.push('待补：' + missing.slice(0, 2).map(m => String(m)).join('；'))
      }
      return parts.join('；')
    }
    if (data.confirm_required) return String(data.summary || data.message || '需要确认')
    for (const key of ['message', 'summary', 'title']) {
      if (data[key]) return String(data[key])
    }
    if ('ok' in data) return data.ok ? '完成' : ('失败：' + String(data.message || ''))
    return text
  } catch {
    return text
  }
}

/** 会话列表的相对时间：只展示粗粒度，避免时间戳挤占预览空间。 */
export function relativeTime(raw?: string | null): string {
  if (!raw) return ''
  const time = Date.parse(raw)
  if (!Number.isFinite(time)) return ''
  const minutes = Math.floor((Date.now() - time) / 60000)
  if (minutes < 1) return '刚刚'
  if (minutes < 60) return `${minutes} 分钟前`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `${hours} 小时前`
  const days = Math.floor(hours / 24)
  if (days < 7) return `${days} 天前`
  return new Date(time).toLocaleDateString('zh-CN', { month: 'numeric', day: 'numeric' })
}

const TOOL_LABELS: Record<string, string> = {
  search_knowledge_base: '正在检索知识库',
  get_document_context: '正在取原文',
  fetch_quiz_question: '正在抽题',
  evaluate_answer: '正在评分',
  query_term: '正在查术语',
  list_wrong_questions: '正在查错题本',
  text_to_speech: '正在准备发音',
  save_user_memory: '正在写入记忆',
  search_user_memory: '正在检索记忆',
  mark_mastered: '申请标记掌握',
  delete_wrong_question: '申请删除错题',
  generate_review_plans: '正在生成复习方案',
  get_active_plan: '正在查询今日计划',
  get_plan_items: '正在读取计划条目',
  activate_review_plan: '申请激活计划',
  cancel_review_plan: '申请取消计划',
  mark_plan_item_done: '标记计划完成',
  remove_plan_item: '申请移除计划条目',
}

export function toolStatus(source?: { tools?: { name: string }[] } | { name: string }[]): string {
  const tools = Array.isArray(source) ? source : source?.tools
  const last = tools?.[tools.length - 1]
  if (!last) return ''
  return TOOL_LABELS[last.name] || `工具：${last.name}`
}
