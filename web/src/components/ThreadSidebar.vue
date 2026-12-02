<script setup lang="ts">
import { ref } from 'vue'
import {
  Check,
  Loader2,
  MessageSquare,
  Moon,
  Plus,
  Sparkles,
  Sun,
  Trash2,
  X,
} from '@lucide/vue'
import { formatRelativeTime } from '@/api/format'
import type { HealthResponse, ThreadResponse } from '@/api/types'

defineProps<{
  threads: ThreadResponse[]
  activeThreadId: string | null
  deletingThreadId: string | null
  health: HealthResponse | null
  theme: 'dark' | 'light'
  loading: boolean
}>()

const emit = defineEmits<{
  selectThread: [threadId: string]
  deleteThread: [threadId: string]
  showCharacters: []
  toggleTheme: []
  closeMobile: []
}>()

const confirmingId = ref<string | null>(null)

function askDelete(threadId: string) {
  confirmingId.value = threadId
}

function confirmDelete(threadId: string) {
  confirmingId.value = null
  emit('deleteThread', threadId)
}
</script>

<template>
  <aside class="flex h-full w-72 shrink-0 flex-col border-r border-border bg-surface">
    <!-- Brand -->
    <div class="flex items-center justify-between border-b border-border px-4 py-3.5">
      <button
        type="button"
        class="flex items-center gap-2.5 text-left"
        @click="emit('showCharacters'); emit('closeMobile')"
      >
        <span
          class="flex h-8 w-8 items-center justify-center rounded-lg bg-accent-subtle text-accent"
          aria-hidden="true"
        >
          <Sparkles :size="17" />
        </span>
        <div>
          <p class="text-sm font-semibold leading-tight text-fg-primary">Roleplay</p>
          <p class="text-xs text-fg-muted">Interactive Stories</p>
        </div>
      </button>

      <button
        type="button"
        class="inline-flex h-9 w-9 items-center justify-center rounded-lg text-fg-muted hover:bg-elevated hover:text-fg-primary lg:hidden"
        aria-label="Close sidebar"
        @click="emit('closeMobile')"
      >
        <X :size="18" />
      </button>
    </div>

    <!-- New story CTA -->
    <div class="p-3">
      <button
        type="button"
        class="flex min-h-[42px] w-full items-center justify-center gap-2 rounded-xl bg-accent px-3.5 py-2 text-sm font-medium text-on-accent transition-colors hover:bg-accent-hover"
        @click="emit('showCharacters'); emit('closeMobile')"
      >
        <Plus :size="16" />
        <span>Choose Character</span>
      </button>
    </div>

    <!-- Threads list -->
    <div class="flex-1 overflow-y-auto px-3 pb-3">
      <p class="px-2 pb-2 pt-1 text-xs font-medium uppercase tracking-wider text-fg-muted">
        Conversations
      </p>

      <div v-if="loading" class="flex items-center gap-2 px-2 py-4 text-xs text-fg-muted">
        <Loader2 :size="14" class="animate-spin" />
        <span>Loading threads…</span>
      </div>

      <p
        v-else-if="threads.length === 0"
        class="rounded-xl border border-dashed border-border px-3 py-5 text-center text-xs text-fg-muted"
      >
        No conversations yet. Pick a character to begin.
      </p>

      <ul v-else class="space-y-1" role="list">
        <li
          v-for="thread in threads"
          :key="thread.thread_id"
          class="group relative flex items-center rounded-xl transition-colors"
          :class="
            thread.thread_id === activeThreadId
              ? 'bg-active text-fg-primary'
              : 'text-fg-secondary hover:bg-elevated hover:text-fg-primary'
          "
        >
          <button
            type="button"
            class="flex min-w-0 flex-1 items-center gap-2.5 px-3 py-2.5 text-left"
            @click="emit('selectThread', thread.thread_id); emit('closeMobile')"
          >
            <MessageSquare
              :size="15"
              class="shrink-0"
              :class="thread.thread_id === activeThreadId ? 'text-accent' : 'text-fg-muted'"
            />
            <div class="min-w-0 flex-1">
              <p class="truncate text-sm font-medium">{{ thread.character_name }}</p>
              <p class="flex items-center gap-1.5 truncate text-xs text-fg-muted">
                <span>{{ thread.turn_count }} {{ thread.turn_count === 1 ? 'turn' : 'turns' }}</span>
                <span v-if="thread.updated_at || thread.created_at" aria-hidden="true">·</span>
                <span v-if="thread.updated_at || thread.created_at">
                  {{ formatRelativeTime(thread.updated_at ?? thread.created_at) }}
                </span>
              </p>
            </div>
          </button>

          <!-- Two-click inline delete confirmation -->
          <div class="flex shrink-0 items-center pr-1.5">
            <Loader2
              v-if="deletingThreadId === thread.thread_id"
              :size="15"
              class="mx-2 animate-spin text-fg-muted"
            />
            <template v-else-if="confirmingId === thread.thread_id">
              <button
                type="button"
                class="inline-flex h-8 w-8 items-center justify-center rounded-lg text-danger hover:bg-danger-subtle"
                aria-label="Confirm delete conversation"
                @click.stop="confirmDelete(thread.thread_id)"
              >
                <Check :size="15" />
              </button>
              <button
                type="button"
                class="inline-flex h-8 w-8 items-center justify-center rounded-lg text-fg-muted hover:bg-surface hover:text-fg-primary"
                aria-label="Cancel delete"
                @click.stop="confirmingId = null"
              >
                <X :size="15" />
              </button>
            </template>
            <button
              v-else
              type="button"
              class="inline-flex h-8 w-8 items-center justify-center rounded-lg text-fg-muted opacity-70 transition-opacity hover:bg-danger-subtle hover:text-danger group-hover:opacity-100 lg:opacity-0"
              :aria-label="`Delete conversation with ${thread.character_name}`"
              @click.stop="askDelete(thread.thread_id)"
            >
              <Trash2 :size="14" />
            </button>
          </div>
        </li>
      </ul>
    </div>

    <!-- Footer: health + theme toggle -->
    <div class="flex items-center justify-between gap-2 border-t border-border px-3.5 py-2.5">
      <div class="flex min-w-0 items-center gap-2 text-xs text-fg-muted">
        <span
          class="h-2 w-2 shrink-0 rounded-full"
          :class="health?.status === 'ok' ? 'bg-ok' : 'bg-warn'"
          aria-hidden="true"
        />
        <span class="truncate">
          {{ health ? `${health.provider} · ${health.archive === 'ok' ? 'RAG on' : 'RAG off'}` : 'API offline' }}
        </span>
      </div>

      <button
        type="button"
        class="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-lg text-fg-secondary transition-colors hover:bg-elevated hover:text-fg-primary"
        :aria-label="theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'"
        @click="emit('toggleTheme')"
      >
        <Sun v-if="theme === 'dark'" :size="16" />
        <Moon v-else :size="16" />
      </button>
    </div>
  </aside>
</template>
