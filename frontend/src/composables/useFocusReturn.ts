import { nextTick } from 'vue'

export interface FocusReturn {
  /** 打开 Modal / 全屏 Drawer 之前调用，记录当前触发控件 */
  capture: () => void
  /** 关闭之后调用，把焦点还给触发控件 */
  restore: () => void
}

/**
 * 焦点返回：编辑 Modal、删除确认 Modal、移动全屏 Drawer 关闭后把焦点还给触发控件。
 * 桌面右侧停靠栏非模态，不需要 trap / 返回焦点。
 */
export function useFocusReturn(): FocusReturn {
  let trigger: HTMLElement | null = null

  function capture(): void {
    if (typeof document === 'undefined') return
    const active = document.activeElement
    trigger = active instanceof HTMLElement ? active : null
  }

  function restore(): void {
    const el = trigger
    trigger = null
    if (!el || typeof document === 'undefined') return
    void nextTick(() => {
      if (el.isConnected && typeof el.focus === 'function') el.focus()
    })
  }

  return { capture, restore }
}
