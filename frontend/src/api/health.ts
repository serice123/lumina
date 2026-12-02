import http, { unwrap } from './http'
import type { ApiEnvelope } from '@/types/api'

export interface HealthStatus {
  status: string
  [key: string]: unknown
}

export async function getHealth(): Promise<HealthStatus | null> {
  const { data } = await http.get<ApiEnvelope<HealthStatus>>('/api/health')
  return unwrap(data)
}
