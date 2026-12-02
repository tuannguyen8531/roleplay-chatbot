<script setup lang="ts">
import { onBeforeUnmount, onMounted } from 'vue'
import { AlertCircle, AlertTriangle, Loader2, X } from '@lucide/vue'
import type { CharacterSummary } from '@/api/types'

const props = defineProps<{
  character: CharacterSummary | null
  threadCount: number
  deleting: boolean
  error: string | null
}>()

const emit = defineEmits<{
  close: []
  confirm: [slug: string]
}>()

function handleKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape' && props.character && !props.deleting) {
    emit('close')
  }
}

onMounted(() => window.addEventListener('keydown', handleKeydown))
onBeforeUnmount(() => window.removeEventListener('keydown', handleKeydown))
</script>

<template>
  <Transition
    enter-active-class="transition-opacity duration-200 ease-out"
    enter-from-class="opacity-0"
    enter-to-class="opacity-100"
    leave-active-class="transition-opacity duration-150 ease-in"
    leave-from-class="opacity-100"
    leave-to-class="opacity-0"
  >
    <div
      v-if="character"
      class="fixed inset-0 z-50 flex items-center justify-center bg-black/65 p-4 backdrop-blur-xs"
      @click.self="!deleting && emit('close')"
    >
      <div
        role="alertdialog"
        aria-modal="true"
        aria-labelledby="delete-character-title"
        aria-describedby="delete-character-desc"
        class="w-full max-w-md overflow-hidden rounded-2xl border border-border bg-surface shadow-2xl"
      >
        <div class="flex items-start justify-between gap-3 px-5 pt-5">
          <div class="flex items-center gap-3">
            <span
              class="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-danger-subtle text-danger"
              aria-hidden="true"
            >
              <AlertTriangle :size="20" />
            </span>
            <div class="min-w-0">
              <h2 id="delete-character-title" class="truncate font-serif text-lg font-semibold text-fg-primary">
                Delete {{ character.name }}?
              </h2>
              <p class="font-mono text-xs text-fg-muted">@{{ character.slug }}</p>
            </div>
          </div>

          <button
            type="button"
            class="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-fg-muted transition-colors hover:bg-elevated hover:text-fg-primary disabled:opacity-50"
            :disabled="deleting"
            aria-label="Close delete confirmation"
            @click="emit('close')"
          >
            <X :size="16" />
          </button>
        </div>

        <div id="delete-character-desc" class="space-y-3 px-5 py-4 text-sm text-fg-secondary">
          <p class="leading-relaxed">
            This permanently erases <strong class="font-semibold text-fg-primary">{{ character.name }}</strong>
            and the following data:
          </p>
          <ul class="list-disc space-y-1 pl-5 text-xs leading-relaxed text-fg-muted">
            <li>
              <template v-if="threadCount > 0">
                All {{ threadCount }} {{ threadCount === 1 ? 'conversation' : 'conversations' }} and checkpoints
              </template>
              <template v-else>
                All conversations and checkpoints
              </template>
            </li>
            <li>Long-term memory facts and conversation archive vectors</li>
            <li>Character profile</li>
          </ul>
          <p class="text-xs text-fg-muted">AI logs are retained.</p>
          <p class="text-xs font-medium text-danger">This action cannot be undone.</p>

          <div
            v-if="error"
            role="alert"
            class="flex items-start gap-2 rounded-xl border border-danger/30 bg-danger-subtle px-3 py-2.5 text-xs text-danger"
          >
            <AlertCircle :size="15" class="mt-0.5 shrink-0" />
            <span>{{ error }}</span>
          </div>
        </div>

        <div class="flex items-center justify-end gap-2.5 border-t border-border bg-elevated/40 px-5 py-3.5">
          <button
            type="button"
            class="min-h-[40px] rounded-xl border border-border bg-surface px-4 py-2 text-sm font-medium text-fg-secondary transition-colors hover:border-border-hover hover:text-fg-primary disabled:opacity-50"
            :disabled="deleting"
            @click="emit('close')"
          >
            Cancel
          </button>
          <button
            type="button"
            class="inline-flex min-h-[40px] items-center justify-center gap-2 rounded-xl bg-danger px-4 py-2 text-sm font-medium text-white transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-60"
            :disabled="deleting"
            @click="emit('confirm', character.slug)"
          >
            <Loader2 v-if="deleting" :size="15" class="animate-spin" />
            <span>{{ deleting ? 'Deleting…' : error ? 'Retry Delete' : 'Delete Permanently' }}</span>
          </button>
        </div>
      </div>
    </div>
  </Transition>
</template>
