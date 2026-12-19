<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { AlertCircle, Loader2, X } from '@lucide/vue'
import { getCharacterArcana } from '@/api/arcana'
import { CHAT_MESSAGE_LIMITS, countWords } from '@/api/format'
import ArcanaSigil from '@/components/ArcanaSigil.vue'
import ChatMessageItem from '@/components/ChatMessage.vue'
import GrimoireIcon from '@/components/GrimoireIcon.vue'
import type { CharacterDetail, ChatMessage, ThreadResponse } from '@/api/types'

const props = defineProps<{
  thread: ThreadResponse
  character: CharacterDetail | null
  messages: ChatMessage[]
  streamingReply: string
  loading: boolean
  sending: boolean
  creating: boolean
  error: string | null
}>()

const emit = defineEmits<{
  send: [text: string]
  newThread: [characterSlug: string]
  back: []
  clearError: []
}>()

const draft = ref('')
const showLoreOverlay = ref(false)
const scrollContainer = ref<HTMLElement | null>(null)
const showScrollBottom = ref(false)

const arcana = computed(() => getCharacterArcana(props.thread.character_slug))
const greetingText = computed(() => props.thread.greeting || props.character?.greeting || '')
const draftWords = computed(() => countWords(draft.value))
const draftTooLong = computed(() => draftWords.value > CHAT_MESSAGE_LIMITS.words)
const displayMessages = computed(() => {
  const items = props.messages.map((message, index) => ({
    key: `msg-${index}`,
    message,
    streaming: false,
  }))
  if (props.streamingReply) {
    items.push({
      key: `stream-${props.messages.length}`,
      message: { role: 'assistant', content: props.streamingReply },
      streaming: true,
    })
  }
  return items
})

function updateScrollBottomState() {
  const el = scrollContainer.value
  if (!el) {
    showScrollBottom.value = false
    return
  }
  showScrollBottom.value = el.scrollHeight - el.scrollTop - el.clientHeight > 120
}

async function scrollToBottom(behavior: ScrollBehavior = 'auto') {
  await nextTick()
  const el = scrollContainer.value
  if (!el) return
  if (behavior === 'smooth') {
    el.scrollTo({ top: el.scrollHeight, behavior: 'smooth' })
  } else {
    el.scrollTop = el.scrollHeight
  }
  updateScrollBottomState()
}

watch(
  () => [props.thread.thread_id, props.loading, props.messages.length, props.sending, props.streamingReply],
  ([threadId, loading], previous) => {
    const el = scrollContainer.value
    const switchedThread = threadId !== previous?.[0]
    const finishedLoading = previous?.[1] === true && loading === false
    if (switchedThread || finishedLoading || !el || el.scrollHeight - el.scrollTop - el.clientHeight < 96) {
      void scrollToBottom('auto')
    } else {
      void nextTick(updateScrollBottomState)
    }
  },
  { immediate: true },
)

function submit() {
  const text = draft.value.trim()
  if (!text || props.sending || draftTooLong.value) return
  draft.value = ''
  emit('send', text)
}

function restoreDraft(threadId: string, text: string) {
  if (props.thread.thread_id === threadId && !draft.value.trim()) {
    draft.value = text
  }
}

defineExpose({ restoreDraft })

function onKeydown(event: KeyboardEvent) {
  if (event.key === 'Enter' && !event.shiftKey) {
    event.preventDefault()
    submit()
  }
}
</script>

<template>
  <main class="grid min-h-0 flex-1 grid-cols-1 gap-6 xl:grid-cols-[minmax(0,1fr)_340px]">
    <!-- Left Visual Novel Stage -->
    <section
      class="relative flex h-full min-h-0 flex-col overflow-hidden rounded-[22px] border border-border bg-surface shadow-2xl"
    >
      <!-- Filigree Gold Corners -->
      <span class="pointer-events-none absolute left-2.5 top-2.5 z-30 h-4 w-4 rounded-tl-md border-l-[1.5px] border-t-[1.5px] border-accent/70" aria-hidden="true" />
      <span class="pointer-events-none absolute right-2.5 top-2.5 z-30 h-4 w-4 rounded-tr-md border-r-[1.5px] border-t-[1.5px] border-accent/70" aria-hidden="true" />
      <span class="pointer-events-none absolute bottom-2.5 left-2.5 z-30 h-4 w-4 rounded-bl-md border-b-[1.5px] border-l-[1.5px] border-accent/70" aria-hidden="true" />
      <span class="pointer-events-none absolute bottom-2.5 right-2.5 z-30 h-4 w-4 rounded-br-md border-b-[1.5px] border-r-[1.5px] border-accent/70" aria-hidden="true" />

      <!-- Stage Header -->
      <header
        class="flex shrink-0 items-center justify-between gap-3 border-b border-border-soft px-4 py-3.5 sm:px-6"
        :style="{ backgroundImage: `linear-gradient(95deg, ${arcana.soft}, var(--c-surface) 58%)` }"
      >
        <div class="flex min-w-0 items-center gap-3">
          <button
            type="button"
            class="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-border-soft bg-base/40 text-fg-secondary transition-colors hover:border-accent hover:text-fg-primary"
            aria-label="Back to companions"
            @click="emit('back')"
          >
            <GrimoireIcon name="back" :size="16" />
          </button>

          <div
            class="hidden h-11 w-11 shrink-0 items-center justify-center rounded-full border p-0.5 sm:flex"
            :style="{
              borderColor: arcana.color,
              backgroundColor: arcana.soft,
              color: arcana.color,
              boxShadow: `0 0 0 2px ${arcana.soft}`,
            }"
          >
            <ArcanaSigil :symbol="arcana.symbol" :size="36" />
          </div>

          <div class="min-w-0">
            <h1 class="truncate font-display text-lg font-extrabold tracking-wide text-fg-primary sm:text-xl">
              {{ thread.character_name }}
            </h1>
            <p class="font-serif text-xs italic text-fg-muted">
              {{ thread.turn_count }} {{ thread.turn_count === 1 ? 'exchange' : 'exchanges' }} in this chronicle
            </p>
          </div>
        </div>

        <div class="flex shrink-0 items-center gap-2">
          <!-- Lore toggle for screens smaller than xl (where side panel is hidden) -->
          <button
            type="button"
            class="inline-flex h-9 items-center gap-1.5 rounded-full border px-3 text-xs font-semibold transition-colors xl:hidden"
            :class="
              showLoreOverlay
                ? 'border-accent bg-accent-subtle text-accent'
                : 'border-border-soft bg-base/40 text-fg-secondary hover:border-accent hover:text-fg-primary'
            "
            :aria-expanded="showLoreOverlay"
            @click="showLoreOverlay = !showLoreOverlay"
          >
            <GrimoireIcon name="lore" :size="15" />
            <span class="hidden sm:inline">Lore</span>
          </button>

          <button
            type="button"
            class="group inline-flex h-9 items-center gap-1.5 rounded-full border border-border-soft bg-base/40 px-3.5 text-xs font-semibold text-fg-secondary transition-colors hover:border-accent hover:text-fg-primary disabled:opacity-60"
            :disabled="creating || sending"
            :aria-label="`Begin a fresh tale with ${thread.character_name}`"
            @click="emit('newThread', thread.character_slug)"
          >
            <GrimoireIcon name="begin" :size="15" />
            <span class="hidden sm:inline">New Tale</span>
          </button>
        </div>
      </header>

      <!-- Scroll wrapper + Floating Lore Overlay (never shifts messages) -->
      <div class="relative flex min-h-0 flex-1 flex-col">
        <!-- Giant Centered Watermark Arcana Sigil (rotating outer ring) -->
        <div
          class="pointer-events-none absolute inset-0 z-0 flex items-center justify-center overflow-hidden opacity-[0.065]"
          :style="{ color: arcana.color }"
          aria-hidden="true"
        >
          <ArcanaSigil :symbol="arcana.symbol" :size="820" spin-ring />
        </div>
        <Transition
          enter-active-class="transition duration-200 ease-out"
          enter-from-class="-translate-y-2 opacity-0"
          enter-to-class="translate-y-0 opacity-100"
          leave-active-class="transition duration-150 ease-in"
          leave-from-class="translate-y-0 opacity-100"
          leave-to-class="-translate-y-2 opacity-0"
        >
          <aside
            v-if="showLoreOverlay"
            aria-label="Companion lore"
            class="absolute inset-x-0 top-0 z-20 max-h-[62vh] overflow-y-auto border-b border-border bg-surface/95 px-5 py-4 text-sm shadow-xl backdrop-blur-md xl:hidden"
          >
            <div class="mx-auto max-w-3xl space-y-3">
              <div class="flex items-center justify-between gap-2">
                <p class="font-display text-xs font-bold tracking-[0.14em] text-accent uppercase">
                  ✦ Companion Lore
                </p>
                <button
                  type="button"
                  class="inline-flex h-7 w-7 items-center justify-center rounded-full text-fg-muted hover:bg-elevated hover:text-fg-primary"
                  aria-label="Close lore"
                  @click="showLoreOverlay = false"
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
                    class="rounded-full border border-border bg-elevated px-2.5 py-0.5 text-xs text-fg-primary"
                  >
                    {{ trait }}
                  </span>
                </div>
                <p class="font-serif text-xs italic text-fg-muted">{{ arcana.title }}</p>
              </template>
              <div
                v-if="thread.conversation_summary"
                class="rounded-xl border border-border-soft bg-base-deep p-3 text-xs leading-relaxed text-fg-secondary"
              >
                <p class="mb-1 font-display text-[10px] font-bold tracking-[0.14em] text-accent uppercase">
                  Remembered So Far
                </p>
                <p class="font-serif italic">{{ thread.conversation_summary }}</p>
              </div>
            </div>
          </aside>
        </Transition>

        <!-- Dialogue Stream -->
        <div
          ref="scrollContainer"
          class="relative z-10 flex-1 overflow-y-auto px-4 py-6 sm:px-7"
          @scroll.passive="updateScrollBottomState"
        >
          <div class="mx-auto flex max-w-3xl flex-col gap-6">
            <div v-if="loading" class="flex items-center justify-center gap-2.5 py-16 text-sm text-fg-muted">
              <Loader2 :size="18" class="animate-spin text-accent" />
              <span class="font-serif italic">Unfolding the pages…</span>
            </div>

            <template v-else>
              <!-- Opening Scene Divider + Greeting -->
              <template v-if="greetingText">
                <div class="flex items-center gap-3.5 font-display text-[11px] font-bold tracking-[0.2em] text-accent uppercase">
                  <span class="h-px flex-1 bg-border-soft" aria-hidden="true" />
                  <span>✦ Opening ✦</span>
                  <span class="h-px flex-1 bg-border-soft" aria-hidden="true" />
                </div>

                <ChatMessageItem
                  :message="{ role: 'assistant', content: greetingText }"
                  :character-name="thread.character_name"
                  :character-slug="thread.character_slug"
                  is-greeting
                />
              </template>

              <!-- Honest Memory Divider when older turns have been summarized -->
              <div
                v-if="thread.conversation_summary && messages.length > 0"
                class="flex items-center gap-3.5 font-display text-[10.5px] font-bold tracking-[0.18em] text-fg-muted uppercase"
              >
                <span class="h-px flex-1 bg-border-soft" aria-hidden="true" />
                <button
                  type="button"
                  class="transition-colors hover:text-accent xl:pointer-events-none"
                  @click="showLoreOverlay = true"
                >
                  ✦ Earlier Memory ✦
                </button>
                <span class="h-px flex-1 bg-border-soft" aria-hidden="true" />
              </div>

              <ChatMessageItem
                v-for="item in displayMessages"
                :key="item.key"
                :message="item.message"
                :character-name="thread.character_name"
                :character-slug="thread.character_slug"
                :streaming="item.streaming"
              />

              <!-- Enchanted Quill & Starlight Thinking Box -->
              <div v-if="sending && !streamingReply.trim()" class="mt-3.5 flex justify-start" role="status">
                <div
                  class="grimoire-thinking-box relative min-w-[240px] rounded-2xl rounded-tl-sm border px-5 pb-4 pt-6 shadow-md"
                  :style="{
                    '--think-aura': arcana.color,
                    borderColor: `color-mix(in srgb, ${arcana.color} 48%, var(--c-border))`,
                    backgroundImage: `linear-gradient(140deg, color-mix(in srgb, ${arcana.color} 14%, var(--c-base-deep)) 0%, var(--c-base-deep) 70%)`,
                  }"
                >
                  <span
                    class="pointer-events-none absolute bottom-2 right-2 h-3 w-3 rounded-br-sm border-b border-r opacity-65"
                    :style="{ borderColor: arcana.color }"
                    aria-hidden="true"
                  />
                  <div
                    class="absolute -top-3.5 left-4 inline-flex items-center gap-1.5 rounded-full border border-border py-1 pl-2.5 pr-3.5 font-display text-[11.5px] font-bold tracking-wider"
                    :style="{
                      backgroundColor: arcana.color,
                      color: 'var(--c-on-accent)',
                    }"
                  >
                    <ArcanaSigil :symbol="arcana.symbol" :size="16" variant="badge" />
                    <span>{{ thread.character_name }}</span>
                  </div>

                  <div class="flex items-center gap-3.5">
                    <!-- Animated writing quill tracing a flowing calligraphic ink script -->
                    <div class="relative flex h-8 w-10 shrink-0 items-center justify-center" :style="{ color: arcana.color }">
                      <GrimoireIcon name="send" :size="19" class="grimoire-thinking-quill -translate-y-0.5" />
                      <svg
                        class="pointer-events-none absolute -bottom-0.5 left-0 h-3 w-10 overflow-visible"
                        viewBox="0 0 40 12"
                        fill="none"
                        stroke="currentColor"
                        stroke-width="1.35"
                        stroke-linecap="round"
                        aria-hidden="true"
                      >
                        <path
                          class="grimoire-thinking-ink"
                          d="M2 8.5 C 5.5 2.5, 9.5 10.5, 13.5 5.5 C 17.5 1, 21.5 10.5, 25.5 5.5 C 29.5 2, 33.5 9.5, 38 6"
                          stroke-dasharray="58"
                          stroke-dashoffset="58"
                        />
                      </svg>
                    </div>

                    <div class="flex flex-col gap-0.5">
                      <div class="flex items-center gap-2">
                        <span class="grimoire-thinking-text font-serif text-[14.5px] italic tracking-wide">
                          Weaving words in starlight
                        </span>
                        <span class="inline-flex items-center gap-1 text-[10px]" :style="{ color: arcana.color }" aria-hidden="true">
                          <span class="grimoire-thinking-star" style="animation-delay: 0ms">✦</span>
                          <span class="grimoire-thinking-star" style="animation-delay: 260ms">✦</span>
                          <span class="grimoire-thinking-star" style="animation-delay: 520ms">✦</span>
                        </span>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </template>
          </div>
        </div>

        <!-- Floating Diamond-Backed Arcane Scroll-Down Seal -->
        <Transition
          enter-active-class="transition duration-220 ease-out"
          enter-from-class="translate-y-3 opacity-0 scale-85"
          enter-to-class="translate-y-0 opacity-100 scale-100"
          leave-active-class="transition duration-150 ease-in"
          leave-from-class="translate-y-0 opacity-100 scale-100"
          leave-to-class="translate-y-2 opacity-0 scale-90"
        >
          <button
            v-if="showScrollBottom && !loading"
            type="button"
            class="group absolute bottom-5 right-6 z-20 flex h-11 w-11 items-center justify-center transition-transform duration-200 hover:-translate-y-0.5"
            aria-label="Descend to latest words"
            title="Descend to latest words"
            @click="scrollToBottom('smooth')"
          >
            <!-- Rotated diamond filigree backdrop -->
            <span
              class="pointer-events-none absolute h-9 w-9 rotate-45 rounded-[10px] border transition-all duration-200 group-hover:scale-105"
              :style="{
                borderColor: arcana.color,
                backgroundColor: 'var(--c-surface)',
                backgroundImage: `radial-gradient(circle at 30% 25%, ${arcana.soft}, var(--c-base-deep) 82%)`,
                boxShadow: `0 10px 24px -8px ${arcana.color}, inset 0 0 0 1px color-mix(in srgb, ${arcana.color} 35%, transparent)`,
              }"
              aria-hidden="true"
            />
            <!-- Inner hairline diamond ring -->
            <span
              class="pointer-events-none absolute h-7 w-7 rotate-45 rounded-[7px] border opacity-45 transition-opacity duration-200 group-hover:opacity-85"
              :style="{ borderColor: arcana.color }"
              aria-hidden="true"
            />
            <!-- Carved downward spear-arrow -->
            <GrimoireIcon
              name="back"
              :size="15"
              class="relative z-10 -rotate-90 transition-transform duration-200 group-hover:translate-y-0.5"
              :style="{ color: arcana.color }"
            />
          </button>
        </Transition>
      </div>

      <!-- Error Banner -->
      <div v-if="error" class="shrink-0 px-4 pb-2 sm:px-7">
        <div
          role="alert"
          class="mx-auto flex max-w-3xl items-center justify-between gap-3 rounded-xl border border-danger/35 bg-danger-subtle px-3.5 py-2.5 text-xs text-danger"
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

      <!-- Stylized Fixed-Height Grimoire Composer -->
      <form class="shrink-0 border-t border-border-soft bg-base-deep/85 px-4 py-3.5 sm:px-7" @submit.prevent="submit">
        <div class="mx-auto max-w-3xl">
          <div
            class="relative flex items-center gap-2.5 rounded-2xl border bg-surface/95 p-2 shadow-inner transition-colors focus-within:border-accent"
            :class="draftTooLong ? 'border-danger' : 'border-border'"
            :style="{
              backgroundImage: `linear-gradient(120deg, var(--c-surface) 75%, color-mix(in srgb, ${arcana.color} 10%, var(--c-surface)))`,
            }"
          >
            <!-- Delicate filigree corner glints -->
            <span class="pointer-events-none absolute left-1.5 top-1.5 h-2.5 w-2.5 rounded-tl-xs border-l border-t border-accent/60" aria-hidden="true" />
            <span class="pointer-events-none absolute bottom-1.5 right-1.5 h-2.5 w-2.5 rounded-br-xs border-b border-r border-accent/60" aria-hidden="true" />

            <label for="chat-input" class="sr-only">Speak to {{ thread.character_name }}</label>
            <textarea
              id="chat-input"
              ref="inputEl"
              v-model="draft"
              :maxlength="CHAT_MESSAGE_LIMITS.chars"
              :disabled="sending || loading"
              :placeholder="`Inscribe your words or *actions* for ${thread.character_name}…`"
              class="h-[64px] flex-1 resize-none overflow-y-auto bg-transparent px-3 py-1.5 text-sm leading-6 text-fg-primary placeholder:font-serif placeholder:italic placeholder:text-fg-muted focus:outline-none disabled:opacity-60"
              @keydown="onKeydown"
            />
            <button
              type="submit"
              class="group inline-flex h-11 shrink-0 items-center justify-center gap-2 rounded-xl border px-4 font-display text-[11.5px] font-bold tracking-[0.1em] uppercase transition-all duration-200 hover:-translate-y-0.5 disabled:cursor-not-allowed disabled:opacity-40"
              :style="{
                backgroundColor: arcana.soft,
                borderColor: arcana.color,
                color: arcana.color,
              }"
              :disabled="sending || loading || !draft.trim() || draftTooLong"
              aria-label="Inscribe reply"
            >
              <Loader2 v-if="sending" :size="15" class="animate-spin" />
              <GrimoireIcon v-else name="send" :size="16" />
              <span class="hidden sm:inline">Inscribe</span>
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
    </section>

    <!-- Right Wing: Live Companion Lore Panel on Widescreen -->
    <aside
      class="relative hidden h-full min-h-0 flex-col gap-4 overflow-y-auto rounded-[22px] border border-border p-5 shadow-xl xl:flex"
      :style="{
        backgroundImage: `linear-gradient(165deg, ${arcana.soft}, var(--c-surface) 44%)`,
      }"
    >
      <span class="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 rounded-tl-md border-l-[1.5px] border-t-[1.5px] border-accent/75" aria-hidden="true" />
      <span class="pointer-events-none absolute right-2.5 top-2.5 h-4 w-4 rounded-tr-md border-r-[1.5px] border-t-[1.5px] border-accent/75" aria-hidden="true" />
      <span class="pointer-events-none absolute bottom-2.5 left-2.5 h-4 w-4 rounded-bl-md border-b-[1.5px] border-l-[1.5px] border-accent/75" aria-hidden="true" />
      <span class="pointer-events-none absolute bottom-2.5 right-2.5 h-4 w-4 rounded-br-md border-b-[1.5px] border-r-[1.5px] border-accent/75" aria-hidden="true" />

      <p class="font-display text-xs font-extrabold tracking-[0.14em] text-accent uppercase">
        ✦ Companion Lore
      </p>

      <!-- Diamond-Backed Major Arcana Seal -->
      <div class="my-1.5 flex justify-center">
        <div class="relative flex h-24 w-24 items-center justify-center">
          <span
            class="pointer-events-none absolute h-[72px] w-[72px] rotate-45 rounded-[16px] border opacity-75"
            :style="{
              borderColor: arcana.color,
              backgroundColor: arcana.soft,
            }"
            aria-hidden="true"
          />
          <div
            class="relative flex h-22 w-22 items-center justify-center rounded-full border-2 p-1.5"
            :style="{
              borderColor: arcana.color,
              color: arcana.color,
              background: `radial-gradient(circle at 35% 25%, ${arcana.soft}, var(--c-base-deep) 80%)`,
              boxShadow: `0 12px 26px -10px ${arcana.color}`,
            }"
          >
            <ArcanaSigil :symbol="arcana.symbol" :size="74" />
          </div>
        </div>
      </div>

      <div class="text-center">
        <h2 class="font-display text-lg font-extrabold text-fg-primary">
          {{ thread.character_name }}
        </h2>
        <p class="mt-0.5 font-serif text-xs italic text-fg-muted">
          {{ arcana.title }}
        </p>
      </div>

      <template v-if="character">
        <p class="text-xs leading-relaxed text-fg-secondary">
          {{ character.background }}
        </p>

        <div v-if="character.traits.length" class="flex flex-wrap gap-1.5">
          <span
            v-for="trait in character.traits"
            :key="trait"
            class="rounded-full border border-border bg-elevated/90 px-2.5 py-0.5 text-[11px] text-fg-primary"
          >
            {{ trait }}
          </span>
        </div>
      </template>

      <div
        v-if="thread.conversation_summary"
        class="mt-auto rounded-2xl border border-border-soft bg-base-deep/85 p-3.5 text-xs leading-relaxed text-fg-secondary"
      >
        <p class="mb-1.5 font-display text-[10px] font-bold tracking-[0.14em] text-accent uppercase">
          Remembered So Far
        </p>
        <p class="font-serif italic">{{ thread.conversation_summary }}</p>
      </div>
    </aside>
  </main>
</template>
