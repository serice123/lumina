import { computed, ref, type ComputedRef, type Ref } from 'vue'
import { darkTheme, type GlobalThemeOverrides } from 'naive-ui'
import type { ThemeMode } from '../composables/useTheme'

/**
 * Naive UI 主题适配：CSS 变量是唯一真值源。
 * 不在 TS 里复制任何 HEX；每次主题翻转，computed 依赖 theme 重新求值，
 * 此时 useTheme 已先把 data-theme 落到 <html>，getComputedStyle 读到的就是新主题的值。
 */
function cssVar(name: string): string {
  if (typeof window === 'undefined') return ''
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim()
}

type VarMap = Record<string, string>

/** 读空的变量不写入 overrides：避免首屏样式表未注入时把空串传给 Naive UI */
function pick(mapping: VarMap): VarMap {
  const result: VarMap = {}
  for (const key in mapping) {
    const value = cssVar(mapping[key] ?? '')
    if (value) result[key] = value
  }
  return result
}

/* 样式表就绪后由布局调用 refresh() 触发一次重算（dev 下 CSS 是 JS 注入的） */
const styleVersion = ref(0)

export function naiveTheme(theme: Ref<ThemeMode>, dark: typeof darkTheme = darkTheme) {
  const isDark: ComputedRef<boolean> = computed(() => theme.value === 'dark')

  const naiveUiTheme: ComputedRef<typeof darkTheme | null> = computed(() =>
    isDark.value ? dark : null,
  )

  const themeOverrides: ComputedRef<GlobalThemeOverrides> = computed(() => {
    // 必须在 computed 内建立依赖：主题翻转 / 样式表就绪时都会重新读取。
    void isDark.value
    void styleVersion.value

    const space4 = cssVar('--space-4')

    return {
      common: {
        // 基础色 / 主色 / 语义色
        ...pick({
          baseColor: '--surface',
          primaryColor: '--brand',
          primaryColorHover: '--brand-hover',
          primaryColorPressed: '--brand-pressed',
          primaryColorSuppl: '--brand',
          infoColor: '--info',
          infoColorHover: '--info',
          infoColorPressed: '--info',
          infoColorSuppl: '--info',
          successColor: '--success',
          successColorHover: '--success',
          successColorPressed: '--success',
          successColorSuppl: '--success',
          warningColor: '--warning',
          warningColorHover: '--warning',
          warningColorPressed: '--warning',
          warningColorSuppl: '--warning',
          errorColor: '--danger',
          errorColorHover: '--danger',
          errorColorPressed: '--danger',
          errorColorSuppl: '--danger',
          // 文字 / 禁用 / 占位
          textColorBase: '--text-primary',
          textColor1: '--text-primary',
          textColor2: '--text-secondary',
          textColor3: '--text-tertiary',
          textColorDisabled: '--text-disabled',
          placeholderColor: '--text-tertiary',
          placeholderColorDisabled: '--text-disabled',
          iconColor: '--text-tertiary',
          iconColorHover: '--text-secondary',
          iconColorPressed: '--text-primary',
          iconColorDisabled: '--text-disabled',
          // 边框 / 分隔 / 滚动条
          borderColor: '--border',
          dividerColor: '--border-subtle',
          scrollbarColor: '--scrollbar-thumb',
          scrollbarColorHover: '--border-strong',
          // 表面：与 L1 / L2 / L3、浮层、输入一致
          bodyColor: '--canvas',
          cardColor: '--surface',
          tableColor: '--surface',
          tableHeaderColor: '--surface',
          tableColorHover: '--surface-sunken',
          tableColorStriped: '--surface',
          popoverColor: '--surface-raised',
          modalColor: '--surface-raised',
          inputColor: '--surface',
          inputColorDisabled: '--surface-sunken',
          tagColor: '--surface-sunken',
          codeColor: '--surface-sunken',
          tabColor: '--surface',
          actionColor: '--surface',
          hoverColor: '--surface-hover',
          pressedColor: '--surface-hover',
          buttonColor2: '--surface',
          buttonColor2Hover: '--surface-hover',
          buttonColor2Pressed: '--surface-hover',
          // 阴影 / 排版 / 动效 / 圆角（只保留 8 / 12 / 16 / 999）
          boxShadow1: '--shadow-1',
          boxShadow2: '--shadow-2',
          boxShadow3: '--shadow-3',
          fontFamily: '--font-sans',
          fontFamilyMono: '--font-mono',
          fontWeightStrong: '--fw-h3',
          cubicBezierEaseInOut: '--ease',
          cubicBezierEaseOut: '--ease-out',
          cubicBezierEaseIn: '--ease-in',
          borderRadius: '--radius-control',
          borderRadiusSmall: '--radius-control',
          fontSize: '--fs-body',
          fontSizeMedium: '--fs-body',
          fontSizeSmall: '--fs-body-sm',
          fontSizeTiny: '--fs-caption',
          fontSizeMini: '--fs-caption',
          fontSizeLarge: '--fs-h3',
          fontSizeHuge: '--fs-h2',
          lineHeight: '--lh-body',
        }),
        // 几何常量：规范 3.3 定义，非颜色值
        heightMedium: '36px',
        heightSmall: '32px',
        heightLarge: '40px',
      },
      Button: {
        ...pick({
          colorPrimary: '--brand',
          colorHoverPrimary: '--brand-hover',
          colorPressedPrimary: '--brand-pressed',
          colorFocusPrimary: '--brand',
          textColorPrimary: '--brand-on',
          borderPrimary: '--brand',
          borderHoverPrimary: '--brand-hover',
          borderPressedPrimary: '--brand-pressed',
          borderRadiusMedium: '--radius-control',
          borderRadiusSmall: '--radius-control',
          borderRadiusLarge: '--radius-control',
          fontSizeMedium: '--fs-body',
        }),
        ...(space4 ? { paddingMedium: `0 ${space4}` } : {}),
        heightMedium: '36px',
        heightSmall: '32px',
      },
      Card: {
        ...pick({
          color: '--surface',
          borderColor: '--border-subtle',
          borderRadius: '--radius-card',
          paddingMedium: '--space-4',
          titleFontWeight: '--fw-h3',
        }),
        boxShadow: 'none',
      },
      DataTable: {
        ...pick({
          borderRadius: '--radius-card',
          borderColor: '--border-subtle',
          thColor: '--surface',
          thTextColor: '--text-tertiary',
          tdColorHover: '--surface-sunken',
          tdTextColor: '--text-primary',
        }),
        thFontWeight: '600',
      },
      Menu: {
        ...pick({
          borderRadius: '--radius-control',
          fontSize: '--fs-body',
          itemColorHover: '--surface-hover',
          itemColorActive: '--brand-soft',
          itemColorActiveHover: '--brand-soft',
          itemTextColor: '--text-secondary',
          itemTextColorHover: '--text-primary',
          itemTextColorActive: '--brand-text',
          itemTextColorActiveHover: '--brand-text',
          itemIconColor: '--text-tertiary',
          itemIconColorHover: '--text-secondary',
          itemIconColorActive: '--brand-text',
          itemIconColorActiveHover: '--brand-text',
        }),
        itemHeight: '52px',
      },
      Layout: pick({
        siderColor: '--surface',
        siderBorderColor: '--border',
      }),
      Tag: {
        ...pick({
          borderRadius: '--radius-pill',
          fontSizeMedium: '--fs-caption',
        }),
      },
    } as GlobalThemeOverrides
  })

  function refresh(): void {
    styleVersion.value += 1
  }

  return { theme: naiveUiTheme, themeOverrides, refresh }
}
