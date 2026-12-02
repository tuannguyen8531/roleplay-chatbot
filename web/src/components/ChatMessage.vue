<script setup lang="ts">
import { computed } from 'vue'
import { getCharacterArcana } from '@/api/arcana'
import { isUserRole, parseRoleplayProse } from '@/api/format'
import ArcanaSigil from '@/components/ArcanaSigil.vue'
import type { ChatMessage } from '@/api/types'

const props = defineProps<{
  message: ChatMessage
  characterName: string
  characterSlug: string
  isGreeting?: boolean
}>()

const fromUser = computed(() => isUserRole(props.message.role))
const paragraphs = computed(() => parseRoleplayProse(props.message.content))
const arcana = computed(() => getCharacterArcana(props.characterSlug))
</script>

<template>
  <!-- Traveler (User) styled Grimoire card mirroring the Visual Novel stage -->
  <div v-if="fromUser" class="mt-3.5 flex justify-end">
    <div
      class="relative max-w-[86%] rounded-2xl rounded-tr-sm border border-accent/45 px-5 pb-3.5 pt-5 shadow-md sm:max-w-[76%]"
      style="background-image: linear-gradient(135deg, var(--c-accent-subtle), var(--c-elevated) 82%)"
    >
      <!-- Subtle gold filigree glints -->
      <span class="pointer-events-none absolute bottom-2 left-2 h-3 w-3 rounded-bl-sm border-b border-l border-accent/55" aria-hidden="true" />

      <!-- Mirrored top-right Traveler crest -->
      <div
        class="absolute -top-3 right-4 inline-flex items-center gap-1 rounded-full border border-accent/60 bg-surface px-3 py-0.5 font-display text-[10.5px] font-bold tracking-[0.12em] text-accent uppercase shadow-xs"
      >
        <span aria-hidden="true">✦</span>
        <span>You</span>
      </div>

      <div class="space-y-2.5 text-[14.5px] leading-relaxed text-fg-primary">
        <p v-for="(segments, pIdx) in paragraphs" :key="pIdx" class="whitespace-pre-line">
          <template v-for="(seg, sIdx) in segments" :key="sIdx">
            <em v-if="seg.italic" class="font-serif text-fg-secondary">{{ seg.text }}</em>
            <span v-else>{{ seg.text }}</span>
          </template>
        </p>
      </div>
    </div>
  </div>

  <!-- Companion Visual Novel dialogue box (stream-safe floating nameplate + aura styling) -->
  <div v-else class="mt-3.5 flex justify-start">
    <div
      class="relative w-full max-w-[92%] rounded-2xl rounded-tl-sm border px-5 pb-4 pt-6 shadow-md sm:max-w-[88%]"
      :style="{
        borderColor: isGreeting ? arcana.color : `color-mix(in srgb, ${arcana.color} 42%, var(--c-border))`,
        backgroundImage: isGreeting
          ? `linear-gradient(140deg, ${arcana.soft} 0%, var(--c-elevated) 72%)`
          : `linear-gradient(140deg, color-mix(in srgb, ${arcana.color} 11%, var(--c-base-deep)) 0%, var(--c-base-deep) 68%)`,
        boxShadow: `0 10px 26px -18px ${arcana.color}`,
      }"
    >
      <!-- Mirrored bottom-right filigree corner glint -->
      <span
        class="pointer-events-none absolute bottom-2 right-2 h-3 w-3 rounded-br-sm border-b border-r opacity-65"
        :style="{ borderColor: arcana.color }"
        aria-hidden="true"
      />

      <!-- Floating Speaker Nameplate perched on top border -->
      <div
        class="absolute -top-3.5 left-4 inline-flex items-center gap-1.5 rounded-full border border-border py-1 pl-2.5 pr-3.5 font-display text-[11.5px] font-bold tracking-wider shadow-sm"
        :style="{
          backgroundColor: arcana.color,
          color: 'var(--c-on-accent)',
        }"
      >
        <ArcanaSigil :symbol="arcana.symbol" :size="16" variant="badge" />
        <span>{{ characterName }}</span>
      </div>

      <div class="space-y-3 font-serif text-[15.5px] leading-[1.78] text-fg-primary">
        <p v-for="(segments, pIdx) in paragraphs" :key="pIdx" class="whitespace-pre-line">
          <template v-for="(seg, sIdx) in segments" :key="sIdx">
            <em v-if="seg.italic" class="text-fg-secondary">{{ seg.text }}</em>
            <span v-else>{{ seg.text }}</span>
          </template>
        </p>
      </div>
    </div>
  </div>
</template>
