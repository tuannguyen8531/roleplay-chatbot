<script setup lang="ts">
import { computed } from 'vue'
import { isUserRole, parseRoleplayProse } from '@/api/format'
import type { ChatMessage } from '@/api/types'

const props = defineProps<{
  message: ChatMessage
  characterName: string
  isGreeting?: boolean
}>()

const fromUser = computed(() => isUserRole(props.message.role))
const paragraphs = computed(() => parseRoleplayProse(props.message.content))
const initial = computed(() => props.characterName.trim().charAt(0).toUpperCase() || '?')
</script>

<template>
  <!-- User message -->
  <div v-if="fromUser" class="flex justify-end">
    <div
      class="max-w-[85%] rounded-2xl rounded-br-md bg-accent px-4 py-3 text-sm leading-relaxed text-on-accent sm:max-w-[75%]"
    >
      <p class="whitespace-pre-wrap">{{ message.content }}</p>
    </div>
  </div>

  <!-- Character message / greeting -->
  <div v-else class="flex items-start gap-3">
    <div
      class="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-accent-subtle font-serif text-sm font-semibold text-accent"
      aria-hidden="true"
    >
      {{ initial }}
    </div>

    <div
      class="min-w-0 max-w-[88%] rounded-2xl rounded-tl-md border px-4 py-3.5 sm:max-w-[82%]"
      :class="isGreeting ? 'border-border bg-elevated/70' : 'border-border bg-surface'"
    >
      <div class="mb-1.5 flex items-center gap-2">
        <span class="font-serif text-sm font-semibold text-fg-primary">{{ characterName }}</span>
        <span
          v-if="isGreeting"
          class="rounded-full bg-accent-subtle px-2 py-0.5 text-[11px] font-medium text-accent"
        >
          Opening
        </span>
      </div>

      <div class="space-y-3 font-serif text-[15.5px] leading-7 text-fg-primary">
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
