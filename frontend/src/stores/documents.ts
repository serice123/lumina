import { defineStore } from 'pinia'
import { ref } from 'vue'
import { listDocuments } from '@/api/documents'
import type { DocumentItem } from '@/types/api'

/**
 * 文档列表的共享缓存。
 * 三个视图（知识库 / 练习配置 / 题目复习）只读同一份数据，
 * 避免各自调用 listDocuments() 造成重复请求与状态漂移。
 */
export const useDocumentsStore = defineStore('documents', () => {
  const items = ref<DocumentItem[]>([])
  const loading = ref(false)
  const error = ref('')
  let loaded = false

  async function load(force = false): Promise<DocumentItem[]> {
    if (loaded && !force) return items.value
    loading.value = true
    error.value = ''
    try {
      items.value = await listDocuments()
      loaded = true
    } catch (e) {
      items.value = []
      error.value = e instanceof Error ? e.message : '加载文档失败'
    } finally {
      loading.value = false
    }
    return items.value
  }

  function invalidate(): void {
    loaded = false
  }

  return { items, loading, error, load, invalidate }
})
