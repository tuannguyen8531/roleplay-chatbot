<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import {
  AlertCircle,
  ArrowRight,
  Loader2,
  RefreshCw,
  Search,
  Sparkles,
  X,
} from '@lucide/vue'
import { formatArcanaLabel, getCharacterArcana } from '@/api/arcana'
import { extractOpeningQuote, formatRelativeTime } from '@/api/format'
import ArcanaSigil from '@/components/ArcanaSigil.vue'
import CharacterCard from '@/components/CharacterCard.vue'
import GrimoireIcon from '@/components/GrimoireIcon.vue'
import type { CharacterDetail, CharacterSummary, HealthResponse, ThreadResponse } from '@/api/types'

const props = defineProps<{
  characters: CharacterSummary[]
  characterDetails: Record<string, CharacterDetail>
  threads: ThreadResponse[]
  health: HealthResponse | null
  loading: boolean
  busy: boolean
  deletingCharacterSlug: string | null
  deletingThreadId: string | null
  error: string | null
}>()

const emit = defineEmits<{
  start: [slug: string]
  resume: [threadId: string]
  deleteThread: [threadId: string]
  loadDetail: [slug: string]
  openCreate: []
  requestDeleteCharacter: [character: CharacterSummary]
  retry: []
}>()

const selectedSlug = ref<string>('')
const searchQuery = ref('')
const confirmingThreadId = ref<string | null>(null)

watch(
  () => props.characters,
  (list) => {
    if (list.length === 0) {
      selectedSlug.value = ''
      return
    }
    if (!selectedSlug.value || !list.some((c) => c.slug === selectedSlug.value)) {
      selectedSlug.value = list[0].slug
    }
  },
  { immediate: true },
)

const selectedCharacter = computed<CharacterSummary | null>(() => {
  return props.characters.find((c) => c.slug === selectedSlug.value) ?? props.characters[0] ?? null
})

const selectedDetail = computed<CharacterDetail | undefined>(() => {
  if (!selectedCharacter.value) return undefined
  return props.characterDetails[selectedCharacter.value.slug]
})

const selectedArcana = computed(() => {
  return getCharacterArcana(selectedCharacter.value?.slug ?? 'companion')
})

const latestThreadBySlug = computed(() => {
  const map: Record<string, ThreadResponse> = {}
  for (const thread of props.threads) {
    if (!map[thread.character_slug]) {
      map[thread.character_slug] = thread
    }
  }
  return map
})

const selectedLatestThread = computed(() => {
  if (!selectedCharacter.value) return undefined
  return latestThreadBySlug.value[selectedCharacter.value.slug]
})

const selectedGreetingSnippet = computed(() => extractOpeningQuote(selectedDetail.value?.greeting))

const selectedThreadCount = computed(() => {
  if (!selectedCharacter.value) return 0
  return props.threads.filter((t) => t.character_slug === selectedCharacter.value?.slug).length
})

const filteredCharacters = computed(() => {
  const q = searchQuery.value.trim().toLowerCase()
  if (!q) return props.characters
  return props.characters.filter((c) => {
    const detail = props.characterDetails[c.slug]
    return (
      c.name.toLowerCase().includes(q) ||
      c.background.toLowerCase().includes(q) ||
      Boolean(detail?.traits.some((t) => t.toLowerCase().includes(q))) ||
      Boolean(detail?.speech_style.toLowerCase().includes(q))
    )
  })
})

function selectCompanion(slug: string) {
  selectedSlug.value = slug
  if (!props.characterDetails[slug]) {
    emit('loadDetail', slug)
  }
}

function selectFeaturedSlug(slug: string) {
  selectedSlug.value = slug
}

defineExpose({ selectFeaturedSlug })

const vanishingThreadId = ref<string | null>(null)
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
    if (vanishingThreadId.value && !nextThreads.some((t) => t.thread_id === vanishingThreadId.value)) {
      vanishingThreadId.value = null
    }
  },
)

watch(
  () => props.deletingThreadId,
  (nextDeleting, prevDeleting) => {
    if (prevDeleting && !nextDeleting && vanishingThreadId.value === prevDeleting) {
      vanishingThreadId.value = null
    }
  },
)

onBeforeUnmount(() => {
  clearVanishTimer()
})

function confirmThreadDelete(threadId: string) {
  if (vanishingThreadId.value === threadId) return
  confirmingThreadId.value = null
  vanishingThreadId.value = threadId
  clearVanishTimer()
  vanishTimer = window.setTimeout(() => {
    vanishTimer = null
    emit('deleteThread', threadId)
  }, 560)
}
</script>

<template>
  <main class="w-full">
    <!-- Error banner -->
    <div
      v-if="error"
      role="alert"
      class="mb-6 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-danger/35 bg-danger-subtle px-4 py-3 text-sm text-danger"
    >
      <div class="flex items-center gap-2.5">
        <AlertCircle :size="18" class="shrink-0" />
        <span>{{ error }}</span>
      </div>
      <button
        type="button"
        class="inline-flex items-center gap-1.5 rounded-full border border-danger/35 px-3 py-1 text-xs font-medium hover:bg-danger/10"
        @click="emit('retry')"
      >
        <RefreshCw :size="13" />
        <span>Try Again</span>
      </button>
    </div>

    <!-- Loading state -->
    <div
      v-if="loading"
      class="flex items-center justify-center gap-3 rounded-3xl border border-border bg-surface py-24 text-sm text-fg-muted"
    >
      <Loader2 :size="18" class="animate-spin text-accent" />
      <span class="font-serif italic">Summoning companions from the Grimoire…</span>
    </div>

    <!-- Empty state -->
    <div
      v-else-if="characters.length === 0"
      class="flex flex-col items-center justify-center gap-4 rounded-3xl border border-dashed border-border bg-surface/80 px-6 py-20 text-center"
    >
      <div class="flex h-16 w-16 items-center justify-center rounded-full border border-border bg-accent-subtle text-accent">
        <Sparkles :size="26" />
      </div>
      <div>
        <h2 class="font-display text-xl font-bold text-fg-primary">The Grimoire Awaits</h2>
        <p class="mt-1.5 font-serif text-sm italic text-fg-muted">
          No companions reside within these pages yet. Summon your first character to begin a tale.
        </p>
      </div>
      <button
        type="button"
        class="inline-flex min-h-[42px] items-center gap-2 rounded-full border border-accent bg-accent px-5 py-2 font-display text-xs font-bold tracking-wider text-on-accent uppercase transition-colors hover:bg-accent-hover"
        @click="emit('openCreate')"
      >
        <span>✦ Summon Companion</span>
      </button>
    </div>

    <!-- Widescreen 2-Column Stage -->
    <div v-else class="grid grid-cols-1 items-start gap-6 xl:grid-cols-[minmax(0,1fr)_340px]">
      <!-- Left Main Theater: Spotlight + Companion Arcana Grid -->
      <div class="flex min-w-0 flex-col gap-7">
        <!-- Featured Companion Spotlight -->
        <section
          v-if="selectedCharacter"
          class="relative overflow-hidden rounded-[22px] border border-border bg-surface p-6 shadow-2xl sm:p-8"
          :style="{
            backgroundImage: `linear-gradient(125deg, ${selectedArcana.soft}, var(--c-surface) 58%)`,
          }"
        >
          <!-- Filigree Gold Corners -->
          <span class="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 rounded-tl-md border-l-[1.5px] border-t-[1.5px] border-accent/75" aria-hidden="true" />
          <span class="pointer-events-none absolute right-2.5 top-2.5 h-4 w-4 rounded-tr-md border-r-[1.5px] border-t-[1.5px] border-accent/75" aria-hidden="true" />
          <span class="pointer-events-none absolute bottom-2.5 left-2.5 h-4 w-4 rounded-bl-md border-b-[1.5px] border-l-[1.5px] border-accent/75" aria-hidden="true" />
          <span class="pointer-events-none absolute bottom-2.5 right-2.5 h-4 w-4 rounded-br-md border-b-[1.5px] border-r-[1.5px] border-accent/75" aria-hidden="true" />

          <!-- Crisp Arcane Resonance Sweep across Spotlight on companion switch -->
          <span
            :key="`sweep-${selectedCharacter.slug}`"
            class="grimoire-spotlight-sweep pointer-events-none absolute inset-y-0 left-0 z-0 w-1/2"
            :style="{ '--spotlight-color': selectedArcana.color }"
            aria-hidden="true"
          />

          <!-- Subtle Watermark Character Arcana Sigil (top-left, rotating outer ring + switch pulse) -->
          <div
            :key="`watermark-${selectedCharacter.slug}`"
            class="grimoire-watermark-pulse pointer-events-none absolute -left-16 -top-16 z-0 opacity-[0.11]"
            :style="{ color: selectedArcana.color, '--spotlight-color': selectedArcana.color }"
            aria-hidden="true"
          >
            <ArcanaSigil :symbol="selectedArcana.symbol" :size="340" spin-ring />
          </div>

          <!-- Slowly Rotating Astral Constellation Ring (bottom-right) -->
          <svg
            class="animate-astral-spin pointer-events-none absolute -bottom-16 -right-14 h-72 w-72 opacity-[0.13]"
            :style="{ color: selectedArcana.color }"
            viewBox="0 0 200 200"
            fill="none"
            stroke="currentColor"
            stroke-width="1"
            aria-hidden="true"
          >
            <circle cx="100" cy="100" r="92" stroke-dasharray="4 6" />
            <circle cx="100" cy="100" r="70" />
            <polygon points="100,14 122,78 186,100 122,122 100,186 78,122 14,100 78,78" />
            <circle cx="100" cy="100" r="30" stroke-dasharray="2 4" />
          </svg>

          <Transition name="spotlight-swap" mode="out-in">
            <div
              :key="selectedCharacter.slug"
              class="relative z-10 grid grid-cols-1 gap-6 md:grid-cols-[minmax(0,1.45fr)_235px]"
            >
              <!-- Character Narrative Details (fixed desktop heights prevent any card/button jump) -->
              <div class="flex min-w-0 flex-col">
                <div class="flex items-start justify-between gap-3">
                  <div class="min-w-0">
                    <p
                      class="font-display text-[11px] font-bold tracking-[0.16em] uppercase"
                      :style="{ color: selectedArcana.color }"
                    >
                      ✦ Featured Companion
                    </p>
                    <h1 class="mt-1.5 truncate font-display text-3xl font-extrabold leading-tight text-fg-primary sm:text-4xl">
                      {{ selectedCharacter.name }}
                    </h1>
                  </div>

                  <button
                    type="button"
                    class="group inline-flex h-9 shrink-0 items-center gap-1.5 rounded-full border border-border-soft bg-base/45 px-3.5 font-display text-[11px] font-bold tracking-[0.11em] text-fg-muted uppercase transition-colors hover:border-danger/55 hover:bg-danger-subtle hover:text-danger disabled:opacity-50"
                    :disabled="busy || deletingCharacterSlug === selectedCharacter.slug"
                    :aria-label="`Bid farewell to ${selectedCharacter.name}`"
                    :title="`Bid farewell to ${selectedCharacter.name}`"
                    @click="emit('requestDeleteCharacter', selectedCharacter)"
                  >
                    <Loader2
                      v-if="deletingCharacterSlug === selectedCharacter.slug"
                      :size="14"
                      class="animate-spin"
                    />
                    <GrimoireIcon v-else name="delete" :size="15" />
                    <span>Farewell</span>
                  </button>
                </div>

                <!-- Fixed 2-line greeting slot on md+; bar hugs actual quote height with no dangling line -->
                <div class="mt-4 flex items-center md:h-12">
                  <blockquote
                    class="line-clamp-2 border-l-[3px] pl-4 font-serif text-[15px] italic leading-6 text-fg-secondary"
                    :style="{ borderColor: selectedArcana.color }"
                    :title="selectedGreetingSnippet"
                  >
                    {{ selectedGreetingSnippet || 'Awaiting your first words…' }}
                  </blockquote>
                </div>

                <!-- Fixed 3-line background slot on md+ -->
                <p
                  class="mt-3.5 text-sm leading-6 text-fg-secondary md:h-18 md:line-clamp-3"
                  :title="selectedDetail?.background ?? selectedCharacter.background"
                >
                  {{ selectedDetail?.background ?? selectedCharacter.background }}
                </p>

                <!-- Fixed traits slot on md+ so action buttons stay anchored at exact Y -->
                <div class="mt-4 flex flex-wrap content-start gap-1.5 md:h-[62px] md:overflow-hidden">
                  <span
                    v-for="trait in selectedDetail?.traits ?? []"
                    :key="trait"
                    class="rounded-full border border-border bg-elevated/90 px-3 py-1 text-xs leading-4 text-fg-primary"
                  >
                    {{ trait }}
                  </span>
                </div>

                <div class="mt-5 flex flex-wrap items-center gap-3">
                  <button
                    type="button"
                    class="grimoire-cta group inline-flex min-h-[46px] items-center justify-center gap-2.5 px-6 py-2.5 font-display text-xs font-extrabold tracking-[0.14em] uppercase disabled:cursor-not-allowed disabled:opacity-60"
                    :style="{ '--cta-aura': selectedArcana.color }"
                    :disabled="busy || deletingCharacterSlug === selectedCharacter.slug"
                    @click="emit('start', selectedCharacter.slug)"
                  >
                    <GrimoireIcon
                      name="begin"
                      :size="19"
                      class="relative z-10 shrink-0"
                      :style="{ color: selectedArcana.color }"
                    />
                    <span class="relative z-10">Begin New Tale</span>
                    <span
                      class="relative z-10 text-[10px] opacity-80 transition-transform duration-300 group-hover:rotate-45 group-hover:opacity-100"
                      :style="{ color: selectedArcana.color }"
                      aria-hidden="true"
                    >
                      ✦
                    </span>
                  </button>

                  <button
                    v-if="selectedLatestThread"
                    type="button"
                    class="grimoire-cta-secondary group inline-flex min-h-[46px] items-center justify-center gap-2.5 px-5 py-2.5 font-display text-xs font-bold tracking-[0.12em] uppercase disabled:cursor-not-allowed disabled:opacity-60"
                    :disabled="busy || deletingCharacterSlug === selectedCharacter.slug"
                    @click="emit('resume', selectedLatestThread.thread_id)"
                  >
                    <GrimoireIcon name="continue" :size="18" class="relative z-10 shrink-0 text-accent" />
                    <span class="relative z-10">Continue Tale</span>
                  </button>
                </div>
              </div>

              <!-- Right Arcana Seal Medallion Panel -->
              <div
                class="flex flex-col justify-between gap-4 rounded-2xl border border-border-soft p-5"
                style="background: linear-gradient(160deg, var(--c-elevated), var(--c-base-deep))"
              >
                <p class="text-center font-display text-[10px] font-bold tracking-[0.18em] text-fg-muted uppercase">
                  Arcana Seal
                </p>

                <!-- Diamond-Backed Major Arcana Medallion -->
                <div class="my-2 flex flex-col items-center justify-center gap-3">
                  <div class="relative flex h-28 w-28 items-center justify-center">
                    <span
                      :key="`ripple-${selectedCharacter.slug}`"
                      class="grimoire-seal-ripple pointer-events-none absolute h-24 w-24 rounded-full"
                      :style="{ '--spotlight-color': selectedArcana.color }"
                      aria-hidden="true"
                    />
                    <span
                      class="pointer-events-none absolute h-20 w-20 rotate-45 rounded-[18px] border opacity-75 transition-all duration-300"
                      :style="{
                        borderColor: selectedArcana.color,
                        backgroundColor: selectedArcana.soft,
                      }"
                      aria-hidden="true"
                    />
                    <div
                      class="relative flex h-24 w-24 items-center justify-center rounded-full border-2 p-1.5 transition-all duration-300"
                      :style="{
                        borderColor: selectedArcana.color,
                        color: selectedArcana.color,
                        background: `radial-gradient(circle at 35% 25%, ${selectedArcana.soft}, var(--c-base-deep) 80%)`,
                        boxShadow: `0 12px 30px -10px ${selectedArcana.color}`,
                      }"
                    >
                      <ArcanaSigil :symbol="selectedArcana.symbol" :size="82" />
                    </div>
                  </div>
                  <p
                    class="max-w-full truncate font-display text-base font-extrabold tracking-[0.08em]"
                    :style="{ color: selectedArcana.color }"
                  >
                    {{ selectedCharacter.name }}
                  </p>
                </div>

                <div class="border-t border-border-soft pt-3 text-center">
                  <p class="font-display text-xs font-bold tracking-[0.12em] text-fg-primary uppercase">
                    {{ formatArcanaLabel(selectedArcana) }}
                  </p>
                  <p class="mt-1 font-serif text-xs italic text-fg-muted">
                    {{
                      selectedThreadCount > 0
                        ? `${selectedThreadCount} ${selectedThreadCount === 1 ? 'chronicle' : 'chronicles'} inscribed`
                        : 'Awaiting first tale'
                    }}
                  </p>
                </div>
              </div>
            </div>
          </Transition>
        </section>

        <!-- Companions Arcana Grid (No rail/arrow button clutter) -->
        <section class="flex flex-col gap-4">
          <div class="flex flex-wrap items-center justify-between gap-3">
            <div class="flex items-center gap-2.5 font-display text-xs font-bold tracking-[0.15em] text-accent uppercase">
              <span>✦ Companions</span>
              <span class="rounded-full bg-accent-subtle px-2.5 py-0.5 font-sans text-[11px] font-bold text-accent">
                {{ searchQuery.trim() ? `${filteredCharacters.length}/${characters.length}` : characters.length }}
              </span>
            </div>

            <div class="relative w-full sm:w-64">
              <Search
                :size="14"
                class="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-fg-muted"
              />
              <input
                v-model="searchQuery"
                type="search"
                placeholder="Seek a companion or trait…"
                aria-label="Seek a companion or trait"
                class="w-full rounded-full border border-border-soft bg-surface/90 py-1.5 pl-9 pr-3.5 font-serif text-xs italic text-fg-primary placeholder:text-fg-muted focus:border-accent focus:outline-none"
              />
            </div>
          </div>

          <div
            v-if="filteredCharacters.length === 0"
            class="rounded-2xl border border-dashed border-border-soft bg-surface/60 py-10 text-center font-serif text-sm italic text-fg-muted"
          >
            No companion matches "{{ searchQuery }}".
          </div>

          <div
            v-else
            class="grid grid-cols-2 gap-3.5 sm:grid-cols-3 md:grid-cols-4 2xl:grid-cols-5"
          >
            <CharacterCard
              v-for="character in filteredCharacters"
              :key="character.slug"
              :character="character"
              :detail="characterDetails[character.slug]"
              :selected="selectedCharacter?.slug === character.slug"
              :has-active-tale="Boolean(latestThreadBySlug[character.slug])"
              @select="selectCompanion"
            />

            <!-- Dashed Summon Card -->
            <button
              type="button"
              class="group flex flex-col items-center justify-center gap-2 rounded-2xl border border-dashed border-border bg-transparent px-3 py-5 text-center transition-all duration-200 hover:-translate-y-1 hover:border-accent hover:bg-accent-subtle"
              @click="emit('openCreate')"
            >
              <GrimoireIcon name="summon" :size="34" class="text-accent" />
              <span class="font-display text-xs font-bold tracking-wider text-fg-primary uppercase">
                Summon New
              </span>
              <span class="font-serif text-[11px] italic text-fg-muted">
                Craft a companion
              </span>
            </button>
          </div>
        </section>
      </div>

      <!-- Right Wing: Integrated Recent Chronicles Panel (Desktop Widescreen) -->
      <aside
        class="relative hidden flex-col gap-4 rounded-[22px] border border-border p-5 shadow-xl xl:flex"
        style="background: linear-gradient(180deg, var(--c-elevated) 0%, var(--c-surface) 42%)"
      >
        <span class="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 rounded-tl-md border-l-[1.5px] border-t-[1.5px] border-accent/75" aria-hidden="true" />
        <span class="pointer-events-none absolute right-2.5 top-2.5 h-4 w-4 rounded-tr-md border-r-[1.5px] border-t-[1.5px] border-accent/75" aria-hidden="true" />
        <span class="pointer-events-none absolute bottom-2.5 left-2.5 h-4 w-4 rounded-bl-md border-b-[1.5px] border-l-[1.5px] border-accent/75" aria-hidden="true" />
        <span class="pointer-events-none absolute bottom-2.5 right-2.5 h-4 w-4 rounded-br-md border-b-[1.5px] border-r-[1.5px] border-accent/75" aria-hidden="true" />

        <div class="flex items-center justify-between font-display text-xs font-extrabold tracking-[0.14em] text-accent uppercase">
          <span>✦ Recent Chronicles</span>
          <span class="rounded-full bg-accent-subtle px-2.5 py-0.5 font-sans text-[11px] font-bold">
            {{ threads.length }}
          </span>
        </div>

        <p class="font-serif text-xs italic leading-relaxed text-fg-muted">
          Return to a tale already in motion, right where the last page turned.
        </p>

        <div
          v-if="threads.length === 0"
          class="rounded-2xl border border-dashed border-border-soft bg-base-deep/50 px-4 py-8 text-center font-serif text-xs italic text-fg-muted"
        >
          Your chronicle pages are still blank. Begin a tale with any companion.
        </div>

        <ul
          v-else
          class="flex max-h-[460px] flex-col overflow-x-hidden overflow-y-auto pr-0.5"
          role="list"
        >
          <li
            v-for="thread in threads"
            :key="thread.thread_id"
            class="group relative mb-2 flex items-center overflow-hidden rounded-xl border border-border-soft bg-base-deep/85 transition-colors duration-150 last:mb-0 hover:border-accent"
            :class="vanishingThreadId === thread.thread_id ? 'grimoire-chronicle-vanish' : ''"
          >
            <button
              type="button"
              class="flex min-w-0 flex-1 items-center gap-3 px-3.5 py-3 text-left"
              @click="emit('resume', thread.thread_id)"
            >
              <span
                class="flex h-9 w-9 shrink-0 items-center justify-center rounded-full border p-0.5"
                :style="{
                  borderColor: getCharacterArcana(thread.character_slug).color,
                  backgroundColor: getCharacterArcana(thread.character_slug).soft,
                  color: getCharacterArcana(thread.character_slug).color,
                }"
              >
                <ArcanaSigil :symbol="getCharacterArcana(thread.character_slug).symbol" :size="30" />
              </span>

              <div class="min-w-0 flex-1">
                <p class="truncate font-display text-xs font-bold tracking-wide text-fg-primary">
                  {{ thread.character_name }}
                </p>
                <p class="mt-0.5 truncate text-[11px] text-fg-muted">
                  {{ thread.turn_count }} {{ thread.turn_count === 1 ? 'exchange' : 'exchanges' }}
                  <span v-if="thread.updated_at || thread.created_at">
                    · {{ formatRelativeTime(thread.updated_at ?? thread.created_at) }}
                  </span>
                </p>
              </div>

              <ArrowRight
                :size="14"
                class="shrink-0 text-accent opacity-60 transition-transform group-hover:translate-x-0.5 group-hover:opacity-100"
              />
            </button>

            <!-- Fixed-width idle delete button (zero layout shift) -->
            <div class="flex w-9 shrink-0 items-center justify-center pr-1.5">
              <Loader2
                v-if="deletingThreadId === thread.thread_id || vanishingThreadId === thread.thread_id"
                :size="14"
                class="animate-spin text-danger"
              />
              <button
                v-else
                type="button"
                class="inline-flex h-7 w-7 items-center justify-center rounded-full border border-transparent text-fg-muted opacity-0 transition-all duration-150 hover:scale-105 hover:border-danger/45 hover:bg-danger-subtle hover:text-danger group-hover:opacity-100"
                :aria-label="`Burn chronicle with ${thread.character_name}`"
                title="Burn chronicle"
                @click.stop="confirmingThreadId = thread.thread_id"
              >
                <GrimoireIcon name="delete" :size="14" />
              </button>
            </div>

            <!-- Sliding right-edge confirmation overlay (never shifts underlying row) -->
            <Transition name="seal-confirm">
              <div
                v-if="
                  confirmingThreadId === thread.thread_id &&
                  deletingThreadId !== thread.thread_id &&
                  vanishingThreadId !== thread.thread_id
                "
                class="absolute inset-y-0 right-0 z-10 flex items-center gap-1.5 bg-gradient-to-l from-base-deep via-base-deep/95 to-transparent pl-10 pr-2"
              >
                <button
                  type="button"
                  class="grimoire-wax-btn inline-flex h-7 items-center gap-1 rounded-full! px-2.5 font-display text-[10px] font-bold tracking-[0.1em] uppercase"
                  aria-label="Confirm burn chronicle"
                  @click.stop="confirmThreadDelete(thread.thread_id)"
                >
                  <GrimoireIcon name="delete" :size="12" />
                  <span>Burn</span>
                </button>
                <button
                  type="button"
                  class="inline-flex h-7 w-7 items-center justify-center rounded-full border border-border-soft bg-surface/90 text-fg-muted transition-colors hover:border-accent hover:text-fg-primary"
                  aria-label="Keep chronicle"
                  title="Keep chronicle"
                  @click.stop="confirmingThreadId = null"
                >
                  <X :size="12" />
                </button>
              </div>
            </Transition>
          </li>
        </ul>

        <div class="mt-1 flex items-center gap-2 border-t border-border-soft pt-3.5 font-serif text-xs italic text-fg-muted">
          <span :class="health?.status === 'ok' ? 'text-ok' : 'text-warn'" aria-hidden="true">✦</span>
          <span>
            {{
              !health
                ? 'The realm is currently unreachable.'
                : health.archive === 'ok'
                  ? "The Grimoire's memories are awake."
                  : 'Memories rest quietly.'
            }}
          </span>
        </div>
      </aside>
    </div>
  </main>
</template>
