<script setup lang="ts">
import { computed } from 'vue'
import { formatArcanaLabel, getCharacterArcana } from '@/api/arcana'
import ArcanaSigil from '@/components/ArcanaSigil.vue'
import type { CharacterDetail, CharacterSummary } from '@/api/types'

const props = defineProps<{
  character: CharacterSummary
  detail?: CharacterDetail
  selected: boolean
  hasActiveTale: boolean
}>()

const emit = defineEmits<{
  select: [slug: string]
}>()

const arcana = computed(() => getCharacterArcana(props.character.slug))
const leadTrait = computed(() => props.detail?.traits[0] ?? null)
</script>

<template>
  <button
    type="button"
    class="group relative flex flex-col items-center gap-2 overflow-hidden rounded-2xl border px-3 py-4 text-center transition-all duration-200 hover:-translate-y-1"
    :class="selected ? '-translate-y-0.5 shadow-lg' : ''"
    :style="{
      borderColor: selected ? arcana.color : `color-mix(in srgb, ${arcana.color} 38%, transparent)`,
      backgroundImage: selected
        ? `linear-gradient(175deg, ${arcana.soft} 0%, color-mix(in srgb, ${arcana.color} 10%, var(--c-surface)) 58%, var(--c-surface) 100%)`
        : `linear-gradient(175deg, color-mix(in srgb, ${arcana.color} 16%, var(--c-surface)) 0%, var(--c-surface) 64%)`,
      boxShadow: selected
        ? `0 14px 30px -14px ${arcana.color}, inset 0 1px 0 color-mix(in srgb, ${arcana.color} 45%, transparent)`
        : `0 6px 18px -14px ${arcana.color}`,
    }"
    :aria-pressed="selected"
    @click="emit('select', character.slug)"
  >
    <!-- Top color aura crest bar -->
    <span
      class="pointer-events-none absolute inset-x-0 top-0 h-[3px] transition-opacity"
      :style="{
        background: `linear-gradient(90deg, transparent, ${arcana.color}, transparent)`,
        opacity: selected ? 1 : 0.65,
      }"
      aria-hidden="true"
    />

    <!-- Corner star ornament -->
    <span
      class="pointer-events-none absolute left-2.5 top-2.5 text-[9px] opacity-85"
      :style="{ color: arcana.color }"
      aria-hidden="true"
    >
      ✦
    </span>

    <!-- Active chronicle indicator -->
    <span
      v-if="hasActiveTale"
      class="absolute right-2.5 top-3 h-2 w-2 rounded-full"
      :style="{ backgroundColor: arcana.color, boxShadow: `0 0 0 3px ${arcana.soft}` }"
      title="Tale in progress"
      aria-label="Tale in progress"
    />

    <!-- Arcana Tarot Medallion -->
    <div
      class="mt-1 flex h-16 w-16 items-center justify-center rounded-full border-[1.5px] p-1 transition-transform duration-200 group-hover:scale-105"
      :style="{
        borderColor: arcana.color,
        color: arcana.color,
        background: `radial-gradient(circle at 30% 25%, ${arcana.soft}, transparent 78%)`,
        boxShadow: selected ? `0 0 0 4px ${arcana.soft}` : `0 0 0 2px ${arcana.soft}`,
      }"
      :title="formatArcanaLabel(arcana)"
    >
      <ArcanaSigil :symbol="arcana.symbol" :size="54" />
    </div>

    <p class="mt-0.5 w-full truncate font-display text-sm font-bold tracking-wide text-fg-primary">
      {{ character.name }}
    </p>

    <p class="w-full truncate font-serif text-[11px] italic text-fg-muted">
      {{ arcana.title }}
    </p>

    <span
      v-if="leadTrait"
      class="mt-0.5 max-w-full truncate rounded-full border px-2.5 py-0.5 text-[10px] font-semibold"
      :style="{
        backgroundColor: arcana.soft,
        borderColor: `color-mix(in srgb, ${arcana.color} 32%, transparent)`,
        color: arcana.color,
      }"
    >
      {{ leadTrait }}
    </span>
  </button>
</template>
