import { describe, expect, it, vi } from 'vitest'
import { clampFab, clampWidth, cleanPreview, cleanTitle, formatToolDetail, relativeTime, toolStatus } from '../agentUtils'

describe('agentUtils', () => {
  it('cleanTitle 折叠空白、脱敏工具会话并截断', () => {
    expect(cleanTitle('  学习   计划  ')).toBe('学习 计划')
    expect(cleanTitle('delete_wrong_question 结果')).toBe('学习会话')
    expect(cleanTitle('')).toBe('新对话')
    expect(cleanTitle('很长'.repeat(20)).length).toBe(19)
  })

  it('cleanPreview 空值给占位、超长截断', () => {
    expect(cleanPreview(null)).toBe('暂无消息')
    expect(cleanPreview('a'.repeat(50))).toBe(`${'a'.repeat(36)}…`)
  })

  it('relativeTime 按粒度输出，无效值返回空', () => {
    const now = Date.now()
    expect(relativeTime(new Date(now - 30_000).toISOString())).toBe('刚刚')
    expect(relativeTime(new Date(now - 5 * 60_000).toISOString())).toBe('5 分钟前')
    expect(relativeTime(new Date(now - 3 * 3_600_000).toISOString())).toBe('3 小时前')
    expect(relativeTime('not-a-date')).toBe('')
  })

  it('formatToolDetail 把评分 JSON 压成人话', () => {
    const raw = JSON.stringify({
      score: 20, is_correct: false, analysis: '缺少实现细节',
      feedback: { missing_points: ['没说清区分方法', '没提过期处理'] },
    })
    const text = formatToolDetail(raw)
    expect(text).toContain('评分 20 分')
    expect(text).toContain('未通过')
    expect(text).toContain('缺少实现细节')
    expect(text).toContain('待补：没说清区分方法')
    expect(text).not.toContain('{')
    expect(formatToolDetail('普通文本')).toBe('普通文本')
  })

  it('toolStatus 同时接受消息对象与工具数组', () => {
    expect(toolStatus([{ name: 'evaluate_answer' }])).toBe('正在评分')
    expect(toolStatus({ tools: [{ name: 'query_term' }] })).toBe('正在查术语')
    expect(toolStatus([])).toBe('')
  })

  it('clampFab 限制在视口内并保留边距', () => {
    expect(clampFab(-10, -10, 1000, 800)).toEqual({ x: 12, y: 12 })
    expect(clampFab(9999, 9999, 1000, 800)).toEqual({ x: 936, y: 736 })
    expect(clampFab(500, 400, 1000, 800)).toEqual({ x: 500, y: 400 })
  })

  it('clampFab 用 minX 挡住左侧侧栏覆盖区，球不会被藏死', () => {
    // 拖进侧栏下方（x=40）时被推到侧栏右边缘，始终可点击
    expect(clampFab(40, 300, 1440, 900, 228)).toEqual({ x: 228, y: 300 })
    expect(clampFab(150, 300, 1440, 900, 228)).toEqual({ x: 228, y: 300 })
    expect(clampFab(600, 300, 1440, 900, 228)).toEqual({ x: 600, y: 300 })
    // 极窄视口：minX 不能超过右侧边界，否则会被反向推出视口
    expect(clampFab(0, 0, 80, 100, 228)).toEqual({ x: 16, y: 12 })
  })

  it('clampWidth 在最小最大之间收敛', () => {
    expect(clampWidth(100, 1440)).toBe(360)
    expect(clampWidth(9999, 1440)).toBe(640)
    expect(clampWidth(500, 1440)).toBe(500)
    expect(clampWidth(500, 400)).toBe(376)
  })
})
