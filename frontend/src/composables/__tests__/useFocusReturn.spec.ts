import { describe, expect, it } from 'vitest'
import { useFocusReturn } from '../useFocusReturn'

describe('useFocusReturn', () => {
  it('关闭后把焦点还给捕获时的触发控件', async () => {
    const trigger = document.createElement('button')
    const other = document.createElement('button')
    document.body.append(trigger, other)
    trigger.focus()
    expect(document.activeElement).toBe(trigger)

    const focus = useFocusReturn()
    focus.capture()
    other.focus()
    expect(document.activeElement).toBe(other)

    focus.restore()
    await new Promise(resolve => setTimeout(resolve, 0))
    expect(document.activeElement).toBe(trigger)

    trigger.remove()
    other.remove()
  })

  it('restore 后再次调用不会把焦点还给已释放的控件', async () => {
    const trigger = document.createElement('button')
    document.body.append(trigger)
    trigger.focus()

    const focus = useFocusReturn()
    focus.capture()
    trigger.remove()
    focus.restore()
    await new Promise(resolve => setTimeout(resolve, 0))
    expect(document.activeElement).not.toBe(trigger)
  })
})
