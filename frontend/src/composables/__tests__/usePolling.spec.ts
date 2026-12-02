import { describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { usePolling, type PollingControl, type PollingOptions } from '../usePolling'

function withPolling<T>(options: PollingOptions<T>): { control: PollingControl; unmount: () => void } {
  let control!: PollingControl
  const Comp = {
    setup() {
      control = usePolling(options)
      return () => null
    },
  }
  const wrapper = mount(Comp)
  return { control, unmount: () => wrapper.unmount() }
}

describe('usePolling', () => {
  it('命中终态后停止轮询，不再发起后续请求', async () => {
    const task = vi.fn().mockResolvedValue({ done: true })
    const onTerminal = vi.fn()
    const { control, unmount } = withPolling({
      task,
      intervalMs: 5,
      isTerminal: result => result.done,
      onTerminal,
    })

    control.start()
    await vi.waitFor(() => expect(onTerminal).toHaveBeenCalledTimes(1))
    expect(task).toHaveBeenCalledTimes(1)
    expect(control.running.value).toBe(false)

    await new Promise(resolve => setTimeout(resolve, 25))
    expect(task).toHaveBeenCalledTimes(1)
    unmount()
  })

  it('stop 后取消已排程的下一轮，包括飞行中请求的 finally 排程', async () => {
    const task = vi.fn().mockResolvedValue({ done: false })
    const { control, unmount } = withPolling({ task, intervalMs: 5 })

    control.start()
    await vi.waitFor(() => expect(task).toHaveBeenCalledTimes(1))
    control.stop()
    expect(control.running.value).toBe(false)

    await new Promise(resolve => setTimeout(resolve, 25))
    expect(task).toHaveBeenCalledTimes(1)
    unmount()
  })

  it('start 可以重新启动已停止的轮询', async () => {
    const task = vi.fn().mockResolvedValue({ done: false })
    const { control, unmount } = withPolling({ task, intervalMs: 5 })

    control.start()
    await vi.waitFor(() => expect(task).toHaveBeenCalledTimes(1))
    control.stop()
    control.start()
    await vi.waitFor(() => expect(task).toHaveBeenCalledTimes(2))
    expect(control.running.value).toBe(true)
    unmount()
  })

  it('enabled 为 false 时不发起请求', async () => {
    const task = vi.fn().mockResolvedValue({})
    const { control, unmount } = withPolling({
      task,
      enabled: false,
      intervalMs: 5,
      immediate: false,
    })

    control.start()
    await new Promise(resolve => setTimeout(resolve, 20))
    expect(task).not.toHaveBeenCalled()
    unmount()
  })
})
