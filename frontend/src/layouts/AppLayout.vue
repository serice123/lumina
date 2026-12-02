<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { RouterLink, RouterView, useRoute, useRouter } from 'vue-router'
import {
  NConfigProvider,
  NDialogProvider,
  NDrawer,
  NDrawerContent,
  NLayout,
  NLayoutSider,
  NLayoutContent,
  NMessageProvider,
  darkTheme,
} from 'naive-ui'
import { useTheme } from '../composables/useTheme'
import { useFocusReturn } from '../composables/useFocusReturn'
import { naiveTheme } from '../theme'
import AgentAssistant from '../components/agent/AgentAssistant.vue'

const route = useRoute()
const router = useRouter()

/* Naive UI 与自定义 CSS 共用同一真值源（CSS 变量），主题切换时同步重算 */
const { theme, toggleTheme } = useTheme()
const { theme: naiveUiTheme, themeOverrides, refresh } = naiveTheme(theme, darkTheme)

/* 线性图标：不引入图标库，24px 网格、1.5 描边，跟随 currentColor */
type IconName = 'knowledge' | 'news' | 'review' | 'practice' | 'terms' | 'wrong' | 'plans'
const iconPaths: Record<IconName, string[]> = {
  knowledge: [
    'M12 6.6C10.4 5.3 8.1 4.6 4 4.6v13c4.1 0 6.4.7 8 2 1.6-1.3 3.9-2 8-2v-13c-4.1 0-6.4.7-8 2z',
    'M12 6.6v13',
  ],
  news: [
    'M4 5h16a1 1 0 0 1 1 1v12a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1z',
    'M7 9h10',
    'M7 13h10',
    'M7 17h6',
  ],
  review: [
    'M5 4h10l4 4v12a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1z',
    'M14 4v4h4',
    'M8 13h8',
    'M8 17h5',
  ],
  practice: [
    'M5 4h14a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1z',
    'M8.4 12.3l2.3 2.3 4.9-5.1',
  ],
  terms: [
    'M20 12.6 12.6 20a1.5 1.5 0 0 1-2.1 0L4 13.5V5a1 1 0 0 1 1-1h7.5L20 11.5a.8.8 0 0 1 0 1.1z',
    'M8.6 8.6h.01',
  ],
  wrong: [
    'M6 4h12a1 1 0 0 1 1 1v15l-7-4-7 4V5a1 1 0 0 1 1-1z',
    'M9.6 9.4l4.8 4.8',
    'M14.4 9.4l-4.8 4.8',
  ],
  plans: [
    'M7 3h10a1 1 0 0 1 1 1v16l-6-3-6 3V4a1 1 0 0 1 1-1z',
    'M9 8h6',
    'M9 12h6',
  ],
}

interface NavItem {
  key: string
  label: string
  paths: string[]
}

/* 自渲染 <router-link>：天然可 Tab / Enter，补 Space 处理，DOM 顺序在内容区之前 */
/* 统计页已从主导航退役：样本小、分类不稳，学习信号交给错题本 / 练习反馈 */
const navItems: NavItem[] = [
  { key: 'knowledge', label: '知识库', paths: iconPaths.knowledge },
  { key: 'news', label: 'AI 新闻', paths: iconPaths.news },
  { key: 'review', label: '题目复习', paths: iconPaths.review },
  { key: 'practice', label: '练习', paths: iconPaths.practice },
  { key: 'plans', label: '复习计划', paths: iconPaths.plans },
  { key: 'terms', label: '术语与单词', paths: iconPaths.terms },
  { key: 'wrong', label: '错题本', paths: iconPaths.wrong },
]

const activeKey = computed(() => {
  const name = String(route.name || 'knowledge')
  return name === 'news-detail' ? 'news' : name
})

function navigate(key: string) {
  void router.push({ name: key })
}

/* md 默认跟随视口；用户手动收缩优先，并写入 localStorage。
   xs(<768) 隐藏侧栏改顶栏 + 全屏抽屉。 */
const NAV_COLLAPSE_KEY = 'fx-nav-collapsed'
const mediaQuery = typeof window !== 'undefined'
  ? window.matchMedia('(max-width: 900px)')
  : null
const mediaCollapsed = ref<boolean>(mediaQuery?.matches ?? false)
const userCollapsed = ref<boolean | null>((() => {
  try {
    const raw = localStorage.getItem(NAV_COLLAPSE_KEY)
    if (raw === '1') return true
    if (raw === '0') return false
  } catch { /* ignore */ }
  return null
})())
const collapsed = computed(() => userCollapsed.value ?? mediaCollapsed.value)

const mobileQuery = typeof window !== 'undefined'
  ? window.matchMedia('(max-width: 767px)')
  : null
const isMobile = ref<boolean>(mobileQuery?.matches ?? false)

const drawerOpen = ref(false)
const menuToggle = ref<HTMLElement | null>(null)
const focusReturn = useFocusReturn()

function syncViewport(event: MediaQueryListEvent) {
  mediaCollapsed.value = event.matches
}

function toggleNavCollapsed() {
  const next = !collapsed.value
  userCollapsed.value = next
  try {
    localStorage.setItem(NAV_COLLAPSE_KEY, next ? '1' : '0')
  } catch { /* ignore */ }
}

function syncMobile(event: MediaQueryListEvent) {
  isMobile.value = event.matches
  if (event.matches) drawerOpen.value = false
}

function openDrawer() {
  focusReturn.capture()
  drawerOpen.value = true
}

function handleDrawerUpdate(show: boolean) {
  drawerOpen.value = show
  if (!show) focusReturn.restore()
}

function closeDrawerAfterNav() {
  drawerOpen.value = false
  focusReturn.restore()
}

onMounted(() => {
  mediaQuery?.addEventListener('change', syncViewport)
  mobileQuery?.addEventListener('change', syncMobile)
  // 样式表此时已注入（dev 下由 JS 注入），重算一次 overrides 兜住首屏空读。
  refresh()
})
onBeforeUnmount(() => {
  mediaQuery?.removeEventListener('change', syncViewport)
  mobileQuery?.removeEventListener('change', syncMobile)
})
</script>

<template>
  <n-config-provider :theme="naiveUiTheme" :theme-overrides="themeOverrides">
    <n-layout
      :has-sider="!isMobile"
      class="app-shell"
      :class="{ 'app-shell--with-sidebar': !isMobile, 'app-shell--sidebar-collapsed': !isMobile && collapsed }"
    >
      <n-layout-sider
        v-if="!isMobile"
        class="sidebar"
        :class="{ 'sidebar--collapsed': collapsed }"
        bordered
        collapse-mode="width"
        :collapsed="collapsed"
        :collapsed-width="64"
        :width="220"
        :show-trigger="false"
        :native-scrollbar="false"
      >
        <div class="brand" :class="{ 'brand--collapsed': collapsed }">
          <div class="brand-mark" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">
              <path d="M12 6.6C10.4 5.3 8.1 4.6 4 4.6v13c4.1 0 6.4.7 8 2 1.6-1.3 3.9-2 8-2v-13c-4.1 0-6.4.7-8 2z" />
              <path d="M12 6.6v13" />
            </svg>
          </div>
          <div v-if="!collapsed" class="brand-text">
            <strong>Lumina</strong>
            <span>个人知识工作台</span>
          </div>
          <button
            type="button"
            class="nav-collapse-btn"
            :aria-label="collapsed ? '展开导航' : '收起导航'"
            :title="collapsed ? '展开导航' : '收起导航'"
            @click="toggleNavCollapsed"
          >
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" aria-hidden="true">
              <path v-if="collapsed" d="M9 6l6 6-6 6" />
              <path v-else d="M15 6l-6 6 6 6" />
            </svg>
          </button>
        </div>

        <nav class="nav" :class="{ 'nav--collapsed': collapsed }" aria-label="主导航">
          <router-link
            v-for="item in navItems"
            :key="item.key"
            :to="{ name: item.key }"
            class="nav-item"
            :class="{ 'is-active': activeKey === item.key, 'nav-item--collapsed': collapsed }"
            :aria-label="collapsed ? item.label : undefined"
            :title="collapsed ? item.label : undefined"
            :aria-current="activeKey === item.key ? 'page' : undefined"
            @keydown.space.prevent="navigate(item.key)"
          >
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <path v-for="d in item.paths" :key="d" :d="d" />
            </svg>
            <span v-if="!collapsed">{{ item.label }}</span>
          </router-link>
        </nav>

        <div class="sidebar-bottom" :class="{ 'sidebar-bottom--collapsed': collapsed }">
          <button
            class="theme-switch"
            type="button"
            role="switch"
            :aria-checked="theme === 'dark'"
            :aria-label="collapsed ? '深色主题' : '切换深浅主题'"
            :title="theme === 'dark' ? '切换到浅色主题' : '切换到深色主题'"
            @click="toggleTheme"
          >
            <svg v-if="theme === 'light'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <path d="M20.5 14.2A8.5 8.5 0 0 1 9.8 3.5a8.5 8.5 0 1 0 10.7 10.7z" />
            </svg>
            <svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <circle cx="12" cy="12" r="4" />
              <path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M18.7 5.3l-1.4 1.4M6.7 17.3l-1.4 1.4" />
            </svg>
            <span v-if="!collapsed">{{ theme === 'dark' ? '深色' : '浅色' }}</span>
          </button>
          <div v-if="!collapsed" class="sidebar-foot">把资料变成题目，把错题变成进步</div>
        </div>
      </n-layout-sider>

      <header v-if="isMobile" class="mobile-topbar">
        <div class="brand">
          <div class="brand-mark" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">
              <path d="M12 6.6C10.4 5.3 8.1 4.6 4 4.6v13c4.1 0 6.4.7 8 2 1.6-1.3 3.9-2 8-2v-13c-4.1 0-6.4.7-8 2z" />
              <path d="M12 6.6v13" />
            </svg>
          </div>
          <div class="brand-text">
            <strong>Lumina</strong>
            <span>个人知识工作台</span>
          </div>
        </div>
        <div class="mobile-actions">
          <button
            ref="menuToggle"
            class="menu-toggle"
            type="button"
            aria-label="打开导航菜单"
            :aria-expanded="drawerOpen"
            aria-controls="mobile-nav-drawer"
            @click="openDrawer"
          >
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <path d="M4 7h16M4 12h16M4 17h16" />
            </svg>
          </button>
          <button
            class="theme-switch"
            type="button"
            role="switch"
            :aria-checked="theme === 'dark'"
            aria-label="切换深浅主题"
            :title="theme === 'dark' ? '切换到浅色主题' : '切换到深色主题'"
            @click="toggleTheme"
          >
            <svg v-if="theme === 'light'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <path d="M20.5 14.2A8.5 8.5 0 0 1 9.8 3.5a8.5 8.5 0 1 0 10.7 10.7z" />
            </svg>
            <svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <circle cx="12" cy="12" r="4" />
              <path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M18.7 5.3l-1.4 1.4M6.7 17.3l-1.4 1.4" />
            </svg>
          </button>
        </div>
      </header>

      <n-layout-content class="content" :native-scrollbar="false">
        <n-message-provider>
          <n-dialog-provider>
            <main class="content-inner">
              <RouterView v-slot="{ Component }">
                <Transition name="page-fade" mode="out-in">
                  <component :is="Component" />
                </Transition>
              </RouterView>
            </main>
          </n-dialog-provider>
        </n-message-provider>
      </n-layout-content>
    </n-layout>

    <n-drawer
      v-if="isMobile"
      id="mobile-nav-drawer"
      :show="drawerOpen"
      display-directive="if"
      placement="left"
      width="100%"
      :trap-focus="true"
      :auto-focus="true"
      :close-on-esc="true"
      :show-mask="true"
      :block-scroll="true"
      @update:show="handleDrawerUpdate"
    >
      <n-drawer-content
        title="导航菜单"
        :closable="true"
        native-scrollbar
        role="dialog"
        aria-modal="true"
        aria-label="导航菜单"
      >
        <nav class="nav drawer-nav" aria-label="主导航">
          <router-link
            v-for="item in navItems"
            :key="item.key"
            :to="{ name: item.key }"
            class="nav-item"
            :class="{ 'is-active': activeKey === item.key }"
            :aria-current="activeKey === item.key ? 'page' : undefined"
            @click="closeDrawerAfterNav"
            @keydown.space.prevent="navigate(item.key); closeDrawerAfterNav()"
          >
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <path v-for="d in item.paths" :key="d" :d="d" />
            </svg>
            <span>{{ item.label }}</span>
          </router-link>
        </nav>
        <div class="drawer-bottom">
          <button
            class="theme-switch"
            type="button"
            role="switch"
            :aria-checked="theme === 'dark'"
            aria-label="切换深浅主题"
            :title="theme === 'dark' ? '切换到浅色主题' : '切换到深色主题'"
            @click="toggleTheme"
          >
            <svg v-if="theme === 'light'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <path d="M20.5 14.2A8.5 8.5 0 0 1 9.8 3.5a8.5 8.5 0 1 0 10.7 10.7z" />
            </svg>
            <svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <circle cx="12" cy="12" r="4" />
              <path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M18.7 5.3l-1.4 1.4M6.7 17.3l-1.4 1.4" />
            </svg>
            <span>{{ theme === 'dark' ? '深色' : '浅色' }}</span>
          </button>
        </div>
      </n-drawer-content>
    </n-drawer>

    <AgentAssistant />
  </n-config-provider>
</template>

<style scoped>
.app-shell {
  min-height: 100vh;
  background: var(--canvas);
}

/* 侧栏 position:fixed 钉死在视口，需要内容整体右移避开 */
.app-shell--with-sidebar {
  margin-left: 220px;
  transition: margin-left var(--dur-base) var(--ease);
}
.app-shell--sidebar-collapsed {
  margin-left: 64px;
}

.sidebar {
  position: fixed;
  top: 0;
  left: 0;
  z-index: 100;
  width: 220px;
  height: 100vh;
  display: flex;
  flex-direction: column;
  padding: 0 var(--space-2);
  background: var(--surface);
  overflow-y: auto;
  transition: width var(--dur-base) var(--ease);
}

.sidebar--collapsed {
  width: 64px;
  padding: 0;
}

.brand {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  height: var(--topbar-h);
  padding: 0 var(--space-2);
  margin-bottom: var(--space-2);
}

.brand--collapsed {
  flex-direction: column;
  justify-content: center;
  height: auto;
  min-height: var(--topbar-h);
  padding: var(--space-2) 0;
  gap: var(--space-1);
}

.nav-collapse-btn {
  flex: none;
  width: 28px;
  height: 28px;
  display: grid;
  place-items: center;
  border: 0;
  border-radius: 8px;
  background: transparent;
  color: var(--text-tertiary);
  cursor: pointer;
}

.nav-collapse-btn:hover {
  background: var(--brand-soft);
  color: var(--text-primary);
}

.nav-collapse-btn svg {
  width: 16px;
  height: 16px;
}

.brand-mark {
  display: grid;
  place-items: center;
  flex: none;
  width: 36px;
  height: 36px;
  border-radius: var(--radius-card);
  color: var(--brand-on);
  background: var(--brand);
  box-shadow: var(--shadow-1);
}

.brand-mark svg {
  width: 20px;
  height: 20px;
}

.brand-text {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-width: 0;
  white-space: nowrap;
}

.brand-text strong {
  font-size: var(--fs-h3);
  font-weight: var(--fw-h3);
  line-height: var(--lh-h3);
  color: var(--text-primary);
}

.brand-text span {
  font-size: var(--fs-caption);
  line-height: var(--lh-caption);
  color: var(--text-tertiary);
}

/* 导航：原生 a 可 Tab / Enter，Space 由 @keydown 补齐；焦点顺序在内容与主题开关之前 */
.nav {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: var(--space-1);
  padding: var(--space-2) 0;
}
.nav--collapsed { align-items: center; }

.nav-item {
  position: relative;
  display: flex;
  align-items: center;
  gap: var(--space-3);
  min-height: 52px;
  padding: 0 var(--space-3);
  border-radius: var(--radius-control);
  color: var(--text-secondary);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
  text-decoration: none;
  transition: background-color var(--dur-fast) var(--ease), color var(--dur-fast) var(--ease);
}
.nav-item:hover {
  background: var(--surface-hover);
  color: var(--text-primary);
}
.nav-item.is-active {
  background: var(--brand-soft);
  color: var(--brand-text);
  font-weight: var(--fw-h3);
}
.nav-item.is-active::before {
  content: '';
  position: absolute;
  left: 0;
  top: var(--space-2);
  bottom: var(--space-2);
  width: 2px;
  border-radius: var(--radius-pill);
  background: var(--brand);
}
.nav-item:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}
.nav-item svg {
  flex: none;
  width: 16px;
  height: 16px;
}
.nav-item--collapsed {
  justify-content: center;
  width: 48px;
  padding: 0;
}

.sidebar-bottom {
  margin-top: auto;
  padding: var(--space-2);
}
.sidebar-bottom--collapsed {
  display: flex;
  justify-content: center;
}

.theme-switch {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: var(--space-2);
  height: 32px;
  padding: 0 var(--space-3);
  border: 1px solid var(--border-control);
  border-radius: var(--radius-pill);
  background: var(--surface);
  color: var(--text-secondary);
  font-size: var(--fs-caption);
  font-weight: var(--fw-caption);
  line-height: var(--lh-caption);
  white-space: nowrap;
  cursor: pointer;
  transition: background-color var(--dur-fast) var(--ease), border-color var(--dur-fast) var(--ease), color var(--dur-fast) var(--ease);
}
.theme-switch:hover {
  background: var(--surface-hover);
  border-color: var(--border-strong);
  color: var(--text-primary);
}
.theme-switch svg {
  flex: none;
  width: 16px;
  height: 16px;
}
.sidebar-bottom--collapsed .theme-switch {
  width: 32px;
  padding: 0;
}

.sidebar-foot {
  margin-top: var(--space-2);
  padding: var(--space-3) var(--space-2) var(--space-4);
  border-top: 1px solid var(--border-subtle);
  color: var(--text-tertiary);
  font-size: var(--fs-caption);
  line-height: var(--lh-caption);
}

/* xs 顶栏：侧栏 v-if 隐藏后由这里承担唯一分界 */
.mobile-topbar {
  position: sticky;
  top: 0;
  z-index: 10;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
  height: var(--topbar-h);
  padding: 0 var(--content-pad);
  border-bottom: 1px solid var(--border);
  background: var(--surface);
}
.mobile-topbar .brand {
  height: auto;
  margin: 0;
  padding: 0;
  min-width: 0;
}
.mobile-actions {
  display: flex;
  flex: none;
  align-items: center;
  gap: var(--space-2);
}
.menu-toggle {
  display: grid;
  place-items: center;
  width: 44px;
  height: 44px;
  padding: 0;
  border: 0;
  border-radius: var(--radius-control);
  background: transparent;
  color: var(--text-primary);
  cursor: pointer;
  transition: background-color var(--dur-fast) var(--ease);
}
.menu-toggle:hover { background: var(--surface-hover); }
.menu-toggle svg { width: 20px; height: 20px; }

.drawer-nav {
  flex: none;
  margin-bottom: var(--space-4);
}
.drawer-bottom {
  margin-top: var(--space-6);
  padding-top: var(--space-4);
  border-top: 1px solid var(--border-subtle);
}

.content {
  min-width: 0;
  background: var(--canvas);
}

.content-inner {
  max-width: calc(var(--content-max) + var(--content-pad) * 2);
  margin: 0 auto;
  padding: var(--content-pad);
}
</style>
