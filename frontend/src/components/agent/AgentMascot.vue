<script setup lang="ts">
/** 学习助手吉祥物「星环球」：轨道球 + 星光，纯 SVG + CSS 动效。
    主体用 currentColor，悬浮按钮（深色底）自动反白，面板内（浅色底）用主题品牌色。 */
withDefaults(defineProps<{
  size?: number | string
  animated?: boolean
}>(), {
  size: 40,
  animated: true,
})
</script>

<template>
  <svg
    class="mascot"
    :class="{ 'mascot--animated': animated }"
    :width="size"
    :height="size"
    viewBox="0 0 64 64"
    fill="none"
    aria-hidden="true"
    focusable="false"
  >
    <g class="mascot-orbit">
      <ellipse
        cx="32" cy="32" rx="28" ry="10"
        fill="none" stroke="currentColor" stroke-width="2"
        transform="rotate(-28 32 32)"
      />
      <ellipse
        cx="32" cy="32" rx="28" ry="10"
        fill="none" stroke="currentColor" stroke-width="1.2" opacity="0.4"
        transform="rotate(28 32 32)"
      />
      <circle cx="60" cy="32" r="2.2" fill="var(--warning)" transform="rotate(-28 32 32)" />
      <circle cx="4" cy="32" r="1.6" fill="var(--warning)" opacity="0.75" transform="rotate(28 32 32)" />
    </g>
    <g class="mascot-core">
      <circle cx="32" cy="32" r="13" fill="currentColor" />
      <circle cx="28" cy="28" r="3.2" fill="var(--surface)" opacity="0.4" />
    </g>
    <path
      class="mascot-spark"
      d="M50 8l1.6 4.4L56 14l-4.4 1.6L50 20l-1.6-4.4L44 14l4.4-1.6z"
      fill="var(--warning)"
    />
    <circle class="mascot-spark-small" cx="11" cy="50" r="1.6" fill="var(--warning)" opacity="0.8" />
  </svg>
</template>

<style scoped>
.mascot {
  display: block;
  flex: none;
  overflow: visible;
}

.mascot-orbit,
.mascot-core {
  transform-origin: 32px 32px;
}

.mascot-spark {
  transform-origin: 50px 14px;
}

.mascot-spark-small {
  transform-origin: 11px 50px;
}

.mascot--animated .mascot-orbit {
  animation: orbit-spin 14s linear infinite;
}

.mascot--animated .mascot-core {
  animation: core-breathe 4s ease-in-out infinite;
}

.mascot--animated .mascot-spark {
  animation: spark-twinkle 2.6s ease-in-out infinite;
}

.mascot--animated .mascot-spark-small {
  animation: spark-twinkle 3.4s ease-in-out 0.7s infinite;
}

@keyframes orbit-spin {
  to { transform: rotate(360deg); }
}

@keyframes core-breathe {
  0%, 100% { transform: scale(1); }
  50% { transform: scale(1.06); }
}

@keyframes spark-twinkle {
  0%, 100% { opacity: 0.3; transform: scale(0.7); }
  50% { opacity: 1; transform: scale(1.1); }
}

@media (prefers-reduced-motion: reduce) {
  .mascot--animated .mascot-orbit,
  .mascot--animated .mascot-core,
  .mascot--animated .mascot-spark,
  .mascot--animated .mascot-spark-small {
    animation: none;
  }
}
</style>
