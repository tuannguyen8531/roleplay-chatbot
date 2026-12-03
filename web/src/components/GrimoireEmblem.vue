<script setup lang="ts">
import emblemSvg from '@/assets/grimoire-emblem.svg?raw'

withDefaults(
  defineProps<{
    size?: number
    spinRing?: boolean
  }>(),
  {
    size: 28,
    spinRing: false,
  },
)
</script>

<template>
  <span
    class="grimoire-emblem inline-flex shrink-0 select-none items-center justify-center"
    :class="spinRing ? 'grimoire-emblem-spin' : ''"
    :style="{ width: `${size}px`, height: `${size}px` }"
    aria-hidden="true"
    v-html="emblemSvg"
  />
</template>

<style scoped>
.grimoire-emblem :deep(svg) {
  display: block;
  width: 100%;
  height: 100%;
  overflow: visible;
}

.grimoire-emblem-spin :deep(.arcana-ring) {
  transform-origin: 60px 60px;
  animation: astral-spin 28s linear infinite;
}
</style>
