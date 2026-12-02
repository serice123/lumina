import http, { downloadUrl, unwrap } from './http'
import type { ApiEnvelope, PageParams, TtsResponse, TermCard, WordCard } from '@/types/api'

export interface TermListParams extends PageParams {
  keyword?: string
}

function pickList<T>(payload: T[] | { items?: T[] } | null): T[] {
  if (Array.isArray(payload)) return payload
  return payload?.items ?? []
}

export async function listTerms(params: TermListParams = {}): Promise<TermCard[]> {
  const { data } = await http.get<ApiEnvelope<TermCard[] | { items?: TermCard[] }>>('/api/terms', { params })
  return pickList(unwrap(data))
}

export async function getTerm(id: string | number): Promise<TermCard | null> {
  const { data } = await http.get<ApiEnvelope<TermCard>>('/api/terms/' + id)
  return unwrap(data)
}

export async function listWords(params: PageParams = {}): Promise<WordCard[]> {
  const { data } = await http.get<ApiEnvelope<WordCard[] | { items?: WordCard[] }>>('/api/words', { params })
  return pickList(unwrap(data))
}

export async function getWord(id: string | number): Promise<WordCard | null> {
  const { data } = await http.get<ApiEnvelope<WordCard>>('/api/words/' + id)
  return unwrap(data)
}

export function wordAudioUrl(id: string | number): string {
  return downloadUrl('/api/words/' + id + '/audio')
}

export function resolveAudioUrl(url: string | null | undefined): string {
  if (!url) return ''
  if (/^(https?:|data:|blob:)/.test(url)) return url
  if (url.startsWith('api/')) return downloadUrl('/' + url)
  if (url.startsWith('/')) return downloadUrl(url)
  return url
}

export function audioUrl(word: WordCard | string | number): string {
  if (typeof word === 'object' && word.audio_url) return resolveAudioUrl(word.audio_url)
  if (typeof word === 'object') return wordAudioUrl(word.id)
  if (typeof word === 'number') return wordAudioUrl(word)
  return downloadUrl('/api/tts?word=' + encodeURIComponent(word))
}

export async function synthesizeTts(payload: { word_id?: string | number; text?: string; voice?: string; speed?: number }): Promise<TtsResponse | null> {
  const { data } = await http.post<ApiEnvelope<TtsResponse>>('/api/tts', payload)
  return unwrap(data)
}
