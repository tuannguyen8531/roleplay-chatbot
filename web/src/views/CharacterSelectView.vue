<script setup lang="ts">
import { computed } from 'vue'
import { AlertCircle, Loader2, Menu, RefreshCw } from '@lucide/vue'
import CharacterCard from '@/components/CharacterCard.vue'
import type { CharacterDetail, CharacterSummary, ThreadResponse } from '@/api/types'

const props = defineProps<{
  characters: CharacterSummary[]
  characterDetails: Record<string, CharacterDetail>
  threads: ThreadResponse[]
  loading: boolean
  busy: boolean
  error: string | null
}>()

const emit = defineEmits<{
  start: [slug: string]
  resume: [threadId: string]
  loadDetail: [slug: string]
  retry: []
  openSidebar: []
}>()

const latestThreadBySlug = computed(() => {
  const map: Record<string, ThreadResponse> = {}
  for (const thread of props.threads) {
    if (!map[thread.character_slug]) {
      map[thread.character_slug] = thread
    }
  }
  return map
})
</script>

<template>
  <main class="flex min-w-0 flex-1 flex-col overflow-y-auto">
    <!-- Mobile top bar -->
    <header class="sticky top-0 z-10 flex items-center gap-3 border-b border-border bg-base/90 px-4 py-3 backdrop-blur lg:hidden">
      <button
        type="button"
        class="inline-flex h-10 w-10 items-center justify-center rounded-xl border border-border bg-surface text-fg-primary"
        aria-label="Open conversations sidebar"
        @click="emit('openSidebar')"
      >
        <Menu :size="18" />
      </button>
      <h1 class="font-serif text-base font-semibold text-fg-primary">Choose a Character</h1>
    </header>

    <div class="mx-auto w-full max-w-5xl px-4 py-8 sm:px-6 lg:px-10 lg:py-12">
      <div class="mb-8">
        <p class="text-xs font-semibold uppercase tracking-widest text-accent">Story Studio</p>
        <h1 class="mt-1.5 font-serif text-2xl font-semibold text-fg-primary sm:text-3xl">
          Who would you like to meet today?
        </h1>
        <p class="mt-2 max-w-2xl text-sm leading-relaxed text-fg-secondary">
          Select a character to open a new thread, or resume where your previous conversation left off.
        </p>
      </div>

      <!-- Error state -->
      <div
        v-if="error"
        role="alert"
        class="mb-6 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-danger/30 bg-danger-subtle px-4 py-3 text-sm text-danger"
      >
        <div class="flex items-center gap-2.5">
          <AlertCircle :size="18" class="shrink-0" />
          <span>{{ error }}</span>
        </div>
        <button
          type="button"
          class="inline-flex items-center gap-1.5 rounded-lg border border-danger/30 px-3 py-1.5 text-xs font-medium hover:bg-danger/10"
          @click="emit('retry')"
        >
          <RefreshCw :size="14" />
          <span>Retry</span>
        </button>
      </div>

      <!-- Loading state -->
      <div
        v-if="loading"
        class="flex items-center justify-center gap-2.5 rounded-2xl border border-border bg-surface py-16 text-sm text-fg-muted"
      >
        <Loader2 :size="18" class="animate-spin text-accent" />
        <span>Loading characters…</span>
      </div>

      <!-- Empty state -->
      <div
        v-else-if="characters.length === 0"
        class="rounded-2xl border border-dashed border-border bg-surface py-16 text-center text-sm text-fg-muted"
      >
        No characters available. Make sure the FastAPI server is running (<code class="font-mono">uv run serve</code>).
      </div>

      <!-- Character grid -->
      <div v-else class="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
        <CharacterCard
          v-for="character in characters"
          :key="character.slug"
          :character="character"
          :detail="characterDetails[character.slug]"
          :latest-thread="latestThreadBySlug[character.slug]"
          :busy="busy"
          @start="emit('start', $event)"
          @resume="emit('resume', $event)"
          @load-detail="emit('loadDetail', $event)"
        />
      </div>
    </div>
  </main>
</template>
