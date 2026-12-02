import http, { downloadUrl, unwrap } from './http'
import type { ApiEnvelope, DocumentItem, DocumentStatus, GenerationTask, PageParams } from '@/types/api'

export interface DocumentListParams extends PageParams {
  parse_status?: string
  generation_status?: string
}

function pickList(payload: DocumentItem[] | { items?: DocumentItem[] } | null): DocumentItem[] {
  if (Array.isArray(payload)) return payload
  return payload?.items ?? []
}

export async function listDocuments(params: DocumentListParams = {}): Promise<DocumentItem[]> {
  const { data } = await http.get<ApiEnvelope<DocumentItem[] | { items?: DocumentItem[] }>>('/api/documents', { params })
  return pickList(unwrap(data))
}

export async function uploadDocument(
  file: File,
  onProgress?: (percent: number) => void,
  studyTime?: string | null,
): Promise<DocumentItem> {
  const form = new FormData()
  form.append('file', file)
  if (studyTime) form.append('study_time', studyTime)
  const { data } = await http.post<ApiEnvelope<DocumentItem>>('/api/documents', form, {
    onUploadProgress: event => {
      if (!onProgress || !event.total) return
      onProgress(Math.min(100, Math.round((event.loaded * 100) / event.total)))
    },
  })
  const item = unwrap(data)
  if (!item) throw new Error('上传结果为空')
  return item
}

export async function updateDocumentStudyTime(
  id: string | number,
  studyTime: string | null,
): Promise<DocumentItem | null> {
  const { data } = await http.patch<ApiEnvelope<DocumentItem>>('/api/documents/' + id + '/study-time', {
    study_time: studyTime,
  })
  return unwrap(data)
}

export async function batchUpdateDocumentStudyTime(
  docIds: Array<string | number>,
  studyTime: string | null,
): Promise<{ updated: number; items: DocumentItem[] } | null> {
  const { data } = await http.patch<ApiEnvelope<{ updated: number; items: DocumentItem[] }>>(
    '/api/documents/study-time/batch',
    { doc_ids: docIds, study_time: studyTime },
  )
  return unwrap(data)
}

export async function getDocumentStatus(id: string | number): Promise<DocumentStatus> {
  const { data } = await http.get<ApiEnvelope<DocumentStatus>>('/api/documents/' + id + '/status')
  const status = unwrap(data)
  if (!status) throw new Error('状态查询为空')
  return status
}

export async function generateDocument(id: string | number): Promise<GenerationTask | null> {
  const { data } = await http.post<ApiEnvelope<GenerationTask>>('/api/documents/' + id + '/generate')
  return unwrap(data)
}

export async function pauseDocument(id: string | number): Promise<GenerationTask | null> {
  const { data } = await http.post<ApiEnvelope<GenerationTask>>('/api/documents/' + id + '/pause')
  return unwrap(data)
}

export async function retryDocument(id: string | number): Promise<GenerationTask | null> {
  const { data } = await http.post<ApiEnvelope<GenerationTask>>('/api/documents/' + id + '/retry')
  return unwrap(data)
}

export async function deleteDocument(id: string | number): Promise<void> {
  await http.delete('/api/documents/' + id)
}

export function documentFileUrl(id: string | number): string {
  return downloadUrl('/api/documents/' + id + '/file')
}

export async function downloadDocumentFile(id: string | number): Promise<Blob> {
  const { data } = await http.get<Blob>('/api/documents/' + id + '/file', { responseType: 'blob' })
  return data
}
