<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ChevronDown, ChevronUp, Loader2, MessageSquarePlus, Play, Trash2 } from '@lucide/vue'
import { fitTraitsInRows } from '@/api/format'
import type { CharacterDetail, CharacterSummary, ThreadResponse } from '@/api/types'

const MD_BREAKPOINT = 768

const props = defineProps<{
  character: CharacterSummary
  detail?: CharacterDetail
  latestThread?: ThreadResponse
  busy: boolean
  deleting: boolean
}>()

const emit = defineEmits<{
  start: [slug: string]
  resume: [threadId: string]
  loadDetail: [slug: string]
  requestDelete: [character: CharacterSummary]
}>()

const expanded = ref(false)
const traitsEl = ref<HTMLElement | null>(null)
const visibleTraitCount = ref<number | null>(null)

let measuredWidths: number[] = []
let resizeObserver: ResizeObserver | null = null
let measuring = false

const initial = computed(() => props.character.name.trim().charAt(0).toUpperCase() || '?')
const allTraits = computed(() => props.detail?.traits ?? [])

const displayedTraits = computed(() => {
  if (visibleTraitCount.value === null) return allTraits.value
  return allTraits.value.slice(0, visibleTraitCount.value)
})

const hiddenTraits = computed(() => {
  if (visibleTraitCount.value === null) return []
  return allTraits.value.slice(visibleTraitCount.value)
})

async function recomputeVisibleTraits(forceRemeasure = false) {
  if (measuring) return
  const el = traitsEl.value
  if (!el || allTraits.value.length === 0 || window.innerWidth < MD_BREAKPOINT) {
    visibleTraitCount.value = null
    return
  }

  const containerWidth = el.clientWidth
  if (containerWidth <= 0) return

  if (forceRemeasure || measuredWidths.length !== allTraits.value.length) {
    measuring = true
    visibleTraitCount.value = null
    await nextTick()
    const pills = el.querySelectorAll<HTMLElement>('[data-trait-pill]')
    measuredWidths = Array.from(pills, (pill) => Math.ceil(pill.getBoundingClientRect().width))
    measuring = false
  }

  const fitted = fitTraitsInRows(measuredWidths, containerWidth)
  visibleTraitCount.value = fitted < allTraits.value.length ? fitted : null
}

watch(
  () => props.detail?.traits,
  () => {
    measuredWidths = []
    void recomputeVisibleTraits(true)
  },
)

onMounted(() => {
  if (typeof ResizeObserver !== 'undefined') {
    resizeObserver = new ResizeObserver(() => {
      void recomputeVisibleTraits(false)
    })
    if (traitsEl.value) resizeObserver.observe(traitsEl.value)
  }
  void recomputeVisibleTraits(true)
  void document.fonts?.ready.then(() => recomputeVisibleTraits(true))
})

watch(traitsEl, (el, prev) => {
  if (prev) resizeObserver?.unobserve(prev)
  if (el) {
    resizeObserver?.observe(el)
    void recomputeVisibleTraits(true)
  }
})

onBeforeUnmount(() => {
  resizeObserver?.disconnect()
})

function toggleDetails() {
  expanded.value = !expanded.value
  if (expanded.value && !props.detail) {
    emit('loadDetail', props.character.slug)
  }
}
</script>

<template>
  <article
    class="group flex flex-col justify-between rounded-2xl border border-border bg-surface p-5 transition-colors duration-200 hover:border-border-hover"
  >
    <div>
      <div class="flex items-start justify-between gap-3">
        <div class="flex items-center gap-3.5">
          <div
            class="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-accent-subtle font-serif text-lg font-semibold text-accent"
            aria-hidden="true"
          >
            {{ initial }}
          </div>
          <div class="min-w-0">
            <h2 class="truncate font-serif text-lg font-semibold text-fg-primary">
              {{ character.name }}
            </h2>
            <p class="font-mono text-xs text-fg-muted">@{{ character.slug }}</p>
          </div>
        </div>

        <div class="flex shrink-0 items-center gap-1">
          <Loader2 v-if="deleting" :size="16" class="mx-2 animate-spin text-fg-muted" />
          <button
            v-else
            type="button"
            class="inline-flex h-9 w-9 items-center justify-center rounded-lg text-fg-muted opacity-70 transition-colors hover:bg-danger-subtle hover:text-danger group-hover:opacity-100"
            :disabled="busy"
            :aria-label="`Delete ${character.name}`"
            @click="emit('requestDelete', character)"
          >
            <Trash2 :size="15" />
          </button>

          <button
            type="button"
            class="inline-flex h-9 w-9 items-center justify-center rounded-lg text-fg-muted transition-colors hover:bg-elevated hover:text-fg-primary md:hidden"
            :aria-expanded="expanded"
            :aria-label="expanded ? `Hide details for ${character.name}` : `Show details for ${character.name}`"
            @click="toggleDetails"
          >
            <ChevronUp v-if="expanded" :size="18" />
            <ChevronDown v-else :size="18" />
          </button>
        </div>
      </div>

      <p
        class="mt-4 text-sm leading-6 text-fg-secondary md:h-36 md:line-clamp-6"
        :class="expanded ? '' : 'line-clamp-3'"
        :title="detail?.background ?? character.background"
      >
        {{ detail?.background ?? character.background }}
      </p>

      <div
        class="mt-4 space-y-3 border-t border-border pt-4 text-sm"
        :class="expanded ? 'block' : 'hidden md:block'"
      >
        <template v-if="detail">
          <div
            v-if="allTraits.length"
            ref="traitsEl"
            class="flex flex-wrap content-start gap-1.5 overflow-hidden md:h-[58px]"
          >
            <span
              v-for="trait in displayedTraits"
              :key="trait"
              data-trait-pill
              class="max-w-full truncate whitespace-nowrap rounded-full border border-border bg-elevated px-2.5 py-0.5 text-xs leading-5 text-fg-secondary"
            >
              {{ trait }}
            </span>
            <span
              v-if="hiddenTraits.length"
              class="whitespace-nowrap rounded-full border border-accent/30 bg-accent-subtle px-2.5 py-0.5 text-xs font-medium leading-5 text-accent"
              :title="hiddenTraits.join(', ')"
            >
              +{{ hiddenTraits.length }}
            </span>
          </div>

          <p
            class="text-xs leading-5 text-fg-muted md:h-15 md:line-clamp-3"
            :title="detail.speech_style"
          >
            <span class="font-medium text-fg-secondary">Style:</span> {{ detail.speech_style }}
          </p>
        </template>
        <p v-else class="text-xs text-fg-muted md:h-[130px]">Loading character profile…</p>
      </div>
    </div>

    <div class="mt-5 flex flex-wrap items-center gap-2 border-t border-border pt-4">
      <button
        type="button"
        class="inline-flex min-h-[40px] flex-1 items-center justify-center gap-2 rounded-xl bg-accent px-3.5 py-2 text-sm font-medium text-on-accent transition-colors hover:bg-accent-hover disabled:cursor-not-allowed disabled:opacity-60"
        :disabled="busy || deleting"
        @click="emit('start', character.slug)"
      >
        <MessageSquarePlus :size="16" />
        <span>New Story</span>
      </button>

      <button
        v-if="latestThread"
        type="button"
        class="inline-flex min-h-[40px] items-center justify-center gap-1.5 rounded-xl border border-border bg-elevated px-3 py-2 text-sm font-medium text-fg-primary transition-colors hover:border-border-hover hover:bg-active disabled:cursor-not-allowed disabled:opacity-60"
        :disabled="busy || deleting"
        @click="emit('resume', latestThread.thread_id)"
      >
        <Play :size="14" />
        <span>Resume</span>
      </button>
    </div>
  </article>
</template>
