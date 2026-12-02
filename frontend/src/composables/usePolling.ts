import {
  onDeactivated,
  onScopeDispose,
  ref,
  toValue,
  watch,
  type MaybeRefOrGetter,
  type Ref,
} from 'vue'

export interface PollingOptions<T> {
  /** 单次请求；返回后由调用方用 isTerminal 判断是否停止 */
  task: () => Promise<T>
  /** 是否启用（例如列表是否在路由上） */
  enabled?: MaybeRefOrGetter<boolean>
  /** 可选：用 IntersectionObserver 判定列表容器是否可见 */
  target?: MaybeRefOrGetter<Element | null | undefined>
  /** 正常间隔，默认 2000ms */
  intervalMs?: number
  /** 连续失败退避阶梯，默认 2→5→10→30s */
  backoffMs?: readonly number[]
  /** 完成 / 失败等终态判断；命中后停止轮询 */
  isTerminal?: (result: T) => boolean
  /** 每次成功返回后调用（用于更新列表 / 「更新于 X 秒前」） */
  onResult?: (result: T) => void
  /** 仅终态跃迁调用一次：由调用方发 Toast / 写 aria-live，不逐 2s 刷屏 */
  onTerminal?: (result: T) => void
  /** 请求异常时调用 */
  onError?: (error: unknown) => void
  /** 是否立即发起第一次请求，默认 true */
  immediate?: boolean
}

export interface PollingControl {
  /** 是否处于活动轮询状态（终态 / 停止后为 false） */
  running: Ref<boolean>
  /** 是否有请求在飞行中；为 true 时不发起下一次 */
  inFlight: Ref<boolean>
  /** 最近一次成功时间 */
  lastUpdatedAt: Ref<number | null>
  /** 连续失败次数 */
  failures: Ref<number>
  start: () => void
  stop: () => void
  /** 手动兜底刷新：清掉当前定时器并重新排程 */
  refresh: () => void
}

/**
 * 列表轮询：setTimeout 链（非 setInterval）、in-flight 去重、页面/列表可见才轮询、
 * 连续失败指数退避、终态即停、切页/卸载清理；Toast / aria-live 交给调用方。
 */
export function usePolling<T>(options: PollingOptions<T>): PollingControl {
  const intervalMs = options.intervalMs ?? 2000
  const backoffMs = options.backoffMs ?? [2000, 5000, 10000, 30000]

  const running = ref(false)
  const inFlight = ref(false)
  const lastUpdatedAt = ref<number | null>(null)
  const failures = ref(0)

  let timer: ReturnType<typeof setTimeout> | null = null
  let inflightLocal = false
  let disposed = false
  let terminalReached = false
  let stopped = false
  let pageVisible = true
  let listVisible = true
  let observer: IntersectionObserver | null = null

  function allowed(): boolean {
    return (
      !disposed &&
      !stopped &&
      !terminalReached &&
      toValue(options.enabled) !== false &&
      pageVisible &&
      listVisible
    )
  }

  function nextDelay(): number {
    const n = failures.value
    if (n <= 0) return intervalMs
    return backoffMs[Math.min(n - 1, backoffMs.length - 1)] ?? intervalMs
  }

  function clearTimer(): void {
    if (timer !== null) {
      clearTimeout(timer)
      timer = null
    }
  }

  function schedule(delay: number): void {
    clearTimer()
    if (!allowed()) {
      running.value = false
      return
    }
    running.value = true
    timer = setTimeout(() => { void run() }, delay)
  }

  async function run(): Promise<void> {
    timer = null
    if (!allowed() || inflightLocal) return

    inflightLocal = true
    inFlight.value = true
    try {
      const result = await options.task()
      failures.value = 0
      lastUpdatedAt.value = Date.now()
      options.onResult?.(result)

      if (options.isTerminal?.(result)) {
        terminalReached = true
        running.value = false
        options.onTerminal?.(result)
        return
      }
    } catch (error) {
      failures.value += 1
      options.onError?.(error)
    } finally {
      inflightLocal = false
      inFlight.value = false
      schedule(nextDelay())
    }
  }

  function start(): void {
    if (disposed) return
    stopped = false
    terminalReached = false
    failures.value = 0
    void run()
  }

  function stop(): void {
    // 飞行中的请求会在 finally 里排下一轮，必须显式标记停止，避免被复活
    stopped = true
    terminalReached = false
    clearTimer()
    running.value = false
  }

  function refresh(): void {
    stop()
    stopped = false
    schedule(0)
  }

  function onVisibilityChange(): void {
    pageVisible = typeof document === 'undefined' || document.visibilityState === 'visible'
    if (!pageVisible) {
      clearTimer()
      running.value = false
    } else if (!terminalReached) {
      stopped = false
      schedule(0)
    }
  }

  if (typeof document !== 'undefined') {
    document.addEventListener('visibilitychange', onVisibilityChange)
    onScopeDispose(() => document.removeEventListener('visibilitychange', onVisibilityChange))
  }

  watch(
    () => options.target ? toValue(options.target) : null,
    (el) => {
      observer?.disconnect()
      observer = null
      listVisible = true
      if (!el || typeof IntersectionObserver === 'undefined') return
      observer = new IntersectionObserver((entries) => {
        const entry = entries[0]
        listVisible = entry ? entry.isIntersecting : true
        if (!listVisible) {
          clearTimer()
          running.value = false
        } else if (!terminalReached) {
          stopped = false
          schedule(0)
        }
      })
      observer.observe(el)
    },
    { immediate: true },
  )

  watch(
    () => toValue(options.enabled),
    (enabled) => {
      if (enabled === false) {
        clearTimer()
        running.value = false
      } else if (!terminalReached) {
        stopped = false
        schedule(0)
      }
    },
  )

  onDeactivated(stop)
  onScopeDispose(() => {
    disposed = true
    clearTimer()
    observer?.disconnect()
    observer = null
    running.value = false
  })

  if (options.immediate !== false) schedule(0)

  return { running, inFlight, lastUpdatedAt, failures, start, stop, refresh }
}
