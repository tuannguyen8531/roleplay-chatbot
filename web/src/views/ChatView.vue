<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import {
  AlertCircle,
  Info,
  Loader2,
  Menu,
  MessageSquarePlus,
  Send,
  X,
} from '@lucide/vue'
import ChatMessageItem from '@/components/ChatMessage.vue'
import { CHAT_MESSAGE_LIMITS, countWords } from '@/api/format'
import type { CharacterDetail, ChatMessage, ThreadResponse } from '@/api/types'

const props = defineProps<{
  thread: ThreadResponse
  character: CharacterDetail | null
  messages: ChatMessage[]
  loading: boolean
  sending: boolean
  creating: boolean
  error: string | null
}>()

const emit = defineEmits<{
  send: [text: string]
  newThread: [characterSlug: string]
  clearError: []
  openSidebar: []
}>()

const draft = ref('')
const showInfo = ref(false)
const scrollContainer = ref<HTMLElement | null>(null)
const inputEl = ref<HTMLTextAreaElement | null>(null)

const greetingText = computed(() => props.thread.greeting || props.character?.greeting || '')
const draftWords = computed(() => countWords(draft.value))
const draftTooLong = computed(() => draftWords.value > CHAT_MESSAGE_LIMITS.words)

async function scrollToBottom() {
  await nextTick()
  if (scrollContainer.value) {
    scrollContainer.value.scrollTop = scrollContainer.value.scrollHeight
  }
}

watch(
  () => [props.thread.thread_id, props.messages.length, props.sending],
  () => {
    void scrollToBottom()
  },
  { immediate: true },
)

function autoResize() {
  const el = inputEl.value
  if (!el) return
  el.style.height = 'auto'
  el.style.height = `${Math.min(el.scrollHeight, 180)}px`
}

function submit() {
  const text = draft.value.trim()
  if (!text || props.sending || draftTooLong.value) return
  draft.value = ''
  if (inputEl.value) inputEl.value.style.height = 'auto'
  emit('send', text)
}

function onKeydown(event: KeyboardEvent) {
  if (event.key === 'Enter' && !event.shiftKey) {
    event.preventDefault()
    submit()
  }
}
</script>

<template>
  <main class="flex min-w-0 flex-1 flex-col overflow-hidden">
    <!-- Top bar -->
    <header class="flex shrink-0 items-center justify-between gap-3 border-b border-border bg-surface/90 px-4 py-3 backdrop-blur sm:px-6">
      <div class="flex min-w-0 items-center gap-3">
        <button
          type="button"
          class="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-border bg-elevated text-fg-primary lg:hidden"
          aria-label="Open conversations sidebar"
          @click="emit('openSidebar')"
        >
          <Menu :size="18" />
        </button>

        <div class="min-w-0">
          <div class="flex items-center gap-2">
            <h1 class="truncate font-serif text-lg font-semibold text-fg-primary">
              {{ thread.character_name }}
            </h1>
            <span class="hidden rounded-md bg-elevated px-2 py-0.5 font-mono text-[11px] text-fg-muted sm:inline">
              {{ thread.thread_id }}
            </span>
          </div>
          <p class="text-xs text-fg-muted">
            {{ thread.turn_count }} {{ thread.turn_count === 1 ? 'turn' : 'turns' }}
            <span v-if="thread.model"> · {{ thread.model }}</span>
          </p>
        </div>
      </div>

      <div class="flex shrink-0 items-center gap-2">
        <button
          type="button"
          class="inline-flex h-10 items-center gap-1.5 rounded-xl border px-3 text-xs font-medium transition-colors"
          :class="
            showInfo
              ? 'border-accent bg-accent-subtle text-accent'
              : 'border-border bg-elevated text-fg-secondary hover:border-border-hover hover:text-fg-primary'
          "
          :aria-expanded="showInfo"
          @click="showInfo = !showInfo"
        >
          <Info :size="15" />
          <span class="hidden sm:inline">Dossier</span>
        </button>

        <button
          type="button"
          class="inline-flex h-10 items-center gap-1.5 rounded-xl border border-border bg-elevated px-3 text-xs font-medium text-fg-secondary transition-colors hover:border-border-hover hover:text-fg-primary disabled:opacity-60"
          :disabled="creating || sending"
          :aria-label="`Start new conversation with ${thread.character_name}`"
          @click="emit('newThread', thread.character_slug)"
        >
          <MessageSquarePlus :size="15" />
          <span class="hidden sm:inline">New Thread</span>
        </button>
      </div>
    </header>

    <!-- Stage wrapper keeps floating dossier pinned below header without shifting messages -->
    <div class="relative flex min-h-0 flex-1 flex-col">
      <Transition
        enter-active-class="transition duration-200 ease-out"
        enter-from-class="-translate-y-2 opacity-0"
        enter-to-class="translate-y-0 opacity-100"
        leave-active-class="transition duration-150 ease-in"
        leave-from-class="translate-y-0 opacity-100"
        leave-to-class="-translate-y-2 opacity-0"
      >
        <aside
          v-if="showInfo"
          aria-label="Character dossier"
          class="absolute inset-x-0 top-0 z-20 max-h-[60vh] overflow-y-auto border-b border-border bg-surface/95 px-4 py-4 text-sm shadow-lg backdrop-blur-md sm:px-6"
        >
          <div class="mx-auto max-w-3xl space-y-3">
            <div class="flex items-center justify-between gap-2">
              <p class="text-xs font-semibold uppercase tracking-wider text-fg-muted">
                Character Dossier
              </p>
              <button
                type="button"
                class="inline-flex h-7 w-7 items-center justify-center rounded-lg text-fg-muted transition-colors hover:bg-elevated hover:text-fg-primary"
                aria-label="Close dossier"
                @click="showInfo = false"
              >
                <X :size="15" />
              </button>
            </div>
            <template v-if="character">
              <p class="leading-relaxed text-fg-secondary">{{ character.background }}</p>
              <div v-if="character.traits.length" class="flex flex-wrap gap-1.5">
                <span
                  v-for="trait in character.traits"
                  :key="trait"
                  class="rounded-full border border-border bg-elevated px-2.5 py-0.5 text-xs text-fg-secondary"
                >
                  {{ trait }}
                </span>
              </div>
              <p class="text-xs leading-relaxed text-fg-muted">
                <span class="font-medium text-fg-secondary">Style:</span> {{ character.speech_style }}
              </p>
            </template>
            <div
              v-if="thread.conversation_summary"
              class="rounded-xl border border-border bg-elevated/70 p-3 text-xs leading-relaxed text-fg-secondary"
            >
              <p class="mb-1 font-semibold uppercase tracking-wider text-fg-muted">Memory Summary</p>
              <p>{{ thread.conversation_summary }}</p>
            </div>
          </div>
        </aside>
      </Transition>

      <!-- Message stream -->
      <div ref="scrollContainer" class="flex-1 overflow-y-auto px-4 py-6 sm:px-6">
        <div class="mx-auto flex max-w-3xl flex-col gap-5">
          <div v-if="loading" class="flex items-center justify-center gap-2 py-12 text-sm text-fg-muted">
            <Loader2 :size="18" class="animate-spin text-accent" />
            <span>Loading conversation…</span>
          </div>

          <template v-else>
            <ChatMessageItem
              v-if="greetingText"
              :message="{ role: 'assistant', content: greetingText }"
              :character-name="thread.character_name"
              is-greeting
            />

            <ChatMessageItem
              v-for="(msg, index) in messages"
              :key="index"
              :message="msg"
              :character-name="thread.character_name"
            />

            <div v-if="sending" class="flex items-center gap-3">
              <div
                class="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-accent-subtle font-serif text-sm font-semibold text-accent"
                aria-hidden="true"
              >
                {{ thread.character_name.charAt(0).toUpperCase() }}
              </div>
              <div class="flex items-center gap-2 rounded-2xl border border-border bg-surface px-4 py-3 text-sm text-fg-muted">
                <Loader2 :size="15" class="animate-spin text-accent" />
                <span class="font-serif italic">{{ thread.character_name }} is thinking…</span>
              </div>
            </div>
          </template>
        </div>
      </div>
    </div>

    <!-- Error banner -->
    <div v-if="error" class="shrink-0 px-4 pb-2 sm:px-6">
      <div
        role="alert"
        class="mx-auto flex max-w-3xl items-center justify-between gap-3 rounded-xl border border-danger/30 bg-danger-subtle px-3.5 py-2.5 text-xs text-danger"
      >
        <div class="flex items-center gap-2">
          <AlertCircle :size="15" class="shrink-0" />
          <span>{{ error }}</span>
        </div>
        <button
          type="button"
          class="inline-flex h-7 w-7 items-center justify-center rounded-lg hover:bg-danger/10"
          aria-label="Dismiss error"
          @click="emit('clearError')"
        >
          <X :size="14" />
        </button>
      </div>
    </div>

    <!-- Composer -->
    <form class="shrink-0 border-t border-border bg-surface px-4 py-3 sm:px-6" @submit.prevent="submit">
      <div class="mx-auto max-w-3xl">
        <div class="flex items-end gap-2.5">
          <label for="chat-input" class="sr-only">Message {{ thread.character_name }}</label>
          <textarea
            id="chat-input"
            ref="inputEl"
            v-model="draft"
            rows="1"
            :maxlength="CHAT_MESSAGE_LIMITS.chars"
            :disabled="sending || loading"
            :placeholder="`Write to ${thread.character_name}…`"
            class="max-h-44 min-h-[46px] flex-1 resize-none rounded-xl border bg-base px-3.5 py-3 text-sm leading-relaxed text-fg-primary placeholder:text-fg-muted focus:border-accent focus:outline-none disabled:opacity-60"
            :class="draftTooLong ? 'border-danger' : 'border-border'"
            @input="autoResize"
            @keydown="onKeydown"
          />
          <button
            type="submit"
            class="inline-flex h-[46px] w-[46px] shrink-0 items-center justify-center rounded-xl bg-accent text-on-accent transition-colors hover:bg-accent-hover disabled:cursor-not-allowed disabled:opacity-50"
            :disabled="sending || loading || !draft.trim() || draftTooLong"
            aria-label="Send message"
          >
            <Loader2 v-if="sending" :size="18" class="animate-spin" />
            <Send v-else :size="18" />
          </button>
        </div>
        <p
          v-if="draftWords >= Math.floor(CHAT_MESSAGE_LIMITS.words * 0.75)"
          class="mt-1.5 text-right text-[11px]"
          :class="draftTooLong ? 'font-medium text-danger' : 'text-fg-muted'"
        >
          {{ draftWords }} / {{ CHAT_MESSAGE_LIMITS.words }} words
        </p>
      </div>
    </form>
  </main>
</template>
