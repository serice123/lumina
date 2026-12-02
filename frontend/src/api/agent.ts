import http, { unwrap } from './http'
import { API_BASE_URL } from './config'
import type { ApiEnvelope } from '@/types/api'

export interface AgentConversation {
  thread_id: string
  title: string
  last_message_preview?: string | null
  created_at?: string | null
  updated_at?: string | null
}

export interface ConfirmCard {
  action_id: string
  action_type: string
  target?: string
  summary?: string
  impact?: string
  tool?: string
  status?: 'pending' | 'confirmed' | 'cancelled' | 'failed'
}

export interface ReviewPlanCard {
  id: number
  title: string
  focus_label?: string
  strategy_key?: string
  status?: string
  item_count?: number
  total_minutes?: number
  categories?: string[]
}

export type AgentSseEvent =
  | { event: 'thinking'; data: { text: string } }
  | { event: 'content'; data: { text: string } }
  | { event: 'tool_start'; data: { tool: string; input?: unknown } }
  | { event: 'tool_result'; data: { tool: string; output?: string } }
  | { event: 'confirm_required'; data: ConfirmCard }
  | { event: 'review_plans'; data: { tool?: string; plans: ReviewPlanCard[] } }
  | { event: 'done'; data: Record<string, unknown> }
  | { event: 'error'; data: { message: string } }

const baseURL = () => http.defaults.baseURL || API_BASE_URL

export async function listConversations(): Promise<AgentConversation[]> {
  const { data } = await http.get<ApiEnvelope<AgentConversation[]>>('/api/agent/conversations')
  return unwrap(data) || []
}

export async function createConversation(): Promise<AgentConversation> {
  const { data } = await http.post<ApiEnvelope<AgentConversation>>('/api/agent/conversations')
  const row = unwrap(data)
  if (!row) throw new Error('创建会话失败')
  return row
}

export async function renameConversation(threadId: string, title: string): Promise<AgentConversation> {
  const { data } = await http.patch<ApiEnvelope<AgentConversation>>(`/api/agent/conversations/${threadId}`, { title })
  const row = unwrap(data)
  if (!row) throw new Error('重命名失败')
  return row
}

export async function deleteConversation(threadId: string): Promise<void> {
  await http.delete(`/api/agent/conversations/${threadId}`)
}

export interface ConversationMessage {
  role: 'user' | 'assistant'
  content: string
}

export async function loadConversationMessages(threadId: string): Promise<ConversationMessage[]> {
  const { data } = await http.get<ApiEnvelope<{ items: ConversationMessage[]; total: number }>>(
    `/api/agent/conversations/${threadId}/messages`,
  )
  return unwrap(data)?.items ?? []
}

async function consumeSse(
  response: Response,
  onEvent: (evt: AgentSseEvent) => void,
): Promise<void> {
  if (!response.ok || !response.body) {
    let detail = `HTTP ${response.status}`
    try {
      const payload = await response.json()
      detail = payload?.message || detail
    } catch {
      /* ignore */
    }
    throw new Error(detail)
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''
  let eventName = 'message'

  const dispatchLine = (raw: string) => {
    const line = raw.replace(/\r$/, '')
    if (!line) {
      eventName = 'message'
      return
    }
    if (line.startsWith('event:')) {
      eventName = line.slice(6).trim()
      return
    }
    if (line.startsWith('data:')) {
      const text = line.slice(5).trim()
      try {
        const data = JSON.parse(text)
        onEvent({ event: eventName, data } as AgentSseEvent)
      } catch {
        /* ignore malformed */
      }
    }
  }

  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    // 兼容 \n 与 \r\n，按行即时分发，不攒整段
    let splitAt = buffer.indexOf('\n')
    while (splitAt >= 0) {
      const raw = buffer.slice(0, splitAt)
      buffer = buffer.slice(splitAt + 1)
      dispatchLine(raw)
      splitAt = buffer.indexOf('\n')
    }
  }
  if (buffer.trim()) dispatchLine(buffer)
}

export async function streamChat(
  threadId: string,
  message: string,
  onEvent: (evt: AgentSseEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const response = await fetch(`${baseURL()}/api/agent/chat/stream`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'X-User-Id': '1',
      Accept: 'text/event-stream',
    },
    body: JSON.stringify({ thread_id: threadId, message }),
    signal,
  })
  await consumeSse(response, onEvent)
}

export async function streamConfirmAction(
  actionId: string,
  confirmed: boolean,
  onEvent: (evt: AgentSseEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const path = confirmed
    ? `/api/agent/actions/${actionId}/confirm/stream`
    : `/api/agent/actions/${actionId}/cancel/stream`
  const response = await fetch(`${baseURL()}${path}`, {
    method: 'POST',
    headers: {
      'X-User-Id': '1',
      Accept: 'text/event-stream',
    },
    signal,
  })
  await consumeSse(response, onEvent)
}
