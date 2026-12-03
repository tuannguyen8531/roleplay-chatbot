<script setup lang="ts">
import { computed } from 'vue'
import { type ArcanaSymbol, formatArcanaLabel, getArcanaMeta } from '@/api/arcana'

const props = withDefaults(
  defineProps<{
    symbol: ArcanaSymbol
    size?: number
    variant?: 'avatar' | 'badge'
    spinRing?: boolean
  }>(),
  {
    size: 48,
    variant: 'avatar',
    spinRing: false,
  },
)

const meta = computed(() => getArcanaMeta(props.symbol))
const label = computed(() => formatArcanaLabel(meta.value))
</script>

<template>
  <span
    class="arcana-sigil inline-flex shrink-0 select-none items-center justify-center"
    :class="[
      variant === 'badge' ? 'arcana-sigil-badge' : '',
      spinRing ? 'arcana-sigil-spin' : '',
    ]"
    :style="{ width: `${size}px`, height: `${size}px` }"
    :title="label"
    :aria-label="label"
    role="img"
    v-html="meta.svg"
  />
</template>

<style scoped>
.arcana-sigil :deep(svg) {
  display: block;
  width: 100%;
  height: 100%;
  overflow: visible;
}

.arcana-sigil-badge :deep(.arcana-ring) {
  display: none;
}

.arcana-sigil-badge :deep(.arcana-glyph) {
  transform: scale(1.42);
  transform-origin: 60px 60px;
}

.arcana-sigil-spin :deep(.arcana-ring) {
  transform-origin: 60px 60px;
  animation: astral-spin 55s linear infinite;
}
</style>
