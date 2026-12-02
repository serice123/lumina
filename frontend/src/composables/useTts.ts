import { onScopeDispose, ref, type Ref } from 'vue'

export interface UseTtsOptions {
  /** play 省略时使用浏览器 SpeechSynthesis；lang 默认 en-US */
  lang?: string
  /** 8s 超时自动恢复，避免 loading 卡死 */
  timeoutMs?: number
  /** 自定义播放（例如后端 audioUrl）。signal 中止时必须停止播放 */
  play?: (text: string, signal: AbortSignal) => Promise<void>
  /** 失败回调：由调用方弹 Toast「发音暂不可用」并提供重试 */
  onError?: (error: unknown) => void
}

export interface UseTtsReturn {
  playing: Ref<boolean>
  failed: Ref<boolean>
  error: Ref<Error | null>
  /** 当前环境是否支持语音合成 */
  supported: () => boolean
  /** 播放一次；返回是否成功启动。失败后由调用方主动重试，不自动循环 */
  speak: (text: string) => Promise<boolean>
  /** 停止播放并复位 loading */
  stop: () => void
}

function defaultSpeak(text: string, lang: string, signal: AbortSignal): Promise<void> {
  return new Promise<void>((resolve, reject) => {
    if (typeof window === 'undefined' || !('speechSynthesis' in window)) {
      reject(new Error('当前浏览器不支持语音合成'))
      return
    }

    const utterance = new SpeechSynthesisUtterance(text)
    utterance.lang = lang

    const cleanup = (): void => {
      utterance.onend = null
      utterance.onerror = null
      signal.removeEventListener('abort', onAbort)
    }
    const onAbort = (): void => {
      window.speechSynthesis.cancel()
      cleanup()
      reject(new DOMException('发音已中止', 'AbortError'))
    }

    utterance.onend = () => {
      cleanup()
      resolve()
    }
    utterance.onerror = (event) => {
      cleanup()
      reject(new Error(event.error || '发音失败'))
    }
    signal.addEventListener('abort', onAbort, { once: true })

    window.speechSynthesis.cancel()
    window.speechSynthesis.speak(utterance)
  })
}

/**
 * TTS：只管播放状态 / 8s 超时 / 失败可重试；音标与释义文本不依赖音频，
 * 失败或不支持时由视图层保留完整文字并提示重试，不自动循环。
 */
export function useTts(options: UseTtsOptions = {}): UseTtsReturn {
  const lang = options.lang ?? 'en-US'
  const timeoutMs = options.timeoutMs ?? 8000

  const playing = ref(false)
  const failed = ref(false)
  const error = ref<Error | null>(null)

  let controller: AbortController | null = null
  let timer: ReturnType<typeof setTimeout> | null = null

  function supported(): boolean {
    return typeof window !== 'undefined' && ('speechSynthesis' in window || Boolean(options.play))
  }

  function finish(failure: Error | null): void {
    playing.value = false
    if (failure) {
      failed.value = true
      error.value = failure
      options.onError?.(failure)
    } else {
      failed.value = false
      error.value = null
    }
  }

  function stop(): void {
    if (timer !== null) {
      clearTimeout(timer)
      timer = null
    }
    controller?.abort()
    controller = null
    playing.value = false
  }

  async function speak(text: string): Promise<boolean> {
    const value = text.trim()
    if (!value) return false

    stop()
    failed.value = false
    error.value = null

    const current = new AbortController()
    controller = current
    playing.value = true

    timer = setTimeout(() => {
      current.abort()
      finish(new Error('发音超时，请重试'))
    }, timeoutMs)

    try {
      const task = options.play
        ? options.play(value, current.signal)
        : defaultSpeak(value, lang, current.signal)
      await task
      if (!current.signal.aborted) finish(null)
      return !current.signal.aborted
    } catch (err) {
      if (!current.signal.aborted) {
        finish(err instanceof Error ? err : new Error(String(err)))
      }
      return false
    } finally {
      if (timer !== null) {
        clearTimeout(timer)
        timer = null
      }
      if (controller === current) controller = null
    }
  }

  onScopeDispose(stop)

  return { playing, failed, error, supported, speak, stop }
}
