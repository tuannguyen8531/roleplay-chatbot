<script setup lang="ts">
import { onBeforeUnmount, ref, watch } from 'vue'
import { Loader2, X } from '@lucide/vue'
import { getCharacterArcana } from '@/api/arcana'
import { formatRelativeTime } from '@/api/format'
import GrimoireIcon from '@/components/GrimoireIcon.vue'
import type { HealthResponse, ThreadResponse } from '@/api/types'

const props = defineProps<{
  threads: ThreadResponse[]
  activeThreadId: string | null
  deletingThreadId: string | null
  health: HealthResponse | null
  loading: boolean
}>()

const emit = defineEmits<{
  selectThread: [threadId: string]
  deleteThread: [threadId: string]
  showCharacters: []
  close: []
}>()

const confirmingId = ref<string | null>(null)
const vanishingId = ref<string | null>(null)
let vanishTimer: number | null = null

function clearVanishTimer() {
  if (vanishTimer !== null) {
    window.clearTimeout(vanishTimer)
    vanishTimer = null
  }
}

watch(
  () => props.threads,
  (nextThreads) => {
    if (vanishingId.value && !nextThreads.some((t) => t.thread_id === vanishingId.value)) {
      vanishingId.value = null
    }
  },
)

watch(
  () => props.deletingThreadId,
  (nextDeleting, prevDeleting) => {
    if (prevDeleting && !nextDeleting && vanishingId.value === prevDeleting) {
      vanishingId.value = null
    }
  },
)

onBeforeUnmount(() => {
  clearVanishTimer()
})

function confirmDelete(threadId: string) {
  if (vanishingId.value === threadId) return
  confirmingId.value = null
  vanishingId.value = threadId
  clearVanishTimer()
  vanishTimer = window.setTimeout(() => {
    vanishTimer = null
    emit('deleteThread', threadId)
  }, 560)
}

function statusMessage(health: HealthResponse | null): string {
  if (!health) return 'The realm is currently unreachable.'
  return health.archive === 'ok'
    ? "The Grimoire's memories are awake."
    : 'Memories rest quietly.'
}
</script>

<template>
  <aside class="flex h-full w-80 max-w-[86vw] flex-col border-r border-border bg-surface shadow-2xl">
    <!-- Header -->
    <div class="flex items-center justify-between border-b border-border-soft px-5 py-4">
      <div class="flex items-center gap-2 font-display text-sm font-bold tracking-[0.14em] text-accent uppercase">
        <GrimoireIcon name="chronicles" :size="16" />
        <span>Chronicles</span>
      </div>
      <button
        type="button"
        class="inline-flex h-8 w-8 items-center justify-center rounded-full border border-border-soft text-fg-muted transition-colors hover:border-accent hover:text-fg-primary"
        aria-label="Close chronicles"
        @click="emit('close')"
      >
        <X :size="15" />
      </button>
    </div>

    <!-- Thread list -->
    <div class="flex-1 overflow-x-hidden overflow-y-auto px-3.5 py-4">
      <div v-if="loading" class="flex items-center gap-2 px-2 py-6 text-xs text-fg-muted">
        <Loader2 :size="14" class="animate-spin text-accent" />
        <span class="font-serif italic">Opening the chronicles…</span>
      </div>

      <p
        v-else-if="threads.length === 0"
        class="rounded-2xl border border-dashed border-border-soft px-4 py-8 text-center font-serif text-xs italic leading-relaxed text-fg-muted"
      >
        No chronicles inscribed yet. Choose a companion to begin your first tale.
      </p>

      <ul v-else class="flex flex-col" role="list">
        <li
          v-for="thread in threads"
          :key="thread.thread_id"
          class="group relative mb-2 flex items-center overflow-hidden rounded-xl border transition-colors duration-150 last:mb-0"
          :class="[
            thread.thread_id === activeThreadId
              ? 'border-accent bg-elevated text-fg-primary'
              : 'border-border-soft bg-base-deep/80 text-fg-secondary hover:border-border hover:text-fg-primary',
            vanishingId === thread.thread_id ? 'grimoire-chronicle-vanish' : '',
          ]"
        >
          <button
            type="button"
            class="flex min-w-0 flex-1 items-center gap-3 px-3.5 py-3 text-left"
            @click="emit('selectThread', thread.thread_id); emit('close')"
          >
            <span
              class="h-2.5 w-2.5 shrink-0 rounded-full"
              :style="{
                backgroundColor: getCharacterArcana(thread.character_slug).color,
                boxShadow: `0 0 0 3px ${getCharacterArcana(thread.character_slug).soft}`,
              }"
              aria-hidden="true"
            />
            <div class="min-w-0 flex-1">
              <p class="truncate font-display text-sm font-bold tracking-wide text-fg-primary">
                {{ thread.character_name }}
              </p>
              <p class="mt-0.5 flex items-center gap-1.5 truncate text-[11px] text-fg-muted">
                <span>{{ thread.turn_count }} {{ thread.turn_count === 1 ? 'exchange' : 'exchanges' }}</span>
                <span v-if="thread.updated_at || thread.created_at" aria-hidden="true">·</span>
                <span v-if="thread.updated_at || thread.created_at">
                  {{ formatRelativeTime(thread.updated_at ?? thread.created_at) }}
                </span>
              </p>
            </div>
          </button>

          <!-- Fixed-width idle delete button (zero layout shift) -->
          <div class="flex w-10 shrink-0 items-center justify-center pr-2">
            <Loader2
              v-if="deletingThreadId === thread.thread_id || vanishingId === thread.thread_id"
              :size="15"
              class="animate-spin text-danger"
            />
            <button
              v-else
              type="button"
              class="inline-flex h-8 w-8 items-center justify-center rounded-full border border-transparent text-fg-muted opacity-70 transition-all duration-150 hover:scale-105 hover:border-danger/45 hover:bg-danger-subtle hover:text-danger group-hover:opacity-100 lg:opacity-0"
              :aria-label="`Burn chronicle with ${thread.character_name}`"
              title="Burn chronicle"
              @click.stop="confirmingId = thread.thread_id"
            >
              <GrimoireIcon name="delete" :size="15" />
            </button>
          </div>

          <!-- Sliding right-edge confirmation overlay (never shifts underlying row) -->
          <Transition name="seal-confirm">
            <div
              v-if="
                confirmingId === thread.thread_id &&
                deletingThreadId !== thread.thread_id &&
                vanishingId !== thread.thread_id
              "
              class="absolute inset-y-0 right-0 z-10 flex items-center gap-1.5 bg-gradient-to-l from-base-deep via-base-deep/95 to-transparent pl-10 pr-2"
            >
              <button
                type="button"
                class="grimoire-wax-btn inline-flex h-7 items-center gap-1 rounded-full! px-2.5 font-display text-[10px] font-bold tracking-[0.1em] uppercase"
                aria-label="Confirm burn chronicle"
                @click.stop="confirmDelete(thread.thread_id)"
              >
                <GrimoireIcon name="delete" :size="12" />
                <span>Burn</span>
              </button>
              <button
                type="button"
                class="inline-flex h-7 w-7 items-center justify-center rounded-full border border-border-soft bg-surface/90 text-fg-muted transition-colors hover:border-accent hover:text-fg-primary"
                aria-label="Keep chronicle"
                title="Keep chronicle"
                @click.stop="confirmingId = null"
              >
                <X :size="12" />
              </button>
            </div>
          </Transition>
        </li>
      </ul>
    </div>

    <!-- Footer -->
    <div class="flex items-center justify-between gap-2 border-t border-border-soft px-4 py-3">
      <div class="flex min-w-0 items-center gap-2 font-serif text-xs italic text-fg-muted">
        <span :class="health?.status === 'ok' ? 'text-ok' : 'text-warn'" aria-hidden="true">✦</span>
        <span class="truncate">{{ statusMessage(health) }}</span>
      </div>

      <button
        type="button"
        class="shrink-0 rounded-full border border-border-soft px-3 py-1 text-xs font-semibold text-fg-secondary transition-colors hover:border-accent hover:text-fg-primary"
        @click="emit('showCharacters'); emit('close')"
      >
        Companions
      </button>
    </div>
  </aside>
</template>
