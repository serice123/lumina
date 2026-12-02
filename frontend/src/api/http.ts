import axios from 'axios'
import type { ApiEnvelope } from '@/types/api'
import { API_BASE_URL, SINGLE_USER_ID } from './config'

const http = axios.create({
  baseURL: API_BASE_URL,
  timeout: 30000,
})

http.interceptors.request.use(config => {
  config.headers = config.headers || {}
  config.headers['X-User-Id'] = String(SINGLE_USER_ID)
  return config
})

http.interceptors.response.use(
  response => {
    const payload = response.data as ApiEnvelope<unknown> | null | undefined
    if (payload && typeof payload === 'object' && 'code' in payload && payload.code !== 0) {
      return Promise.reject(new Error(payload.message || '请求失败'))
    }
    return response
  },
  error => {
    const envelope = error.response?.data as ApiEnvelope<unknown> | undefined
    const message = envelope?.message || error.message || '请求失败'
    return Promise.reject(new Error(message))
  },
)

export function unwrap<T>(envelope: ApiEnvelope<T> | null | undefined): T | null {
  if (!envelope) return null
  if (envelope.code !== 0) throw new Error(envelope.message || '请求失败')
  return envelope.data ?? null
}

export function downloadUrl(path: string): string {
  return http.getUri({ url: path })
}

export default http
