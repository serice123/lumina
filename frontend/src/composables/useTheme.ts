import { ref, type Ref } from 'vue'

export type ThemeMode = 'light' | 'dark'

const STORAGE_KEY = 'study-theme'

function initialTheme(): ThemeMode {
  if (typeof document === 'undefined') return 'light'
  // index.html 的内联脚本已在此之前设置好 data-theme，这里只读取结果，不再二次判定。
  const fromRoot = document.documentElement.dataset.theme
  if (fromRoot === 'dark' || fromRoot === 'light') return fromRoot
  return typeof window !== 'undefined' && window.matchMedia('(prefers-color-scheme: dark)').matches
    ? 'dark'
    : 'light'
}

/* 模块级单例：所有调用点共享同一份状态，不需要 Pinia store */
const theme: Ref<ThemeMode> = ref<ThemeMode>(initialTheme())

let switchingToken = 0

function applyTheme(next: ThemeMode): void {
  if (typeof document === 'undefined') return
  const root = document.documentElement
  // 顺序关键：先落 DOM/CSS，再更新 ref，让依赖 theme 的 computed 读到新变量。
  // 同时把动效 token 归零一帧，保证切换 0ms、hover 过渡不产生颜色拖尾。
  root.setAttribute('data-theme-switching', '')
  const token = ++switchingToken
  root.dataset.theme = next
  root.style.colorScheme = next
  const schedule = typeof requestAnimationFrame === 'function'
    ? requestAnimationFrame
    : (cb: FrameRequestCallback) => setTimeout(cb, 0) as unknown as number
  schedule(() => schedule(() => {
    if (token === switchingToken) root.removeAttribute('data-theme-switching')
  }))
  try {
    localStorage.setItem(STORAGE_KEY, next)
  } catch {
    // 隐私模式 / 禁用存储时降级为本次会话内生效，不阻断切换。
  }
}

export function useTheme() {
  function setTheme(next: ThemeMode): void {
    if (theme.value === next) {
      applyTheme(next)
      return
    }
    applyTheme(next)
    theme.value = next
  }

  function toggleTheme(): void {
    setTheme(theme.value === 'dark' ? 'light' : 'dark')
  }

  return { theme, setTheme, toggleTheme }
}
