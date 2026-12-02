import http, { unwrap } from './http'
import type { ApiEnvelope, TtsResponse } from '@/types/api'

export async function synthesizeSpeech(payload: { word_id?: string | number; text?: string; voice?: string; speed?: number }): Promise<TtsResponse | null> {
  const { data } = await http.post<ApiEnvelope<TtsResponse>>('/api/tts', payload)
  return unwrap(data)
}
